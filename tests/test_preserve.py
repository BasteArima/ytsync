import os
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import core
import library
import maintenance
import preserve
import rate_limit

with patch("threading.Thread.start"), patch("core.init_db"):
    import app


class PreservationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for setting in (patch.multiple(core, DOWNLOAD_ROOT=root / "media", DB_PATH=root / "db",
                                       CONFIG_PATH=root / "config.json", _scan_cache={}),
                        patch("extras.configured", return_value=True), patch("app._authed", return_value=True),
                        patch("preserve.stop", threading.Event()), patch("app._q", [])):
            setting.start()
            self.addCleanup(setting.stop)
        core.save_config({**core.DEFAULT_CONFIG, "min_free_gb": 0})
        core.init_db()
        core.ensure_folder("Inbox")
        self.file = core.folder_path("Inbox") / "Movie [abcdefghijk].mkv"
        self.file.write_bytes(b"damaged")
        self.path = str(self.file.relative_to(core.DOWNLOAD_ROOT))
        self.key = library.key(self.path)
        self.client = app.app.test_client()
        self.url = "/api/preserve"

    def test_deadlines_and_requeue(self):
        self.assertEqual(rate_limit.deadline("7200", 0), 7201)
        self.assertEqual(rate_limit.deadline("Thu, 01 Jan 1970 02:00:00 GMT", 0), 7201)
        self.assertEqual(rate_limit.deadline(None, 0), 3601)
        self.assertEqual(rate_limit.deadline("?", 0), 3601)
        limit = core.CONFIG_PATH.parent / "retry-after"
        limit.write_text(str(int(time.time()) + 600))
        job = dict(kind="direct", folder="Inbox", video_id="123456789ab")
        with patch("core.retry_lost", return_value=(False, 0, "download_failed")):
            app._run_job(job, {"folder": "Inbox"})
        self.assertEqual(app._q, [job])
        self.assertGreater(core.cooldown(), time.time())
        limit.write_text("0")
        self.assertFalse(core.cooldown())

    def test_auth_and_cancel(self):
        with patch("app._authed", return_value=False):
            self.assertEqual(self.client.post(self.url+"/scan", json=dict(all=True)).status_code, 401)
        self.assertEqual(self.client.post(self.url+"/scan", json=dict(key=self.key)).status_code, 202)
        self.assertEqual(self.client.post(self.url+"/scan", json=dict(all=True)).status_code, 409)
        self.client.delete(self.url+"/scan")
        with patch("preserve.check_file", return_value=None):
            self.assertFalse(preserve.scan_step())
        scan = self.client.get(self.url).json["scan"]
        self.assertTrue(scan["cancelled"])
        self.assertEqual(scan["done"], 0)

    def test_cache_sweep(self):
        cache = core.CONFIG_PATH.parent / "previews"
        cache.mkdir()
        for name in (self.key+".jpg", "0"*32+".jpg", "other.jpg", "1"*32+".jpg"):
            p = cache / name
            p.write_bytes(b"jpg")
            if not name.startswith("1"*32):
                os.utime(p, (1, 1))
        maintenance.prune_previews()
        self.assertEqual(len(list(cache.iterdir())), 3)
        self.assertFalse((cache / ("0"*32+".jpg")).exists())

    def test_link_requires_confirm_and_fresh_hash(self):
        second = self.file.with_name("copy.mkv")
        second.write_bytes(self.file.read_bytes())
        audit = maintenance.audit()
        maintenance.save("audit", audit)
        group = audit["groups"][0]
        source, target = group["pairs"][0]
        data = dict(at=audit["at"], sha=group["sha256"], source=source, target=target)
        self.assertEqual(self.client.post(self.url+"/link", json=data).status_code, 400)
        second.write_bytes(b"changed")
        with self.assertRaises(OSError):
            preserve.link_pair(source, target, group["sha256"])
        self.assertEqual(second.read_bytes(), b"changed")
        second.write_bytes(self.file.read_bytes())
        preserve.link_pair(source, target, group["sha256"])
        self.assertTrue(second.samefile(self.file))

    def stage(self, fail=False):
        self.client.post(self.url+"/scan", json=dict(all=True))
        good = (1920, 1080, "vp9", "opus", 60, None)
        with patch("maintenance.probe", return_value=good), patch("preserve.decode", return_value="decode_error"):
            preserve.scan_step()
        self.assertEqual(self.client.post(self.url+"/prepare", json=dict(key=self.key)).status_code, 202)

        def download(job, tmp):
            if fail:
                raise ValueError("unavailable")
            p = tmp / "copy.mkv"
            p.write_bytes(b"verified copy")
            return p

        with patch("preserve.download", side_effect=download), patch("maintenance.probe", return_value=good), \
                patch("preserve.decode", return_value=None):
            self.assertTrue(preserve.work())
            if not fail:
                preserve.verify(maintenance.load("repair"))
        self.assertEqual(self.file.read_bytes(), b"damaged")
        return maintenance.load("repair")

    def test_deleted_video_preserved(self):
        self.assertEqual(self.stage(True)["state"], "unavailable")
        self.assertEqual(self.file.read_bytes(), b"damaged")

    def test_confirm_original_kept(self):
        job = self.stage()
        self.assertEqual(job["state"], "ready")
        self.assertEqual(self.client.post(self.url+"/review", json=dict(action="replace")).status_code, 409)
        data = dict(action="replace", token=job["token"])
        self.assertEqual(self.client.post(self.url+"/review", json=data).status_code, 200)
        self.assertEqual(self.file.read_bytes(), b"verified copy")
        self.assertEqual((core.DOWNLOAD_ROOT / maintenance.load("repair")["backup"]).read_bytes(), b"damaged")
        self.assertEqual(len(list(library.files_index())), 1)

    def test_changed_original_never_overwritten(self):
        data = dict(action="replace", token=self.stage()["token"])
        self.file.write_bytes(b"new original")
        self.assertEqual(self.client.post(self.url+"/review", json=data).status_code, 409)
        self.assertEqual(self.file.read_bytes(), b"new original")

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg unavailable")
    def test_valid_and_truncated(self):
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=160x90",
                        "-f", "lavfi", "-i", "anullsrc", "-t", "4", "-c:v", "mpeg4",
                        "-c:a", "aac", "-y", str(self.file)], check=True)
        self.assertIsNone(preserve.decode(self.file, 4, threading.Event()))
        with self.file.open("rb+") as f:
            f.truncate(self.file.stat().st_size // 2)
        self.assertTrue(preserve.decode(self.file, 4, threading.Event()))
