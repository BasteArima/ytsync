"""Opt-in full decoding, staged repairs and confirmed duplicate consolidation."""
import logging
import os
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path

from flask import Blueprint, abort, jsonify, request

import core
import library
import maintenance as checks

bp = Blueprint("preserve", __name__, url_prefix="/api/preserve")
lock = threading.Lock()
wake = threading.Event()
stop = threading.Event()
decoder = threading.Lock()


def signature(path):
    s = path.stat()
    return [s.st_size, s.st_mtime_ns, s.st_dev, s.st_ino, s.st_ctime_ns]


def decode(path, duration, cancel):
    """Decode both tracks at low priority. Some truncated files return success at EOF."""
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-xerror", "-threads", "1",
           "-filter_threads", "1", "-protocol_whitelist", "file", "-i", str(path),
           "-map", "0:V", "-map", "0:a", "-threads", "1", "-progress", "pipe:1", "-f", "null", "-"]
    if os.name == "posix" and shutil.which("nice"):
        cmd = ["nice", "-n", "15", *cmd]
    with decoder, subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as p:
        end = time.monotonic() + max(600, duration * 12)
        last = 0
        try:
            while True:
                if cancel.is_set() or time.monotonic() > end:
                    return "interrupted"
                try:
                    output, errors = p.communicate(timeout=1)
                    break
                except subprocess.TimeoutExpired:
                    continue
            if b"File ended prematurely" in errors:
                return "short_file"
            if p.returncode or errors:
                return "decode_error"
            frames = 0
            for line in output.splitlines():
                if line.startswith(b"out_time_us=") and line[12:].isdigit():
                    last = int(line[12:]) / 1e6
                if line.startswith(b"frame="):
                    frames = int(line[6:])
            # Some FFmpeg versions emit out_time_us=N/A at EOF, even on valid files.
            if not frames or (b"out_time_us=N/A" not in output[-250:] and
                              last + max(1, min(5, duration * .01)) < duration):
                return "short_file"
            return None
        finally:
            if p.poll() is None:
                p.kill()


def check_file(path):
    try:
        media = library.safe(path)
        sig = signature(media)
        info = checks.probe(path)
        issue = info[-1] or decode(media, info[4], stop)
        if signature(media) != sig:
            return None
        return dict(sig=sig, issue=issue, at=int(time.time()))
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def scan_step():
    with lock:
        scan = checks.load("scan", {})
        if not scan.get("running"):
            return False
        path = scan["remaining"][0]
    result = check_file(path)
    with lock:
        if stop.is_set():
            scan.update(running=False, cancelled=True)
        else:
            data = checks.load("decoded", {})
            if result:
                data[path] = result
            else:
                data.pop(path, None)
            checks.save("decoded", data)
            scan["remaining"].pop(0)
            scan["last"] = path
            scan["at"] = int(time.time())
            scan["failed"] += int(not result or bool(result["issue"]))
            scan["running"] = bool(scan["remaining"])
        checks.save("scan", scan)
    return scan["running"]


def scanner():
    # Pending work survives a restart. A user cancellation is persistent too.
    if checks.load("links") == "linking":
        checks.save("links", "link_error")
    if checks.load("scan", {}).get("cancelling"):
        stop.set()
    while True:
        try:
            job = checks.load("repair", {})
            if job.get("state") == "verifying":
                verify(job)
                continue
            if scan_step():
                time.sleep(.25)
                continue
        except Exception:
            logging.exception("Decode check failed")
        wake.wait(30)
        wake.clear()


def body():
    data = request.get_json()
    if not isinstance(data, dict):
        abort(400)
    return data


@bp.post("/scan")
def start():
    data = body()
    with lock:
        if checks.load("scan", {}).get("running"):
            return jsonify(error="busy"), 409
        files = [p for p, *_ in library.files_index()
                 if data.get("key") == library.key(p) or data.get("all") is True]
        if not files:
            abort(404)
        stop.clear()
        checks.save("scan", dict(remaining=files, total=len(files), failed=0, running=True))
        wake.set()
    return jsonify(ok=True), 202


@bp.delete("/scan")
def cancel():
    with lock:
        scan = checks.load("scan", {})
        if scan.get("running"):
            scan["cancelling"] = True
            checks.save("scan", scan)
            stop.set()
            wake.set()
    return jsonify(ok=True)


def problems():
    with core._db_lock, core.db() as c:
        bad = {r["path"]: (r["size"], r["mtime"], r["issue"]) for r in c.execute(
            "SELECT path,size,mtime,issue FROM media_probe WHERE issue IS NOT NULL")}
    deep = checks.load("decoded", {})
    issues, checked = [], 0
    for path, _, vid, size, mtime in library.files_index():
        old = bad.get(path)
        issue = old[2] if old and old[:2] == (size, mtime) else None
        row = deep.get(path)
        if row and row["sig"][:2] == [size, mtime]:
            checked += 1
            issue = row["issue"] or issue
        if issue:
            issues.append(dict(path=path, key=library.key(path), vid=vid, issue=issue, size=size, mtime=str(mtime)))
    return checked, issues


@bp.get("")
def report():
    scan = checks.load("scan", {})
    remaining = scan.pop("remaining", [])
    scan.update(current=remaining[0] if remaining and scan.get("running") else "",
                done=scan.get("total", 0) - len(remaining))
    checked, issues = problems()
    return jsonify(scan=scan, checked=checked, issues=issues, repair=checks.load("repair"),
                   links=checks.load("links"), previews=checks.load("previews"))


def staging():
    folder = core.DOWNLOAD_ROOT / ".ytsync-repair"
    folder.mkdir(mode=0o700, exist_ok=True)
    if folder.is_symlink() or not folder.is_dir():
        raise OSError("unsafe staging directory")
    return folder


def current(job):
    path = job["path"]
    media = library.safe(path)
    if signature(media) != job["sig"] or not any(
            p == path and v == job["vid"] for p, _, v, *_ in library.files_index()):
        raise OSError("source changed")
    return media


@bp.post("/prepare")
def prepare():
    data = body()
    with lock:
        if checks.load("repair", {}).get("state") in ("queued", "fetching", "verifying", "ready"):
            return jsonify(error="busy"), 409
        item = next((p for p in problems()[1] if p["key"] == data.get("key")), None)
        if not item or not library.VID.fullmatch(item["vid"] or "") or item["issue"] == "interrupted":
            abort(400)
        sig = signature(library.safe(item["path"]))
        if sig[:2] != [item["size"], int(item["mtime"])]:
            abort(409)
        checks.save("repair", dict(**item, sig=sig, state="queued", token=uuid.uuid4().hex))
    return jsonify(ok=True), 202


def download(job, tmp):
    cfg = core.load_config()
    ext = Path(job["path"]).suffix.lower()[1:]
    cmd = [*core.yt_command(), "--ignore-config", "--no-playlist", "--no-overwrites",
           "--abort-on-unavailable-fragments", "--merge-output-format", "mkv",
           "--remux-video", ext, "--no-simulate", "--print", "after_move:%(id)s",
           "-o", str(tmp / "copy.%(ext)s")]
    if cfg.get("cookies_file"):
        cmd.extend(["--cookies", cfg["cookies_file"]])
    if cfg.get("limit_rate"):
        cmd.extend(["--limit-rate", str(cfg["limit_rate"])])
    cmd.append("https://www.youtube.com/watch?v=" + job["vid"])
    reserve = float(cfg.get("min_free_gb") or 0) * 1024**3
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          start_new_session=True) as proc:
        end = time.monotonic() + 6 * 3600
        try:
            while True:
                if shutil.disk_usage(tmp).free < reserve or time.monotonic() > end:
                    raise OSError("insufficient space or timeout")
                try:
                    out, _ = proc.communicate(timeout=2)
                    break
                except subprocess.TimeoutExpired:
                    pass
        finally:
            if proc.poll() is None:
                core._kill_group(proc, 9)
    if proc.returncode or out.strip() != job["vid"].encode():
        raise ValueError("unavailable")
    return tmp / ("copy." + ext)

def stage(job):
    media = current(job)
    folder = staging()
    if media.stat().st_dev != folder.stat().st_dev:
        raise OSError("different filesystem")
    if not core.space_ok()[0]:
        raise OSError("disk reserve")
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        candidate = download(job, Path(tmp))
        current(job)
        pending = folder / (job["token"] + ".pending")
        candidate.replace(pending)
        job.update(state="verifying", candidate=signature(pending))


def verify(job):
    """Keep long decodes off the download worker, prioritize them between scan files."""
    try:
        current(job)
        pending = staging() / (job["token"] + ".pending")
        if pending.is_symlink() or signature(pending) != job["candidate"]:
            raise OSError("copy changed")
        before = checks.probe(job["path"])
        after = checks.probe(str(pending.relative_to(core.DOWNLOAD_ROOT)))
        if after[-1] or decode(pending, after[4], threading.Event()):
            job.update(state="decode_error")
        elif any((before[i] or 0) > (after[i] or 0) for i in (0, 1)) or (before[4] or 0) > after[4] + 1:
            job.update(state="lower_quality")
        else:
            job.update(state="ready", before=before[:5], after=after[:5])
        if job["state"] != "ready" and signature(pending) == job["candidate"]:
            pending.unlink()
    except (OSError, ValueError, subprocess.SubprocessError):
        job.update(state="repair_error")
    checks.save("repair", job)


def work():
    """Run on the single network worker. Resume an interrupted preparation."""
    with lock:
        job = checks.load("repair", {})
        if job.get("state") not in ("queued", "fetching") or core.in_quiet_hours():
            return False
        job.update(state="fetching")
        checks.save("repair", job)
    try:
        stage(job)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        reason = "unavailable" if str(exc) == "unavailable" else "repair_error"
        job.update(state="queued" if core.cooldown() else reason)
    checks.save("repair", job)
    wake.set()
    core.log("", f"Repair {job['vid']}: {job['state']}", "info" if job["state"] == "verifying" else "warn")
    return True


@bp.post("/review")
def review():
    data = body()
    with lock:
        job = checks.load("repair", {})
        if not job or job["token"] != data.get("token"):
            abort(409)
        action = data.get("action")
        if action == "dismiss" and job["state"] not in ("fetching", "verifying"):
            if job["state"] == "ready":
                (staging() / (job["token"] + ".pending")).unlink(missing_ok=True)
            checks.save("repair", {})
            return jsonify(ok=True)
        if action != "replace" or job["state"] != "ready":
            abort(409)
        try:
            media = current(job)
            pending = staging() / (job["token"] + ".pending")
            backup = pending.with_suffix(".bak")
            if pending.is_symlink() or signature(pending) != job["candidate"]:
                abort(409)
            # If the filesystem cannot retain the original, refuse to replace it.
            os.link(media, backup)
            pending.replace(media)
        except OSError:
            return jsonify(error="repair_error"), 409
        job.update(state="replaced", backup=str(backup.relative_to(core.DOWNLOAD_ROOT)))
        checks.save("repair", job)
        core.invalidate_scan()
        checks.rescan.set()
    return jsonify(ok=True)


def link_pair(source, target, sha):
    a, b = library.safe(source), library.safe(target)
    sa, sb = signature(a), signature(b)
    if (sa[2] != sb[2] or sa[3] == sb[3] or b.stat().st_nlink != 1
            or sa[0] != sb[0] or not sa[0]):
        raise OSError("ineligible pair")
    for path, sig in ((source, sa), (target, sb)):
        if checks.digest(path, *sig[:2])[0] != sha:
            raise OSError("hash changed")
    if signature(a) != sa or signature(b) != sb:
        raise OSError("changed during verification")
    tmp = b.with_name(".ytsync-" + uuid.uuid4().hex)
    os.link(a, tmp)
    try:
        if signature(tmp)[:4] != sa[:4] or signature(b) != sb:
            raise OSError("file changed")
        tmp.replace(b)
    finally:
        tmp.unlink(missing_ok=True)


def link_worker(source, target, sha):
    try:
        link_pair(source, target, sha)
        core.invalidate_scan()
        checks.save("audit", None)
        checks.save("links", "linked")
    except Exception:
        logging.exception("Cannot consolidate copies")
        checks.save("links", "link_error")
    finally:
        checks.audit_lock.release()


@bp.post("/link")
def link():
    data = body()
    if not checks.audit_lock.acquire(blocking=False):
        abort(409)
    try:
        audit = checks.load("audit") or {}
        group = next((g for g in audit.get("groups", []) if g["sha256"] == data.get("sha")
                      and g["saving"] and audit["at"] == data.get("at")), None)
        if not group or data.get("confirm") is not True:
            abort(400)
        source, target = data.get("source"), data.get("target")
        if [source, target] not in group.get("pairs", []):
            abort(400)
        checks.audit_progress.clear()
        checks.save("links", "linking")
        threading.Thread(target=link_worker, args=(source, target, group["sha256"]), daemon=True).start()
    except Exception:
        checks.audit_lock.release()
        raise
    return jsonify(ok=True), 202
