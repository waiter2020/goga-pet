"""Run with python -m unittest tests.test_blossom_runtime on Windows."""

from __future__ import annotations

import datetime
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image
from PyQt6.QtWidgets import QApplication

from src import video_pet as pet


def write_clip(path: Path, red: int, count: int = 1) -> None:
    # Tiny, distinct, lossless test frames exercise the actual WebP and Qt decoders.
    frames = [Image.new("RGBA", (12, 12), (red + index, 32, 48, 255)) for index in range(count)]
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=50, lossless=True)


class FrameTests(unittest.TestCase):
    def test_premultiply_transparency_and_rounding(self):
        rgba = np.random.default_rng(123).integers(0, 256, (32, 32, 4), dtype=np.uint8)
        rgba[0, :, 3] = 0
        rgba[1, :, 3] = 255
        result = pet._premultiplied_frame(Image.fromarray(rgba))
        expected = rgba.astype(np.int32)
        expected[:, :, :3] = (expected[:, :, :3] * expected[:, :, 3:] + 127) // 255
        self.assertLessEqual(np.abs(result - expected).max(), 1)
        np.testing.assert_array_equal(result[:, :, 3], rgba[:, :, 3])
        np.testing.assert_array_equal(result[:2], expected[:2])


class BlossomRuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication(["test", "-platform", "offscreen"])

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.skins = root / "skins"
        self.personal = self.skins / "blossom"
        self.settings = root / "settings.json"
        self.todos = root / "todos.json"
        self.before = {
            "skin": "bear", "pos": [32, 64], "size": 245, "always_on_top": False,
            "work_start_date": datetime.date.today().isoformat(), "work_accum_sec": 42.5,
            "off_work_time": "17:23", "unknown_setting": "保留",
        }
        self.settings.write_text(json.dumps(self.before), encoding="utf-8")
        self.todos.write_text('[{"id":"123","text":"test","done":false}]', encoding="utf-8")
        self.original_todos = self.todos.read_bytes()
        for skin in ("piggy", "bear", "blossom"):
            folder = self.skins / skin
            folder.mkdir(parents=True)
            meta = {"id": skin, "fps": 12, "typing_loop_start": 2, "mouse_loop_start": 1,
                    "slam_fps": 12, "slam_start_idle": 0, "slam_start_retract": 0,
                    "slam_impact_frame": 3, "slam_end_pose": "out", "offwork_fps": 12}
            (folder / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
            write_clip(folder / "poster.webp", 10)
            for tag in pet.DAY_CLIPS:
                write_clip(folder / f"{tag}.webp", 30, 6)
        write_clip(root / "offwork.webp", 70, 5)
        write_clip(root / "offwork_sleep.webp", 80)
        write_clip(self.personal / "offwork.webp", 100, 5)
        write_clip(self.personal / "offwork_sleep.webp", 120, 3)
        self.start_patch(patch.dict(os.environ, GOGAPET_PRIVATE_SKIN="", GOGAPET_WARDROBE_DIR=""))
        self.start_patch(patch.multiple(
            pet, SKINS_DIR=str(self.skins), CONFIG_DIR=str(root), SETTINGS_PATH=str(self.settings),
            TODOS_PATH=str(self.todos), OFFWORK_PATH=str(root / "offwork.webp"),
            OFFWORK_SLEEP_PATH=str(root / "offwork_sleep.webp"),
        ))
        self.start_patch(patch.object(pet.VideoPetWidget, "_setup_tray"))
        self.start_patch(patch.object(pet, "GlobalInputDetector"))

    def start_patch(self, patcher) -> None:
        # unittest.TestCase.enterContext is unavailable on Python 3.10.
        patcher.start()
        self.addCleanup(patcher.stop)

    def widget(self) -> pet.VideoPetWidget:
        widget = pet.VideoPetWidget()
        widget._timer.stop()
        widget._topmost_timer.stop()
        self.addCleanup(widget.deleteLater)
        self.addCleanup(widget._stop_loader)
        return widget

    def finish(self, widget: pet.VideoPetWidget) -> None:
        # Load failures can start a fresh fallback thread while delivering events.
        for _ in range(3):
            loader = widget._loader
            self.assertTrue(loader.wait(5000))
            self.app.processEvents()
            if widget._loader is loader:
                return
        self.fail("skin loader did not settle")

    def step(self, widget, ticks, *, typing=False, mouse=False, enter=False):
        for i in range(ticks):
            widget.input_detector.poll.return_value = ([], typing, enter and not i, mouse, True)
            with patch.object(pet.time, "perf_counter", return_value=widget._last_tick + 0.049):
                widget._tick()
            frames, _, index = widget._current_clip_and_index()
            self.assertTrue(0 <= index < len(frames))

    def test_upgrade_preserves_data_and_switches_once(self):
        widget = self.widget()
        self.finish(widget)
        saved = json.loads(self.settings.read_text(encoding="utf-8"))
        for key, value in self.before.items():
            self.assertEqual(saved[key], "blossom" if key == "skin" else value)
        self.assertIs(saved["blossom_applied"], True)
        self.assertEqual(self.todos.read_bytes(), self.original_todos)
        widget.set_skin("bear")
        self.finish(widget)
        restart = self.widget()
        self.finish(restart)
        self.assertEqual(restart._skin_id, "bear")

    def test_fresh_install_and_short_clips(self):
        self.settings.unlink()
        widget = self.widget()
        self.finish(widget)
        self.assertEqual(widget._skin_id, "blossom")
        self.step(widget, 15, mouse=True)
        self.assertEqual(widget._state, "mouse")
        self.step(widget, 10, typing=True, mouse=True)
        self.assertEqual(widget._state, "typing")
        self.step(widget, 2, enter=True)
        self.assertEqual(widget._state, "slam")
        self.step(widget, 25)
        self.assertEqual(widget._state, "idle")
        widget._on_off_work_state_changed(True)
        self.assertEqual(widget._state, "offwork")
        self.step(widget, 8)
        self.assertEqual(widget._state, "offwork_sleep")
        self.step(widget, 3)
        self.assertNotEqual(widget._current_clip_and_index()[2], 0)
        widget._on_off_work_state_changed(False)
        self.assertEqual(widget._state, "idle")

    def test_switch_during_offwork_refreshes_sleep_and_ignores_stale_signals(self):
        widget = self.widget()
        self.finish(widget)
        widget._on_off_work_state_changed(True)
        self.step(widget, 20)
        self.assertEqual(widget.offwork_sleep_arrs[0][0, 0, 0], 120)
        token = widget._skin_token
        widget.set_skin("piggy")
        self.assertFalse(widget.offwork_frames)
        self.assertFalse(widget.offwork_sleep_frames)
        widget._on_clip_ready(token, "offwork", [])
        widget._on_skin_failed(token)
        widget._on_skin_loaded(token)
        self.finish(widget)
        self.assertEqual(widget.offwork_arrs[0][0, 0, 0], 70)
        self.assertEqual(widget.offwork_sleep_arrs[0][0, 0, 0], 80)
        self.assertEqual(widget.settings["skin"], "piggy")
        self.step(widget, 20)
        self.assertEqual(widget._state, "offwork_sleep")
        widget.set_skin("blossom")
        self.finish(widget)
        self.assertEqual(widget.offwork_arrs[0][0, 0, 0], 100)

    def test_explicit_choice_while_loading_is_not_overwritten(self):
        widget = self.widget()
        widget.set_skin("piggy")
        self.finish(widget)
        self.assertEqual(self.widget()._skin_id, "piggy")

    def test_missing_private_clip_keeps_legacy_skin(self):
        (self.personal / "offwork_sleep.webp").unlink()
        widget = self.widget()
        self.finish(widget)
        self.assertEqual(widget._skin_id, "bear")
        self.assertNotIn("blossom_applied", widget.settings)

    def test_dev_path_is_only_used_in_source_builds(self):
        external = self.skins.parent / "preview"
        self.personal.rename(external)
        with patch.dict(os.environ, GOGAPET_PRIVATE_SKIN=str(external)):
            self.assertIn("blossom", [skin["id"] for skin in pet.discover_skins()])
            with patch.object(pet.sys, "frozen", True, create=True):
                self.assertNotIn("blossom", [skin["id"] for skin in pet.discover_skins()])

    def test_source_discovers_private_install_without_an_override(self):
        local = self.skins.parent / "local"
        external = local / "GogaPet" / "skins" / "blossom"
        external.parent.mkdir(parents=True)
        self.personal.rename(external)
        with patch.dict(os.environ, LOCALAPPDATA=str(local)):
            os.environ.pop("GOGAPET_PRIVATE_SKIN", None)
            self.assertIn("blossom", [skin["id"] for skin in pet.discover_skins()])
            os.environ["GOGAPET_PRIVATE_SKIN"] = ""
            self.assertNotIn("blossom", [skin["id"] for skin in pet.discover_skins()])

    def test_bad_hold_index_falls_back_without_migration(self):
        path = self.personal / "meta.json"
        meta = json.loads(path.read_text(encoding="utf-8"))
        meta["sequences"] = {"idle": [0, 6]}
        path.write_text(json.dumps(meta), encoding="utf-8")
        widget = self.widget()
        self.finish(widget)
        self.assertEqual(widget._skin_id, "bear")
        self.assertNotIn("blossom_applied", widget.settings)

    def test_corrupt_private_clip_restores_previous_skin_without_migrating(self):
        (self.personal / "offwork.webp").write_bytes(b"invalid webp")
        with self.assertLogs(level="ERROR"):
            widget = self.widget()
            self.finish(widget)
        self.assertEqual(widget._skin_id, "bear")
        self.assertEqual(widget.offwork_arrs[0][0, 0, 0], 70)
        self.assertEqual(json.loads(self.settings.read_text(encoding="utf-8")), self.before)

    def test_broken_poster_is_rejected_before_loading(self):
        (self.personal / "poster.webp").write_bytes(b"invalid webp")
        with self.assertLogs(level="ERROR"):
            widget = self.widget()
            self.finish(widget)
        self.assertEqual(widget._skin_id, "bear")
        self.assertNotIn("blossom_applied", widget.settings)

    def test_atomic_settings_write_failure_preserves_old_file(self):
        with patch.object(pet.os, "replace", side_effect=PermissionError), self.assertLogs(level="ERROR"):
            pet.save_settings({"skin": "blossom"})
        self.assertEqual(json.loads(self.settings.read_text(encoding="utf-8")), self.before)


if __name__ == "__main__":
    unittest.main()
