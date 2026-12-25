"""Local archive metrics. Slow work runs outside the API and download queue."""
import logging
import math
import subprocess
import time
from datetime import date, timedelta

import core


def inventory():
    folders = {p["folder"] for p in core.load_config()["playlists"]}
    folders.add("Inbox")
    # Nested playlists can point to the same file.
    return {path: (size, mtime) for f in sorted(folders)
            for path, size, mtime in core.scan_folder(f)["media"]}


def measure(path):
    try:
        # Only read headers of local files. No playlists, remote protocols or decoding.
        val = subprocess.check_output([
            "ffprobe", "-v", "error", "-protocol_whitelist", "file",
            "-show_entries", "format=duration", "-of", "csv=p=0",
            str(core.DOWNLOAD_ROOT / path),
        ], timeout=12, stderr=subprocess.DEVNULL)
        seconds = float(val)
        return seconds if math.isfinite(seconds) and seconds > 0 else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def cached():
    with core._db_lock, core.db() as c:
        return {r["path"]: (r["size"], r["mtime"], r["seconds"])
                for r in c.execute("SELECT * FROM durations")}


def collect():
    files = inventory()
    disk = core.disk_usage()
    with core._db_lock, core.db() as c:
        if disk:
            c.execute("INSERT OR IGNORE INTO disk_history VALUES (?,?,?)",
                      (date.today().isoformat(), disk["free_gb"], disk["total_gb"]))
        old = {r[0] for r in c.execute("SELECT path FROM durations")} - files.keys()
        c.executemany("DELETE FROM durations WHERE path=?", ((p,) for p in old))
    known = cached()
    for path, signature in files.items():
        if known.get(path, ())[:2] == signature:
            continue
        seconds = measure(path)
        with core._db_lock, core.db() as c:
            c.execute("INSERT OR REPLACE INTO durations VALUES (?,?,?,?)",
                      (path, *signature, seconds))
        time.sleep(0.08)


def worker():
    while True:
        try:
            collect()
        except Exception:
            logging.exception("Could not refresh archive metadata")
        time.sleep(60)


def forecast(history, remaining):
    if len(history) < 2:
        return None
    start, end = history[0], history[-1]
    days = (date.fromisoformat(end[0]) - date.fromisoformat(start[0])).days
    used = start[1] - end[1]
    if days < 7 or used <= 0 or any(r[2] != end[2] for r in history):
        return None
    return math.ceil(max(0, remaining) * days / used)


def summary():
    files = inventory()
    known = cached()
    seconds = [known[p][2] for p, sig in files.items() if known.get(p, ())[:2] == sig]
    folders = {}
    for path, (size, _) in files.items():
        folder = path.replace("\\", "/").split("/")[0]
        folders[folder] = folders.get(folder, 0) + size
    today = date.today()
    days = {(today - timedelta(days=i)).isoformat(): 0 for i in reversed(range(30))}
    with core._db_lock, core.db() as c:
        for day, added in c.execute(
            "SELECT date(finished,'localtime') AS day, SUM(added) FROM runs "
            "WHERE added>0 AND date(finished,'localtime')>=? GROUP BY day", (min(days),)):
            if day in days:
                days[day] = added
        history = c.execute("SELECT * FROM disk_history WHERE day>=? ORDER BY day",
                            (min(days),)).fetchall()
    disk = core.disk_usage()
    days_left = forecast(history, disk["free_gb"]) if disk else None
    return {
        "files": len(files), "bytes": sum(folders.values()), "seconds": round(sum(filter(None, seconds))),
        "measured": sum(s is not None for s in seconds), "processed": len(seconds),
        "largest": sorted(((p, sig[0]) for p, sig in files.items()), key=lambda x: -x[1])[:5],
        "folders": sorted(folders.items(), key=lambda x: -x[1]),
        "daily": list(days.items()), "days_left": days_left,
        "history_days": len(history),
    }
