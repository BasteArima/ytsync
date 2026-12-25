import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import core
import overview

# Test the HTTP handlers and queue without starting the scheduler or contacting YouTube.
with patch("threading.Thread.start"), patch("core.init_db"):
    import app


class DashboardTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        cfg = patch.multiple(core, DOWNLOAD_ROOT=root, DB_PATH=root / "db",
                             CONFIG_PATH=root / "config.json", _scan_cache={})
        cfg.start()
        self.addCleanup(cfg.stop)
        core.init_db()
        app._q.clear()
        app._set_current(None)
        self.pl = {"folder": "Saved", "url": "https://example.org/playlist"}
        core.save_config({**core.DEFAULT_CONFIG, "min_free_gb": 0, "playlists": [self.pl]})
        self.client = app.app.test_client()
        for auth in (patch("extras.configured", return_value=True),
                     patch("app._authed", return_value=True)):
            auth.start()
            self.addCleanup(auth.stop)

    def test_only_youtube_video_links(self):
        for prefix in ("https://youtube.com/watch?v=", "https://youtu.be/",
                       "https://m.youtube.com/shorts/", "https://www.youtube.com/live/"):
            self.assertEqual(core.youtube_id(prefix + "abcdefghijk"), "abcdefghijk")
        for url in (None, "file:///etc/passwd", "https://youtu.be.evil.org/abcdefghijk",
                    "https://youtube.com/playlist?list=abcdefghijk", "https://youtu.be/no"):
            self.assertEqual(self.client.post("/api/direct", json={"url": url}).status_code, 400)
        r = self.client.post("/api/direct", json={"url": "https://youtu.be/abcdefghijk",
                                                  "folder": "../outside"})
        self.assertEqual(r.status_code, 400)
        self.assertFalse(app._q)

    def test_queue_and_cancel_individual_links(self):
        client = self.client
        app._enqueue("sync", "Saved")
        for vid in ("abcdefghijk", "123456789ab"):
            data = {"url": "https://youtu.be/" + vid + "?list=PLdemo", "folder": "Saved"}
            self.assertEqual(client.post("/api/direct", json=data).status_code, 202)
            self.assertEqual(client.post("/api/direct", json=data).status_code, 409)
        self.assertEqual(len(core.direct_list(waiting=True)), 2)
        client.delete("/api/queue?folder=Saved&video_id=abcdefghijk")
        self.assertEqual(len(app._q), 2)
        client.delete("/api/queue?folder=Saved&playlist=1")
        self.assertEqual(app._q[0]["video_id"], "123456789ab")
        client.delete("/api/queue")
        self.assertFalse(core.direct_list(waiting=True))

    def test_standalone_download_and_duplicate(self):
        data = {"url": "https://www.youtube.com/watch?v=abcdefghijk&list=PLdemo"}
        self.assertEqual(self.client.post("/api/direct", json=data).status_code, 202)

        def download(args, folder, status):
            self.assertIn("--no-playlist", args)
            self.assertEqual(args[-1], data["url"].split("&")[0])
            core.archive_path(folder).write_text("youtube abcdefghijk\n")
            return 0, ""

        with patch("core._ytdlp_stream", side_effect=download), patch("core.index_playlist") as index:
            app._run_job(app._q.pop(), app._destination("Inbox"))
            index.assert_not_called()
        self.assertEqual(core.direct_list()[0]["status"], "done")
        self.assertEqual(self.client.post("/api/direct", json=data).status_code, 409)
        self.assertEqual(sum(v for _, v in overview.summary()["daily"]), 1)

    def test_schedule_priority_and_config(self):
        self.assertEqual(self.client.post("/api/config", json={"check_interval": 5}).status_code, 400)
        self.assertEqual(self.client.post("/api/config", json={"quiet_hours": ["24"]}).status_code, 400)
        self.client.post("/api/config", json={"check_interval": 2, "schedule_hours": [4]})
        cfg = core.load_config()
        self.assertEqual(core.schedule_kind(cfg, 4), "sync")
        self.assertEqual(core.schedule_kind(cfg, 6), "check")
        self.assertIsNone(core.schedule_kind(cfg, 5))
        self.assertTrue(app._enqueue("check", "Saved")[0])
        self.assertTrue(app._enqueue("sync", "Saved")[0])
        self.assertEqual([j["kind"] for j in app._q], ["sync"])

    def test_fast_check_skips_download_on_unchanged_playlist(self):
        job = {"kind": "check", "folder": "Saved"}
        with patch("core.index_playlist", return_value=(True, [])), \
                patch("core.download_playlist", return_value=(True, 1, "")) as download:
            app._run_job(job, self.pl)
            download.assert_not_called()
            with patch("core.pending_count", return_value=1):
                app._run_job(job, self.pl)
                download.assert_called_once()

    def test_inventory_cache(self):
        core.ensure_folder("Saved")
        f = core.folder_path("Saved") / "clip.mkv"
        f.write_bytes(b"abc")
        (f.parent / "clip.f399.mp4").touch()
        with patch("overview.measure", return_value=120) as measure, patch("overview.time.sleep"):
            overview.collect()
            overview.collect()
            measure.assert_called_once()
            s = self.client.get("/api/overview").get_json()
            self.assertEqual((s["files"], s["bytes"], s["seconds"]), (1, 3, 120))
            f.write_bytes(b"changed")
            core.invalidate_scan()
            overview.collect()
            self.assertEqual(measure.call_count, 2)

    def test_forecast_requires_a_week_and_stable_capacity(self):
        rows = [("2026-01-01", 100, 500), ("2026-01-07", 90, 500)]
        self.assertIsNone(overview.forecast(rows, 90))
        rows.append(("2026-01-08", 86, 500))
        self.assertEqual(overview.forecast(rows, 86), 43)
        rows.append(("2026-01-09", 70, 600))
        self.assertIsNone(overview.forecast(rows, 70))
