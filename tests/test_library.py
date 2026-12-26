import json
import os
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

import core
import library
import maintenance

with patch("threading.Thread.start"), patch("core.init_db"):
    import app


class LibraryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        cfg = patch.multiple(core, DOWNLOAD_ROOT=root / "media", DB_PATH=root / "db",
                             CONFIG_PATH=root / "config.json", _scan_cache={})
        cfg.start()
        self.addCleanup(cfg.stop)
        self.pl = dict(folder="Saved", url="https://example.org/list")
        core.save_config({**core.DEFAULT_CONFIG, "min_free_gb": 0, "playlists": [self.pl]})
        core.init_db()
        core.ensure_folder("Saved")
        self.p = core.folder_path("Saved") / "Movie [abcdefghijk].mkv"
        self.p.write_bytes(b"0123456789")
        self.client = app.app.test_client()
        self.url = "/api/library/" + library.key(str(self.p.relative_to(core.DOWNLOAD_ROOT)))
        for p in (patch("extras.configured", return_value=True),
                  patch("app._authed", return_value=True)):
            p.start()
            self.addCleanup(p.stop)

    def test_media_auth_range_and_symlink(self):
        with patch("app._authed", return_value=False):
            for url in (self.url, self.url+"/video", self.url+"/preview", "/api/maintenance"):
                self.assertEqual(self.client.get(url).status_code, 401)
        with self.client.get(self.url+"/video", headers={"Range": "bytes=3-5"}) as r:
            self.assertEqual(r.status_code, 206)
            self.assertEqual(r.data, b"345")
            self.assertEqual(r.headers["Content-Range"], "bytes 3-5/10")
            self.assertEqual(r.mimetype, "video/x-matroska")
        self.assertEqual(self.client.get(self.url+"/video", headers={"Range":"bytes=99-"}).status_code, 416)
        self.assertEqual(self.client.get("/api/library/bad/video").status_code, 404)
        self.p.unlink()
        if os.name != "nt":
            self.p.symlink_to(core.CONFIG_PATH)
        self.assertEqual(self.client.get(self.url+"/video").status_code, 404)

    def test_rescued_and_author(self):
        core.store_index("Saved", [dict(id="abcdefghijk", title="Before", position=1,
                                        author="Channel", channel="UC123")])
        core.store_index("Saved", [dict(id="abcdefghijk", title="[Private video]", position=1)])
        core.set_problem("Saved", "abcdefghijk", "ghost", "Private video")
        item = self.client.get("/api/library").json["items"][0]
        self.assertEqual(item["position"], 1)
        self.assertEqual((item["title"], item["author"], item["status"]), ("Before", "Channel", "rescued"))
        self.assertEqual(self.client.post("/api/library/metadata", json={"folder":"Saved"}).json["count"], 0)

    def test_sidecars_and_metadata_only(self):
        def fake(args, **kw):
            self.assertIn("--skip-download", args)
            self.assertIn("--no-playlist", args)
            self.assertIn("--write-subs", args)
            out = Path(args[args.index("-o")+1]).parent
            (out/"media.jpg").write_bytes(b"image")
            (out/"media.en.vtt").write_text("WEBVTT\n")
            return type("Response", (), dict(returncode=0, stdout=json.dumps(
                dict(id="abcdefghijk", title="A & B", description="x < y", upload_date="20250201",
                     channel="Demo", channel_id="UC123", secret="excluded"))))
        self.assertEqual(self.client.post("/api/library/metadata", json={"folder":"Saved"}).json["count"], 1)
        with patch("library.next_job", 0), patch("library.subprocess.run", side_effect=fake):
            library.work()
            nfo = self.p.with_suffix(".nfo")
            self.assertEqual(ET.parse(nfo).findtext("title"), "A & B")
            self.assertEqual(ET.parse(nfo).findtext("premiered"), "2025-02-01")
            self.assertTrue(library.sibling(self.p,"-poster.jpg").exists())
            self.assertEqual(self.client.get(self.url).json["tracks"], ["en"])
            nfo.write_text("manual edit")
            library.fetch(str(self.p.relative_to(core.DOWNLOAD_ROOT)), "abcdefghijk")
            self.assertEqual(nfo.read_text(), "manual edit")
            self.assertEqual(self.p.read_bytes(), b"0123456789")

    def test_audit_different_content_and_hardlinks(self):
        core.ensure_folder("Inbox")
        f = core.folder_path("Inbox") / self.p.name
        f.write_bytes(b"012345678X")
        report = maintenance.audit()
        self.assertEqual(len(report["repeated"]), 1)
        self.assertFalse(report["groups"])
        f.write_bytes(self.p.read_bytes())
        core.invalidate_scan()
        self.assertEqual(maintenance.audit()["saving"], 10)
        f.unlink()
        os.link(self.p, f)
        core.invalidate_scan()
        self.assertEqual(maintenance.audit()["saving"], 0)

    def test_embedded_id_is_explicit_and_tied_to_file_signature(self):
        path = self.p.with_name("old title.mp4")
        self.p.rename(path)
        comment = "Video URL: https://youtu.be/123456789ab?list=PLdemo\nOther: https://youtu.be/abcdefghijk"
        tags = json.dumps({"format":{"tags":{"comment":comment}}})
        with patch("maintenance.subprocess.check_output", return_value=tags):
            maintenance.inspect_tags(library.overview.inventory())
        self.assertEqual(library.catalog()[0]["id"], "123456789ab")
        path.write_bytes(b"another file")
        core.invalidate_scan()
        self.assertIsNone(library.catalog()[0]["id"])
        tags = json.dumps({"format":{"tags":{"comment":comment+"\nVideo URL: https://youtu.be/abcdefghijk"}}})
        with patch("maintenance.subprocess.check_output", return_value=tags):
            self.assertIsNone(maintenance.embedded_id(path.relative_to(core.DOWNLOAD_ROOT)))

    def test_integrity_report_only(self):
        core.archive_path("Saved").write_text("youtube 11111111111\n")
        with patch("maintenance.subprocess.check_output", return_value=b'{"streams":[]}'):
            maintenance.inspect_files()
        report = self.client.get("/api/maintenance").json
        self.assertEqual(report["issues"][0][1], "no_video")
        self.assertEqual(report["missing"]["Saved"], ["11111111111"])
        self.assertEqual(self.p.read_bytes(), b"0123456789")

    def test_recovery_is_bounded_and_alert_clears(self):
        for vid in ["123456789ab", "123456789cd"]:
            core.set_problem("Saved", vid, "error", "Requested format is not available")
        core.log("Saved", "n challenge solving failed", "warn")
        with patch.object(core.downloader, "enabled", True), patch.object(core.downloader, "check") as update, \
                patch.object(core.downloader, "next_check", 100), patch("core.retry_lost") as retry:
            for i in range(2):
                maintenance.recover(self.pl, "2024", lambda x: None)
            update.assert_called_once()
            retry.assert_called_once()
        with core.db() as c:
            c.executemany("INSERT INTO runs (folder,kind,ok) VALUES ('Saved','sync',?)", [(0,), (0,)])
        self.assertEqual(maintenance.diagnostics()[0]["action"], "format")
        with core.db() as c:
            c.execute("INSERT INTO runs (folder,kind,ok) VALUES ('Saved','sync',1)")
        self.assertFalse(maintenance.diagnostics())
