import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import updater


class UpdateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.log = Mock()
        self.clock = self.mock("time.time", 1000000)
        self.mock("metadata.version", "2026.8.19")
        self.latest = self.mock("latest_version", "2026.12.12")
        self.install = self.mock("install")
        self.probe = self.mock("probe")
        self.u = updater.Updater(self.root, True)

    def mock(self, name, result=None):
        p = patch("updater." + name, return_value=result)
        self.addCleanup(p.stop)
        return p.start()

    def test_disabled(self):
        u = updater.Updater(self.root, False)
        u.check(self.log)
        self.latest.assert_not_called()
        self.assertEqual(u.command(), ["yt-dlp"])

    def test_schedule_and_active_version_survive_restart(self):
        self.u.check(self.log)
        self.install.assert_called_once_with(self.root / "a", "2026.12.12")
        self.assertEqual(self.u.next_check, 1000000 + 7 * updater.DAY)
        restarted = updater.Updater(self.root, True)
        restarted.check(self.log)
        self.probe.assert_called_once_with(self.root / "a", "2026.12.12")
        self.assertEqual(restarted.status(), self.u.status())
        self.latest.assert_called_once()
        self.clock.return_value = restarted.next_check
        self.latest.return_value = "2027.1.1"
        restarted.check(self.log)
        self.assertEqual(restarted.slot, "b")
        self.assertIn(str(self.root / "b" / "bin/python"), restarted.command())

    def test_install_failure_keeps_previous_and_retries_in_one_day(self):
        self.u.check(self.log)
        cmd = self.u.command()
        self.clock.return_value = self.u.next_check
        self.latest.return_value = "2027.1.1"
        self.install.side_effect = TimeoutError()
        self.u.check(self.log)
        restarted = updater.Updater(self.root, True)
        restarted.check(self.log)
        self.assertTrue(restarted.failed)
        self.assertEqual(restarted.command(), cmd)
        self.assertEqual(restarted.next_check, self.clock.return_value + updater.DAY)
        self.clock.return_value = restarted.next_check
        self.install.side_effect = None
        restarted.check(self.log)
        self.assertFalse(restarted.failed)
        self.assertEqual(restarted.version, "2027.1.1")

    def test_bad_environment_and_offline_fall_back_to_image(self):
        self.u.check(self.log)
        self.probe.side_effect = OSError()
        self.latest.side_effect = TimeoutError()
        restarted = updater.Updater(self.root, True)
        restarted.check(self.log)
        self.assertTrue(restarted.failed)
        self.assertEqual(restarted.command(), ["yt-dlp"])
        self.assertEqual(restarted.version, "2026.8.19")

    def test_no_downgrade_reinstall_or_prerelease(self):
        for release in ("2026.08.19", "2026.7.1", "2026.12.31.dev0"):
            self.latest.return_value = release
            self.u.next_check = 0
            self.u.check(self.log)
            self.install.assert_not_called()
            self.assertEqual(self.u.failed, "dev" in release)
