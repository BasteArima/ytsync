"""Weekly stable yt-dlp updates. Only the single download worker writes state."""

import json
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import venv
from importlib import metadata
from pathlib import Path

DAY = 86400


def version_key(version: str) -> tuple[int, ...]:
    # PyPI normalizes "2026.08.01" to "2026.8.1".
    if not re.fullmatch(r"[0-9]{4}\.[0-9]{1,2}\.[0-9]{1,2}(?:\.[0-9]+)?", version):
        raise ValueError("unexpected yt-dlp release version")
    return tuple(map(int, version.split(".")))


def latest_version() -> str:
    with urllib.request.urlopen("https://pypi.org/pypi/yt-dlp/json", timeout=15) as response:
        info = json.load(response)["info"]
    if info.get("yanked"):
        raise ValueError("withdrawn release")
    return info["version"]


def probe(path: Path, version: str) -> None:
    python = str(path / "bin/python")
    subprocess.run([python, "-I", "-c", "import yt_dlp_ejs, yt_dlp.extractor.youtube"],
                   timeout=30, check=True, capture_output=True)
    actual = subprocess.check_output([python, "-I", "-m", "yt_dlp", "--version"],
                                     timeout=30, text=True).strip()
    if version_key(actual) != version_key(version):
        raise ValueError("installed yt-dlp version mismatch")


def install(path: Path, version: str) -> None:
    # Only ever rebuild the inactive environment. Keep the system Python intact.
    if path.exists():
        shutil.rmtree(path)
    venv.create(path, with_pip=False, symlinks=True)
    subprocess.run([
        sys.executable, "-m", "pip", "--isolated", "--disable-pip-version-check",
        "--python", str(path / "bin/python"), "install", "--no-cache-dir",
        "--only-binary=:all:", "--index-url", "https://pypi.org/simple",
        f"yt-dlp[default]=={version}",
    ], check=True, timeout=240, capture_output=True)
    probe(path, version)


class Updater:
    def __init__(self, root: Path, enabled: bool):
        self.root = root
        self.enabled = enabled
        self.state = root / "state.json"
        self.slot = None
        self.next_check = 0
        self.failed = False
        self.loaded = False
        self.version = metadata.version("yt-dlp") if enabled else ""

    def command(self) -> list[str]:
        if self.slot:
            return [str(self.root / self.slot / "bin/python"), "-I", "-m", "yt_dlp"]
        return ["yt-dlp"]

    def status(self) -> dict:
        return {"enabled": self.enabled, "version": self.version,
                "next_check": self.next_check, "failed": self.failed}

    def _restore(self):
        if not self.state.exists():
            return
        data = json.loads(self.state.read_text())
        version = data["version"]
        if version_key(version) > version_key(self.version):
            slot = data["slot"]
            if slot not in ("a", "b"):
                return
            probe(self.root / slot, version)
            self.slot, self.version = slot, version
        if version_key(version) == version_key(self.version):
            self.next_check = int(data["next_check"])
            self.failed = bool(data["failed"])

    def _save(self, slot, version, failed):
        due = int(time.time()) + (DAY if failed else 7 * DAY)
        tmp = self.state.with_suffix(".tmp")
        tmp.write_text(json.dumps(dict(slot=slot, version=version, next_check=due, failed=failed)))
        tmp.replace(self.state)
        self.slot, self.version = slot, version
        self.failed, self.next_check = failed, due

    def check(self, log):
        if not self.enabled:
            return
        if not self.loaded:
            self.loaded = True
            try:
                self._restore()
            except Exception as exc:
                log("", f"yt-dlp: using bundled version ({exc})", "warn")
        if time.time() < self.next_check:
            return
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            latest = latest_version()
            if version_key(latest) > version_key(self.version):
                slot = "b" if self.slot == "a" else "a"
                install(self.root / slot, latest)
                self._save(slot, latest, False)
                message = f"updated to {latest}"
            else:
                self._save(self.slot, self.version, False)
                message = f"{self.version} is up to date"
        except Exception as exc:
            self.failed, self.next_check = True, int(time.time()) + DAY
            try:
                self._save(self.slot, self.version, True)
            except OSError:
                pass
            detail = str(exc)
            if isinstance(exc, subprocess.CalledProcessError) and exc.stderr:
                detail = exc.stderr.decode(errors="replace").strip()[-500:]
            log("", f"yt-dlp: update failed ({detail}), keeping {self.version}. Retry in 24h.", "error")
            return
        log("", f"yt-dlp: {message}. Next check in 7 days.")
