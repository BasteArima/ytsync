"""Read-only archive checks and a bounded recovery path for extraction failures."""
from collections import defaultdict
import hashlib
import json
import logging
import math
import os
import re
import subprocess
import threading
import time

from flask import Blueprint, jsonify

import core
import library

bp = Blueprint("maintenance", __name__, url_prefix="/api/maintenance")
audit_lock = threading.Lock()
audit_progress = {}
rescan = threading.Event()
MONTH = 30 * 86400


def load(name, default=None):
    with core._db_lock, core.db() as c:
        row = c.execute("SELECT value FROM maintenance WHERE name=?", (name,)).fetchone()
    return json.loads(row[0]) if row else default


def save(name, value):
    with core._db_lock, core.db() as c:
        c.execute("INSERT OR REPLACE INTO maintenance VALUES (?,?)", (name, json.dumps(value)))


def probe(path):
    try:
        raw = subprocess.check_output([
            "ffprobe", "-v", "error", "-protocol_whitelist", "file", "-show_entries",
            "stream=codec_type,codec_name,width,height:stream_disposition=attached_pic:format=duration",
            "-of", "json", str(library.safe(path))], stderr=subprocess.DEVNULL, timeout=16)
        info = json.loads(raw)
        streams = {s["codec_type"]: s for s in info.get("streams", [])
                   if not s.get("disposition", {}).get("attached_pic")}
        video, audio = streams.get("video", {}), streams.get("audio", {})
        duration = float(info.get("format", {}).get("duration") or 0)
        if not math.isfinite(duration):
            duration = 0
        issue = "no_video" if not video else "no_audio" if not audio else "duration" if duration <= 0 else None
        return (video.get("width"), video.get("height"), video.get("codec_name"),
                audio.get("codec_name"), duration, issue)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None, None, None, None, None, "unreadable"


def embedded_id(path):
    """Only trust an explicit source field. Descriptions can mention unrelated videos."""
    raw = subprocess.check_output([
        "ffprobe", "-v", "error", "-protocol_whitelist", "file",
        "-show_entries", "format_tags=comment,purl,url", "-of", "json",
        str(library.safe(path))], stderr=subprocess.DEVNULL, timeout=16)
    tags = json.loads(raw).get("format", {}).get("tags", {})
    ids = set()
    for field, text in tags.items():
        if field.lower() in ("url", "purl"):
            ids.add(core.youtube_id(text))
        elif field.lower() == "comment":
            for line in text.splitlines():
                if line.lower().startswith("video url:"):
                    ids.add(core.youtube_id(line.partition(":")[2]))
    ids.discard(None)
    return ids.pop() if len(ids) == 1 else None


def inspect_tags(files):
    with core._db_lock, core.db() as c:
        tagged = {r["path"]: (r["size"], r["mtime"]) for r in c.execute("SELECT * FROM embedded_ids")}
        c.executemany("DELETE FROM embedded_ids WHERE path=?",
                      ((path,) for path in tagged.keys() - files.keys()))
    for path, (size, mtime) in files.items():
        if core.ID_IN_NAME.search(path) or tagged.get(path) == (size, mtime):
            continue
        try:
            vid = embedded_id(path)
        except (OSError, ValueError, subprocess.SubprocessError):
            continue
        with core._db_lock, core.db() as c:
            c.execute("INSERT OR REPLACE INTO embedded_ids VALUES (?,?,?,?)", (path, vid, size, mtime))
        time.sleep(0.1)


def inspect_files(force=False):
    inventory = {p: (size, mtime) for p, _, _, size, mtime in library.files_index()}
    inspect_tags(inventory)
    with core._db_lock, core.db() as c:
        rows = {r["path"]: r for r in c.execute("SELECT * FROM media_probe")}
        c.executemany("DELETE FROM media_probe WHERE path=?", ((p,) for p in rows.keys()-inventory.keys()))
    for path, (size, mtime) in inventory.items():
        prev = rows.get(path)
        if (not force and prev and (prev["size"], prev["mtime"]) == (size, mtime)
                and prev["checked"] > time.time()-MONTH):
            continue
        result = probe(path)
        with core._db_lock, core.db() as c:
            c.execute("INSERT OR REPLACE INTO media_probe VALUES (?,?,?,?,?,?,?,?,?,?)",
                      (path, size, mtime, int(time.time()), *result))
        time.sleep(0.10)


def prune_previews():
    folder = core.CONFIG_PATH.parent / "previews"
    if not folder.is_dir() or folder.is_symlink():
        return
    active = {library.key(p) for p, *_ in library.files_index()}
    if not active:
        return
    removed = 0
    with library.preview_lock:
        for file in folder.iterdir():
            if (not re.fullmatch(r"[a-f0-9]{32}\.jpg", file.name) or file.stem in active
                    or file.is_symlink() or not file.is_file()):
                continue
            if file.stat().st_mtime < time.time() - MONTH:
                file.unlink()
                removed += 1
    save("previews", dict(at=time.time(), removed=removed))


def worker():
    while True:
        force = rescan.is_set()
        rescan.clear()
        try:
            inspect_files(force)
            if load("previews", {}).get("at", 0) < time.time() - 86400:
                prune_previews()
        except Exception:
            logging.exception("Archive inspection failed")
        rescan.wait(120)


def digest(path, size, mtime):
    media = library.safe(path)
    h = hashlib.sha256()
    with media.open("rb") as f:
        st = os.fstat(f.fileno())
        if (st.st_size, st.st_mtime_ns) != (size, mtime):
            raise OSError("file changed before audit")
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
            time.sleep(.005)
        end = media.stat()
        if (end.st_size, end.st_mtime_ns, end.st_ino) != (size, mtime, st.st_ino):
            raise OSError("file changed during audit")
    return h.hexdigest(), st.st_dev, st.st_ino, st.st_nlink


def audit():
    sizes, ids, same = defaultdict(list), defaultdict(list), defaultdict(list)
    for path, folder, vid, size, mtime in library.files_index():
        if vid:
            ids[vid].append(path)
        if size:
            sizes[size].append((path, mtime))
    candidates = [(path, size, ts) for size, group in sizes.items() if len(group) > 1
                  for path, ts in group]
    audit_progress.update(total=len(candidates), checked=0)
    skipped = []
    for path, size, mtime in candidates:
        try:
            sha, device, inode, links = digest(path, size, mtime)
            same[sha, size].append((path, device, inode, links))
        except OSError:
            skipped.append(path)
        audit_progress["checked"] += 1
    groups = []
    for (sha, size), copies in same.items():
        if len(copies) < 2:
            continue
        # Count only separate, singly-linked inodes on the same filesystem.
        by_disk = defaultdict(dict)
        for path, device, inode, links in copies:
            by_disk[device][inode] = links
        count = sum(min(len(nodes)-1, sum(n == 1 for n in nodes.values()))
                    for nodes in by_disk.values())
        keep = {}
        pairs = []
        for path, dev, ino, links in sorted(copies, key=lambda x: -x[3]):
            source, src_ino = keep.setdefault(dev, (path, ino))
            if links == 1 and ino != src_ino:
                pairs.append([source, path])
        groups.append(dict(paths=[x[0] for x in copies], size=size, sha256=sha,
                           saving=count*size, pairs=pairs))
    return dict(at=core.now(), groups=sorted(groups, key=lambda x: -x["saving"]),
                saving=sum(g["saving"] for g in groups), skipped=skipped,
                repeated={vid: paths for vid, paths in ids.items() if len(paths) > 1})


def audit_worker():
    try:
        save("audit", audit())
    except Exception:
        logging.exception("Duplicate audit failed")
        core.log("", "Duplicate audit failed", "error")
    finally:
        audit_lock.release()


@bp.post("/audit")
def start_audit():
    if not audit_lock.acquire(blocking=False):
        return jsonify(error="busy"), 409
    audit_progress.clear()
    threading.Thread(target=audit_worker, daemon=True).start()
    return jsonify(ok=True), 202


@bp.get("")
def report():
    folders = {p["folder"] for p in core.load_config()["playlists"]} | {"Inbox"}
    files = list(library.files_index())
    have = defaultdict(set)
    for path, folder, vid, _, _ in files:
        if vid:
            have[folder].add(vid)
    missing = {f: sorted(core.archive_ids(f) - have[f]) for f in folders}
    with core._db_lock, core.db() as c:
        probes = c.execute("SELECT path,checked,issue FROM media_probe").fetchall()
        jobs = dict(c.execute("SELECT state,count(*) FROM media_jobs GROUP BY state"))
        runs = [dict(r) for r in c.execute("""
            SELECT folder, max(CASE WHEN added>0 THEN finished END) AS download,
                   max(CASE WHEN ok=1 AND kind IN ('sync','check','index')
                            AND message='' THEN finished END) AS checked
            FROM runs GROUP BY folder""") if r["folder"] in folders]
    return jsonify(audit=load("audit"), running=audit_lock.locked(), progress=dict(audit_progress),
                   total=len(files), checked=len(probes), jobs=jobs, runs=runs,
                   last=max((r["checked"] for r in probes), default=None),
                   missing={f: ids for f, ids in missing.items() if ids},
                   issues=[[r["path"],r["issue"]] for r in probes if r["issue"]])


def diagnostics():
    # Ignore expected private/deleted entries and checks with no new videos.
    alerts = []
    for pl in core.load_config()["playlists"]:
        folder = pl["folder"]
        with core._db_lock, core.db() as c:
            rows = c.execute("SELECT ok,message FROM runs WHERE folder=? AND kind IN ('sync','check') "
                             "ORDER BY id DESC LIMIT 10", (folder,)).fetchall()
            errors = c.execute("SELECT message FROM problems WHERE folder=? AND kind='error'",
                               (folder,)).fetchall()
        failures = 0
        for row in rows:
            if row["ok"]:
                break
            failures += 1
        if failures >= 2:
            text = " ".join(r[0].lower() for r in errors)
            action = ("cookies" if any(w in text for w in ("sign in", "cookie", "login")) else
                      "format" if "requested format" in text else
                      "space" if rows[0]["message"] == "msg_nospace" else "logs")
            alerts.append(dict(folder=folder, attempts=failures, action=action))
    return alerts


def recover(pl, started, status):
    if not core.downloader.enabled or core.in_quiet_hours():
        return None
    with core._db_lock, core.db() as c:
        ids = [r[0] for r in c.execute(
            "SELECT video_id FROM problems WHERE folder=? AND kind='error' AND ts>=? "
            "AND message LIKE '%Requested format%'", (pl["folder"], started))]
        warning = c.execute("SELECT 1 FROM log WHERE folder=? AND ts>=? AND level='warn' "
                            "AND (line LIKE '%challenge%' OR line LIKE '%solving failed%')",
                            (pl["folder"], started)).fetchone()
    if len(ids) < 2 or not warning or time.time()-load("recovery", 0) < 86400:
        return None
    save("recovery", time.time())
    core.downloader.next_check = 0
    core.downloader.check(core.log)
    if core.control_state()["stop"]:
        return None
    core.log(pl["folder"], f"yt-dlp: retrying {len(ids)} format failures once", "warn")
    status({"stage": "retry", "expected": len(ids), "done": 0})
    return core.retry_lost(pl, ids, on_status=status)
