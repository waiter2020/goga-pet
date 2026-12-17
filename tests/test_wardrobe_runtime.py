"""Exercise seven isolated WebP/mesh sets without reading private photos or settings."""

from __future__ import annotations

import json
import os
import shutil
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PyQt6.QtWidgets import QApplication

from src import env_check, surface, video_pet as pet
from tests.test_blossom_runtime import write_clip


OUTFITS = ("blossom", "piggy", "bear", "christmas", "christmas_sweater", "suit", "goga_king")
TAGS = pet.DAY_CLIPS + pet.NIGHT_CLIPS
COUNTS = (4, 3, 3, 4, 4, 1)


def write_portrait(folder: Path, skin: str, red: int) -> None:
    folder.mkdir(parents=True)
    meta = dict(id=skin, name="私人 " + skin, mouse_tracking=True, classic_keys=True,
                blink_start=2, wake_start=2, forward_wake=True, offwork_fps=30,
                sequences={"idle": [0, 0, 1, 2], "slam": [0, 1, 1, 2], "offwork": [0, 1, 2, 0]})
    if skin != "blossom":
        meta["portrait_rig"] = "blossom-v6"
    (folder / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    write_clip(folder / "poster.webp", red)
    for index, tag in enumerate(TAGS):
        write_clip(folder / f"{tag}.webp", red + index, 1 if tag == "offwork_sleep" else 3)
    header = struct.pack("<4s7H", b"GS01", 111, *COUNTS)
    (folder / "surface.bin").write_bytes(header + bytes([red]) * (111 * 111 * sum(COUNTS)))


class WardrobeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["test", "-platform", "offscreen"])

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.assets = self.root / "assets"
        self.public = self.assets / "skins"
        self.blossom = self.root / "GogaPet" / "skins" / "blossom"
        self.wardrobe = self.root / "GogaPet" / "wardrobe"
        self.settings = self.root / "settings.json"
        for index, skin in enumerate(OUTFITS, 1):
            if skin != "blossom":
                public = self.public / skin
                public.mkdir(parents=True)
                (public / "meta.json").write_text(json.dumps({"id": skin}), encoding="utf-8")
                write_clip(public / "idle.webp", 1)
            write_portrait(self.blossom if skin == "blossom" else self.wardrobe / skin, skin, 20 * index)
        (self.assets / "app_icon.ico").touch()
        for tag in pet.NIGHT_CLIPS:
            write_clip(self.assets / f"{tag}.webp", 2)
        self.draw = Mock(return_value=1)
        # Read the real binary format. Stub only the native draw call for public CI.
        library = Mock(render_portrait_v3=self.draw)
        timer = Mock()
        timer.return_value.is_off_work_active.return_value = False
        for guard in (
            patch.dict(os.environ, LOCALAPPDATA=str(self.root), GOGAPET_PRIVATE_SKIN=str(self.blossom),
                       GOGAPET_WARDROBE_DIR=str(self.wardrobe)),
            patch.multiple(pet, SKINS_DIR=str(self.public), CONFIG_DIR=str(self.root),
                           SETTINGS_PATH=str(self.settings), TODOS_PATH=str(self.root / "todos.json"),
                           OFFWORK_PATH=str(self.assets / "offwork.webp"),
                           OFFWORK_SLEEP_PATH=str(self.assets / "offwork_sleep.webp"),
                           GlobalInputDetector=Mock, WorkTimerCard=timer, TodoWindow=Mock()),
            patch.object(pet.VideoPetWidget, "_setup_tray"),
            patch.object(surface.ctypes, "CDLL", return_value=library),
        ):
            guard.start()
            self.addCleanup(guard.stop)

    def widget(self):
        widget = pet.VideoPetWidget()
        widget._timer.stop()
        widget._topmost_timer.stop()
        self.addCleanup(widget.deleteLater)
        self.addCleanup(widget._stop_loader)
        return widget

    def finish(self, widget, expected):
        for _ in range(3):
            decoder = widget._loader
            self.assertTrue(decoder.wait(5000))
            self.app.processEvents()
            if widget._loader is decoder:
                break
        self.assertEqual(widget._skin_id, expected)
        self.assertEqual(json.loads(self.settings.read_text(encoding="utf-8"))["skin"], expected)

    def test_switch_uses_the_selected_textures_depths_and_tracking(self):
        w = self.widget()
        self.assertEqual([info["id"] for info in w.skins_info], list(OUTFITS))
        for index, skin in enumerate(OUTFITS, 1):
            with self.subTest(skin=skin):
                if index > 1:
                    w.set_skin(skin)
                self.finish(w, skin)
                self.assertTrue(w.mouse_tracking and w.classic_keys and w.forward_wake)
                self.assertIs(w.idle_arrs[0], w.idle_arrs[1])
                self.assertIs(w.slam_arrs[1], w.slam_arrs[2])
                self.assertIs(w.offwork_arrs[0], w.offwork_arrs[-1])
                for offset, (tag, count) in enumerate(zip(TAGS, COUNTS)):
                    frames = getattr(w, tag + "_arrs")
                    self.assertEqual(len(frames), count)
                    self.assertEqual(frames[0][0, 0, 0], 20 * index + offset)
                    depth = w._surface.depths[tag]
                    self.assertEqual(len(depth), count)
                    self.assertEqual(depth[0, 0, 0], 20 * index)
                w._surface.render(w.mouse_arrs[-1], "mouse", 2, 1., (1., -1.), grip=1.,
                                  blink_index=2, lids=w.idle_arrs)
                args = self.draw.call_args.args
                self.assertEqual(args[5], 1)  # first blink pose
                self.assertGreater(args[-4], 0.)  # gaze
                self.assertLess(args[-3], 0.)
                self.assertGreater(args[-2], 0.)  # mouse hand
                self.assertLess(args[-1], 0.)
        self.finish(self.widget(), "goga_king")

    def test_switch_during_startup_and_sleep_preserves_the_final_choice(self):
        w = self.widget()
        w.set_skin("bear")
        self.finish(w, "bear")
        w._on_off_work_state_changed(True)
        for _ in range(3):
            w._advance_offwork(.05)
        self.assertEqual(w._state, "offwork_sleep")
        old = w._skin_token
        w.set_skin("christmas")
        w.set_skin("suit")
        w._on_skin_loaded(old)
        self.assertFalse(w.offwork_sleep_arrs)
        self.finish(w, "suit")
        self.assertEqual(w._state, "offwork")
        self.assertEqual(w.offwork_sleep_arrs[0][0, 0, 0], 125)
        self.finish(self.widget(), "suit")

    def test_missing_night_clip_after_discovery_restores_previous_outfit(self):
        w = self.widget()
        self.finish(w, "blossom")
        (self.wardrobe / "bear" / "offwork_sleep.webp").unlink()
        with self.assertLogs(level="ERROR"):
            w.set_skin("bear")
            self.finish(w, "blossom")
        self.assertEqual(w.offwork_sleep_arrs[0][0, 0, 0], 25)

    def test_mismatched_mesh_or_temporary_preview_preserves_user_choice(self):
        w = self.widget()
        self.finish(w, "blossom")
        w.set_skin("bear")
        self.finish(w, "bear")
        w.set_skin("suit", save=False)
        self.assertTrue(w._loader.wait(5000))
        self.app.processEvents()
        self.assertEqual(w._skin_id, "suit")
        self.assertEqual(w.settings["skin"], "bear")
        # Correct byte length but the mesh was built for a shorter typing clip.
        mesh = self.wardrobe / "piggy" / "surface.bin"
        data = mesh.read_bytes()
        mesh.write_bytes(struct.pack("<4s7H", b"GS01", 111, 4, 2, 4, 4, 4, 1) + data[18:])
        with self.assertLogs(level="ERROR"):
            w.set_skin("piggy")
            self.finish(w, "bear")

    def test_bad_or_partial_outfits_do_not_expose_public_assets(self):
        (self.wardrobe / "piggy" / "surface.bin").unlink()
        (self.wardrobe / "suit" / "offwork.webp").unlink()
        (self.wardrobe / "christmas" / "meta.json").write_text('{"id":"christmas"}')
        (self.wardrobe / "bear" / "meta.json").write_text('{"id":"suit","portrait_rig":"blossom-v6"}')
        self.assertEqual([s["id"] for s in pet.discover_skins()], ["blossom", "christmas_sweater", "goga_king"])

    def test_local_defaults_and_frozen_bundle_are_separate(self):
        with patch.dict(os.environ):
            os.environ.pop("GOGAPET_WARDROBE_DIR")
            os.environ.pop("GOGAPET_PRIVATE_SKIN")
            self.assertTrue(all(s["portrait"] for s in pet.discover_skins()))
            os.environ["GOGAPET_WARDROBE_DIR"] = ""
            self.assertEqual([s["id"] for s in pet.discover_skins() if s["portrait"]], ["blossom"])
        with patch.object(pet.sys, "frozen", True, create=True):
            self.assertFalse(any(s["portrait"] for s in pet.discover_skins()))
            self.assertTrue(env_check.check_assets(str(self.root)).ok)
            shutil.copytree(self.wardrobe, self.public, dirs_exist_ok=True)
            shutil.copytree(self.blossom, self.public / "blossom")
            for tag in pet.NIGHT_CLIPS:
                (self.assets / f"{tag}.webp").unlink()
            self.assertTrue(env_check.check_assets(str(self.root)).ok)
            bundled = pet.discover_skins()
            self.assertEqual([s["id"] for s in bundled], list(OUTFITS))
            self.assertTrue(all(Path(s["dir"]).parent == self.public for s in bundled))
            (self.public / "suit" / "offwork_sleep.webp").unlink()
            self.assertFalse(env_check.check_assets(str(self.root)).ok)
            self.assertNotIn("suit", [s["id"] for s in pet.discover_skins()])


if __name__ == "__main__":
    unittest.main()
