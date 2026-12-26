"""Authenticated local media, YouTube metadata and non-destructive Jellyfin sidecars."""
import hashlib
import json
import logging
import os
import re
import subprocess
import tempfile
import threading
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

from flask import Blueprint, abort, jsonify, request, send_file

import core
import overview

bp = Blueprint("library", __name__, url_prefix="/api/library")
VID = re.compile(r"[A-Za-z0-9_-]{11}")
LANG = re.compile(r"(?:en|ru)(?:-[a-zA-Z0-9]+)*")
preview_lock = threading.Lock()
next_job = 0


def key(path):
    return hashlib.sha256(path.encode()).hexdigest()[:32]


def safe(path):
    root = core.DOWNLOAD_ROOT.resolve()
    full = core.DOWNLOAD_ROOT / path
    if not full.is_file() or full.is_symlink() or not full.resolve().is_relative_to(root):
        raise FileNotFoundError(path)
    return full


def resolve(token):
    for path in overview.inventory():
        if key(path) == token:
            try:
                return safe(path)
            except OSError:
                break
    abort(404)


def sibling(media, suffix):
    return media.parent / (media.stem + suffix)


def cover(media):
    for suffix in (".jpg", ".jpeg", ".webp", ".png", "-poster.jpg", "-thumb.jpg"):
        p = sibling(media, suffix)
        if p.is_file() and not p.is_symlink():
            return p


def files_index():
    with core._db_lock, core.db() as c:
        links = dict(c.execute("SELECT path,vid FROM file_links"))
        tagged = {(r["path"],r["size"],r["mtime"]): r["vid"] for r in c.execute(
            "SELECT * FROM embedded_ids WHERE vid IS NOT NULL")}
    folders = sorted({p["folder"] for p in core.load_config()["playlists"]} | {"Inbox"},
                     key=len, reverse=True)
    for path, (size, mtime) in overview.inventory().items():
        folder = next((f for f in folders if Path(f) in Path(path).parents), None)
        if not folder:
            continue
        m = core.ID_IN_NAME.search(path)
        vid = m[1] if m else links.get(path) or tagged.get((path, size, mtime))
        yield path, folder, vid, size, mtime


def catalog():
    with core._db_lock, core.db() as c:
        items = {(r["folder"], r["video_id"]): r for r in c.execute("SELECT * FROM items")}
        latest = dict(c.execute("SELECT folder,max(last_seen) FROM items GROUP BY folder"))
        dead = set(map(tuple, c.execute("SELECT folder,video_id FROM problems "
                                        "WHERE kind IN ('ghost','dead')")))
        info = {r["vid"]: dict(r) for r in c.execute("SELECT * FROM video_info")}
        jobs = {r["path"]: dict(r) for r in c.execute("SELECT * FROM media_jobs")}
        probes = {r["path"]: dict(r) for r in c.execute("SELECT * FROM media_probe")}
    durations = overview.cached()
    out = []
    for path, folder, vid, size, stamp in files_index():
        try:
            local = safe(path)
            changed = local.stat().st_ctime
        except OSError:
            continue
        idx = items.get((folder, vid))
        status = "local"
        if (folder, vid) in dead:
            status = "rescued"
        elif idx:
            status = "listed" if idx["last_seen"] == latest[folder] else "gone"
        meta = info.get(vid, {})
        job = jobs.get(path, {})
        probe = probes.get(path, {})
        if (probe.get("size"), probe.get("mtime")) != (size, stamp):
            probe = {}
        title = meta.get("title") or (idx and idx["title"])
        if not title or title.lower() in core.DEAD_TITLES:
            title = re.sub(r"\s*\[[\w-]{11}\]$", "", local.stem)
        added = job.get("added")
        out.append(dict(key=key(path), folder=folder, id=vid, title=title, status=status,
                        position=idx["position"] if idx and idx["last_seen"] == latest[folder] else None,
                        author=meta.get("author"), published=meta.get("published"),
                        added=datetime.fromisoformat(added).timestamp() if added else changed,
                        estimated=not added, size=size, fmt=local.suffix[1:].upper(),
                        width=probe.get("width"), height=probe.get("height"),
                        video=probe.get("video"), audio=probe.get("audio"), issue=probe.get("issue"),
                        seconds=probe.get("duration") or durations.get(path, (0, 0, None))[2],
                        job=job.get("state")))
    return out


@bp.get("")
def listing():
    return jsonify(items=catalog())


@bp.get("/<token>")
def details(token):
    media = resolve(token)
    path = str(media.relative_to(core.DOWNLOAD_ROOT))
    vid = next(v for p, _, v, _, _ in files_index() if p == path)
    with core._db_lock, core.db() as c:
        row = c.execute("SELECT channel,description FROM video_info WHERE vid=?", (vid,)).fetchone()
    tracks = []
    for p in media.parent.iterdir():
        if p.name.startswith(media.stem + ".") and p.suffix.lower() == ".vtt" and not p.is_symlink():
            lang = p.name[len(media.stem)+1:-4]
            if LANG.fullmatch(lang):
                tracks.append(lang)
    return jsonify(file=media.name, channel=row and row["channel"], description=row and row["description"],
                   nfo=sibling(media, ".nfo").is_file(), tracks=sorted(tracks))


def serve(path, **kwargs):
    response = send_file(path, conditional=True, **kwargs)
    response.cache_control.private = True
    response.cache_control.no_cache = True
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@bp.get("/<token>/video")
def video(token):
    path = resolve(token)
    mime = {".mkv": "video/x-matroska", ".webm": "video/webm", ".mp4": "video/mp4",
            ".m4v": "video/mp4", ".mov": "video/quicktime", ".avi": "video/x-msvideo",
            ".ts": "video/mp2t", ".flv": "video/x-flv"}[path.suffix.lower()]
    return serve(path, mimetype=mime, as_attachment=request.args.get("download") == "1")


@bp.get("/<token>/sub/<lang>")
def subtitle(token, lang):
    if not LANG.fullmatch(lang):
        abort(404)
    p = sibling(resolve(token), "." + lang + ".vtt")
    if p.is_symlink() or not p.is_file():
        abort(404)
    return serve(p, mimetype="text/vtt")


def render_image(source, dest, width, frame=False):
    args = ["ffmpeg", "-v", "error", "-nostdin", "-threads", "1", "-protocol_whitelist", "file"]
    if frame:
        args += ["-ss", "1"]
    subprocess.run([*args, "-i", str(source), "-frames:v", "1", "-vf", f"scale={width}:-2",
                    "-threads", "1", "-q:v", "4", "-y", str(dest)],
                   timeout=15, check=True, capture_output=True)


@bp.get("/<token>/preview")
def preview(token):
    media = resolve(token)
    src = cover(media) or media
    directory = core.CONFIG_PATH.parent / "previews"
    directory.mkdir(exist_ok=True)
    cached = directory / (token + ".jpg")
    try:
        with preview_lock:
            if not cached.exists() or cached.stat().st_mtime_ns < src.stat().st_mtime_ns:
                with tempfile.TemporaryDirectory(dir=directory) as tmp:
                    frame = Path(tmp) / "preview.jpg"
                    render_image(src, frame, 480, src == media)
                    frame.replace(cached)
        return serve(cached)
    except (OSError, subprocess.SubprocessError):
        if src != media:
            return serve(src)
        abort(404)


def publish(dest, data):
    """Atomic create, never replace pre-existing files, including manual edits."""
    if dest.exists() or dest.is_symlink():
        return
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        name = Path(tmp) / "new"
        try:
            name.write_bytes(data)
            os.chmod(name, 0o644)
            os.link(name, dest)
        except FileExistsError:
            pass


def write_sidecars(media, meta, temp):
    doc = ET.Element("movie")
    for tag, text in [("title", meta["title"]), ("originaltitle", meta["title"]),
                      ("studio", meta["author"]), ("plot", meta["description"]),
                      ("premiered", meta["published"]), ("year", (meta["published"] or "")[:4])]:
        if text:
            ET.SubElement(doc, tag).text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)
    ET.SubElement(doc, "uniqueid", type="youtube").text = meta["vid"]
    publish(sibling(media, ".nfo"), ET.tostring(doc, encoding="utf-8", xml_declaration=True))
    for f in temp.glob("media.*.vtt"):
        lang = f.name[6:-4]
        if LANG.fullmatch(lang):
            publish(sibling(media, f".{lang}.vtt"), f.read_bytes())
    poster = sibling(media, "-poster.jpg")
    if not poster.exists() and not any(sibling(media, "-poster" + s).exists()
                                       for s in (".webp", ".png", ".jpeg")):
        img = temp / "media.jpg"
        if not img.exists():
            src = cover(media) or media
            render_image(src, img, 960, src == media)
        publish(poster, img.read_bytes())


def fetch(path, vid):
    media = safe(path)
    cfg = core.load_config()
    args = [*core.yt_command(), "--no-playlist", "--skip-download", "--no-simulate",
            "--write-subs", "--sub-langs", "ru.*,en.*", "--sub-format", "vtt",
            "--print", "%(.{" + core.DETAIL_FIELDS + "})j",
            "--retries", "1", "--extractor-retries", "1"]
    if not cover(media):
        args += ["--write-thumbnail", "--convert-thumbnails", "jpg"]
    if cfg.get("cookies_file"):
        args += ["--cookies", cfg["cookies_file"]]
    with tempfile.TemporaryDirectory() as d:
        temp = Path(d)
        args += ["-o", str(temp / "media.%(ext)s"), "https://www.youtube.com/watch?v=" + vid]
        result = subprocess.run(args, capture_output=True, timeout=100, text=True, errors="replace")
        if result.returncode:
            return "limited" if core.cooldown() else "failed"
        raw = json.loads(result.stdout)
        if raw.get("id") != vid or not raw.get("title"):
            raise ValueError("unmatched video metadata")
        meta = core.store_details(raw)
        if safe(path) == media:
            write_sidecars(media, meta, temp)
        return "done"


@bp.post("/metadata")
def queue_metadata():
    data = request.get_json()
    if not isinstance(data, dict):
        abort(400)
    token, folder = data.get("key"), data.get("folder")
    if not token and not folder:
        abort(400)
    count = 0
    files = list(files_index())
    with core._db_lock, core.db() as c:
        for path, f, vid, _, _ in files:
            if not vid or not VID.fullmatch(vid):
                continue
            if (token and key(path) != token) or (not token and f != folder):
                continue
            if not token and c.execute("SELECT 1 FROM problems WHERE folder=? AND video_id=? "
                                       "AND kind IN ('dead','ghost')", (f, vid)).fetchone():
                continue
            count += c.execute("""INSERT INTO media_jobs(path,vid,state,updated) VALUES(?,?,'queued',?)
                ON CONFLICT(path) DO UPDATE SET state='queued',updated=excluded.updated,vid=excluded.vid
                WHERE state IN ('failed','cancelled') OR (state='done' AND ?)""",
                               (path, vid, core.now(), bool(token))).rowcount
    return jsonify(count=count)


@bp.delete("/metadata")
def cancel_metadata():
    with core._db_lock, core.db() as c:
        n = c.execute("UPDATE media_jobs SET state='cancelled' WHERE state='queued'").rowcount
    return jsonify(count=n)


def work():
    """Run a single metadata job during idle time, using the same cookie jar as sync."""
    global next_job
    if time.monotonic() < next_job or core.in_quiet_hours() or not core.space_ok()[0]:
        return
    with core._db_lock, core.db() as c:
        row = c.execute("SELECT path,vid FROM media_jobs WHERE state IN ('new','queued') "
                        "ORDER BY state,updated LIMIT 1").fetchone()
    if not row:
        return
    path, vid = row
    state = "failed"
    try:
        if VID.fullmatch(vid) and any(p == path and v == vid for p, _, v, _, _ in files_index()):
            state = fetch(path, vid)
    except Exception as e:
        logging.warning("Metadata %s: %s", vid, type(e).__name__)
    if state == "limited":
        core.log("", "HTTP 429: metadata paused", "warn")
        return
    next_job = time.monotonic() + 10
    with core._db_lock, core.db() as c:
        c.execute("UPDATE media_jobs SET state=?,updated=? WHERE path=?",
                  ("failed" if state == "limited" else state, core.now(), path))
    core.log("", f"Metadata {vid}: {state}", "info" if state == "done" else "warn")
