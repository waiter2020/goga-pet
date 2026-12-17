"""Check the macOS entry point without touching an installed copy or its data."""

import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtCore import QLockFile

import main
from src import env_check


class MacStartupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.profile = self.root / "测试用户"
        self.bundle = self.root / "阿缘桌宠.app" / "Contents" / "Frameworks"
        self.start_patch(patch.object(sys, "platform", "darwin"))
        self.start_patch(patch.object(sys, "frozen", True, create=True))
        self.start_patch(patch.object(sys, "_MEIPASS", str(self.bundle), create=True))
        self.start_patch(patch.dict(os.environ, AYUAN_DATA_DIR=str(self.profile)))

    def start_patch(self, change):
        change.start()
        self.addCleanup(change.stop)

    def test_read_only_bundle_and_separate_profile(self):
        self.assertEqual(env_check.resource_dir(), str(self.bundle))
        self.assertEqual(env_check.data_dir(), str(self.profile))
        self.assertTrue(env_check.check_data_dir().ok)
        self.assertTrue(self.profile.is_dir())
        self.assertFalse(self.bundle.exists())
        del os.environ["AYUAN_DATA_DIR"]
        self.assertEqual(Path(env_check.data_dir()),
                         Path.home() / "Library" / "Application Support" / "AyuanPet")

    def test_single_instance_lock(self):
        self.assertTrue(main._ensure_single_instance())
        lock = main._ensure_single_instance._lock
        try:
            self.assertIsInstance(lock, QLockFile)
            self.assertFalse(main._ensure_single_instance())
        finally:
            lock.unlock()
            del main._ensure_single_instance._lock

    def test_cocoa_required_even_with_offscreen(self):
        platforms = self.bundle / "PyQt6" / "Qt6" / "plugins" / "platforms"
        platforms.mkdir(parents=True)
        (platforms / "libqoffscreen.dylib").touch()
        self.assertFalse(env_check.check_qt_platform_plugin().ok)
        (platforms / "libqcocoa.dylib").touch()
        self.assertTrue(env_check.check_qt_platform_plugin().ok)
        with patch.object(sys, "platform", "win32"):
            self.assertFalse(env_check.check_qt_platform_plugin().ok)
            (platforms / "qwindows.dll").touch()
            self.assertTrue(env_check.check_qt_platform_plugin().ok)

    def test_packaged_renderer_must_load_and_export_draw_function(self):
        with patch("ctypes.CDLL") as load:
            self.assertTrue(env_check.check_mac_renderer().ok)
            load.assert_called_once_with(str(self.bundle / "libGogaSurface.dylib"))
            load.return_value = object()
            self.assertFalse(env_check.check_mac_renderer().ok)
            load.side_effect = OSError("wrong architecture")
            self.assertFalse(env_check.check_mac_renderer().ok)

    def test_imported_wardrobe_uses_bundled_icon(self):
        for rel in env_check.REQUIRED_ASSETS:
            path = self.bundle / "assets" / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        skins = self.profile / "skins"
        with patch.object(env_check, "mac_wardrobe_dir", return_value=str(skins)):
            self.assertFalse(env_check.check_assets().ok)
            for rel in env_check.WARDROBE_FILES:
                path = skins / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
            self.assertTrue(env_check.check_assets().ok)
            (skins / "blossom" / "surface.bin").unlink()
            self.assertFalse(env_check.check_assets().ok)

    def test_selftest_uses_disposable_profile_by_default(self):
        del os.environ["AYUAN_DATA_DIR"]
        os.environ.pop("QT_QPA_PLATFORM", None)
        profiles = []

        def run():
            self.assertEqual(os.environ["AYUAN_SELFTEST"], "1")
            self.assertEqual(os.environ["QT_QPA_PLATFORM"], "offscreen")
            profiles.append(Path(env_check.data_dir()))
            self.assertTrue(profiles[-1].is_dir())
            return 0

        with patch.object(main, "_run_self_test", run):
            self.assertEqual(main.main(["--selftest"]), 0)
            self.assertFalse(profiles[0].exists())
            self.profile.mkdir()
            os.environ["AYUAN_DATA_DIR"] = str(self.profile)
            self.assertEqual(main.main(["--selftest"]), 0)
            self.assertEqual(profiles[1], self.profile)

    def test_cli_report_uses_stdout_before_disk(self):
        with patch.object(sys, "stdout", io.StringIO()) as stream:
            self.assertEqual(main.main(["--version"]), 0)
            self.assertIn(main.APP_VERSION, stream.getvalue())
        self.assertFalse(self.profile.exists())
        with patch.object(sys, "stdout", None), patch.object(sys, "__stdout__", None):
            env_check.emit("自检报告")
        report = self.profile / env_check.REPORT_FILENAME
        self.assertEqual(report.read_text(encoding="utf-8"), "自检报告")


if __name__ == "__main__":
    unittest.main()
