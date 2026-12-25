import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import core


class DownloadTests(unittest.TestCase):
    pl = {"folder": "test", "url": "https://example.org/list"}
    vid = "abcdefghijk"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        settings = patch.multiple(core, DOWNLOAD_ROOT=root, DB_PATH=root / "db",
                                  CONFIG_PATH=root / "config.json", _scan_cache={})
        settings.start()
        self.addCleanup(settings.stop)
        core.init_db()
        core.save_config({**core.DEFAULT_CONFIG, "min_free_gb": 0, "extra_args": ["--ipv4"]})
        core.store_index("test", [{"id": self.vid, "title": "test", "position": 1}])

    def run_download(self, *lines, rc=1, retry=False, status=None):
        with patch("core.subprocess.Popen") as popen:
            proc = popen.return_value
            proc.stdout = iter(lines)
            proc.returncode = rc
            result = (core.retry_lost(self.pl, [self.vid], status) if retry
                      else core.download_playlist(self.pl, status))
            args = popen.call_args.args[0]
            self.assertIn("--ipv4", args)
            self.assertIn("--no-abort-on-error", args)
            self.assertNotIn("--ignore-errors", args)
            self.assertNotIn("--no-warnings", args)
            return result

    def test_format_error_is_queued_and_diagnostic_is_logged(self):
        result = self.run_download(
            "WARNING: [youtube] abcdefghijk: n challenge solving failed",
            "   requests = [sensitive data]",
            "ERROR: [youtube] abcdefghijk: Requested format is not available")
        self.assertEqual(result, (False, 0, "download_failed"))
        stats = core.playlist_stats(self.pl)
        self.assertEqual((stats["pending"], stats["lost"]), (1, 0))
        self.assertIn("Requested format", stats["pending_items"][0]["problem"])
        logs = core.recent_log()
        self.assertTrue(any("challenge" in r["line"] and r["level"] == "warn" for r in logs))
        self.assertNotIn("sensitive data", str(logs))

    def test_unavailable_only(self):
        for reason in ("Private video", "Video unavailable", "This video is unavailable",
                       "Join this channel"):
            with self.subTest(reason=reason):
                result = self.run_download(f"ERROR: [youtube] {self.vid}: {reason}")
                self.assertEqual(result, (True, 0, ""))
                self.assertEqual(core.playlist_stats(self.pl)["lost_ids"], [self.vid])

    def test_progress_counts_videos_instead_of_tracks(self):
        events = []
        self.run_download(
            "[info] abcdefghijk: Downloading 1 format(s): 399+251",
            "[download] Destination: clip.f399.mp4",
            "[download] Destination: clip.f251.webm",
            "[info] 01234567890: Downloading 1 format(s): 18",
            "[download] Destination: next.mp4", rc=0, status=events.append)
        self.assertEqual([e["done"] for e in events], [1, 1, 2])

    def test_processing_error_alongside_private_video(self):
        result = self.run_download("ERROR: [youtube] abcdefghijk: Private video",
                                   "ERROR: Postprocessing: ffmpeg failed")
        self.assertEqual(result, (False, 0, "download_failed"))

    def test_retry_uses_the_same_failure_rules(self):
        core.set_problem("test", self.vid, "dead", "Private video")
        result = self.run_download("ERROR: [youtube] abcdefghijk: network unavailable",
                                   rc=0, retry=True)
        self.assertEqual(result, (False, 0, "download_failed"))
        self.assertEqual(core.pending_count(self.pl), 1)

    def test_success_clears_previous_format_error(self):
        core.set_problem("test", self.vid, "error", "Requested format is not available")
        core.ensure_folder("test")
        core.archive_path("test").write_text(f"youtube {self.vid}\n")
        self.assertEqual(self.run_download(rc=0), (True, 0, ""))
        self.assertEqual(core.problems("test"), {})
        self.assertEqual(core.pending_count(self.pl), 0)
