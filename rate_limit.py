"""Shared cooldown for the bundled and weekly-updated yt-dlp interpreters."""
import os
import sys
import time
from email.utils import parsedate_to_datetime
from pathlib import Path


def deadline(value, now):
    try:
        delay = int(value)
    except (TypeError, ValueError):
        try:
            delay = parsedate_to_datetime(value).timestamp() - now
        except (TypeError, ValueError, OverflowError, AttributeError, OSError):
            delay = 3600
    return int(now + max(60, min(delay, 30 * 86400)) + 1)


def until(path):
    try:
        end = int(path.read_text())
        return end if end > time.time() else 0
    except (OSError, ValueError):
        return 0


def command(base, path):
    interpreter = base[0] if "-m" in base else sys.executable
    return [interpreter, "-I", str(Path(__file__).resolve()), str(path)]


def main():
    # HTTP headers aren't available in the CLI error text. Intercept the
    # response before yt-dlp retries, logs any request data or skips this ID.
    import yt_dlp
    from yt_dlp.networking.exceptions import HTTPError

    path = Path(sys.argv.pop(1))
    if until(path):
        sys.exit(75)
    original = yt_dlp.YoutubeDL.urlopen

    def request(self, *args, **kwargs):
        try:
            return original(self, *args, **kwargs)
        except HTTPError as exc:
            if exc.status != 429:
                raise
            end = deadline(exc.response.headers.get("Retry-After"), time.time())
            tmp = path.with_suffix(f".{os.getpid()}.tmp")
            tmp.write_text(str(end))
            tmp.replace(path)
            print("ERROR: HTTP 429, ytsync paused", file=sys.stderr, flush=True)
            sys.exit(75)

    yt_dlp.YoutubeDL.urlopen = request
    yt_dlp.main()


if __name__ == "__main__":
    main()
