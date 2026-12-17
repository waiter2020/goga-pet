"""Run python -m tests.check_blossom with GOGAPET_PRIVATE_SKIN set to the finished skin directory."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from PyQt6.QtCore import QPoint
from PyQt6.QtWidgets import QApplication

from src import video_pet as pet


def track_patch(base, frame, x, y, radius=17):
    """Locate a small textured feature by minimum absolute luminance error."""
    patch = base[y-7:y+8, x-9:x+10, 1].astype(np.int16)
    region = frame[y-7-radius:y+8+radius, x-9-radius:x+10+radius, 1]
    windows = np.lib.stride_tricks.sliding_window_view(region, patch.shape)
    error = np.abs(windows-patch).sum(axis=(-1, -2))
    row, col = np.unravel_index(error.argmin(), error.shape)
    return np.array([x + col - radius, y + row - radius])


class BlossomAcceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["check_blossom", "-platform", "offscreen"])

    def setUp(self):
        source = os.environ.get("GOGAPET_PRIVATE_SKIN")
        self.assertTrue(source, "Set GOGAPET_PRIVATE_SKIN to the directory containing meta.json")
        self.assertTrue((Path(source) / "meta.json").is_file(), "Missing skin metadata")
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.settings = root / "settings.json"
        for guard in (
            patch.multiple(pet, CONFIG_DIR=temp.name, SETTINGS_PATH=str(self.settings),
                           TODOS_PATH=str(root / "todos.json")),
            patch.object(pet, "GlobalInputDetector"),
            patch.object(pet.VideoPetWidget, "_setup_tray"),
        ):
            guard.start()
            self.addCleanup(guard.stop)
        self.window = pet.VideoPetWidget()
        self.window._timer.stop()
        self.window._topmost_timer.stop()
        self.addCleanup(self.window.deleteLater)
        self.addCleanup(self.window._stop_loader)
        self.clock = self.window._last_tick
        # Only the pet's animation clock is simulated. Qt waits use real time.
        clock = patch.object(pet, "time", SimpleNamespace(perf_counter=lambda: self.clock))
        clock.start()
        self.addCleanup(clock.stop)

    def finish_loading(self, expected):
        w = self.window
        self.assertTrue(w._loader.wait(45000), "WebP decoder timed out")
        self.app.processEvents()
        self.assertEqual(w._skin_id, expected, "Unexpected skin fallback")
        self.assertEqual(json.loads(self.settings.read_text(encoding="utf-8"))["skin"], expected)
        for tag in (*pet.DAY_CLIPS, *pet.NIGHT_CLIPS):
            self.assertTrue(getattr(w, tag + "_frames"), f"Missing {expected}/{tag}")
        print(f"PASS loaded {expected}", flush=True)

    def tick(self, *, typing=False, mouse=False, enter=False):
        w = self.window
        w.input_detector.poll.return_value = ([], typing, enter, mouse, True)
        self.clock += 1 / 60
        w._tick()

    def check_motion(self, state):
        w = self.window
        expected = getattr(w, state + "_frames")
        minimum = 1 if state == "offwork_sleep" and len(expected) == 1 else 2
        indices, images = set(), set()
        for tick in range(1800):
            if w._state == state:
                frames, arrays, idx = w._current_clip_and_index()
                self.assertIs(frames, expected)
                self.assertTrue(0 <= idx < len(frames), f"{state} frame {idx} out of bounds")
                if idx not in indices:
                    indices.add(idx)
                    # Hash the actual displayed pixmap, excluding overlays such as Zzz.
                    # An advancing index with identical or invisible frames must fail.
                    alpha = arrays[idx][:, :, 3]
                    self.assertTrue(alpha.any() and not alpha.all(), f"Invalid {state} transparency")
                    image = frames[idx].toImage()
                    self.assertFalse(image.isNull())
                    images.add(hashlib.sha256(image.constBits().asstring(image.sizeInBytes())).digest())
                    if len(images) >= minimum:
                        for side in (140, 300, 520):
                            w.setFixedSize(side, side)
                            rendered = w.grab()
                            self.assertFalse(rendered.isNull(), f"{state} failed to render at {side}px")
                        print(f"PASS {w._skin_id}/{state}: {len(frames)} frames, "
                              f"sampled {len(indices)} indices, {len(images)} distinct images", flush=True)
                        return
            elif indices:
                break  # one-shot animation ended without enough distinct images
            self.tick(typing=state == "typing", mouse=state == "mouse", enter=state == "slam" and tick == 0)
        self.fail(f"{state}: observed {len(indices)} indices and {len(images)} images, ended in {w._state}")

    def night_signature(self):
        # The animation and sleeping image must both be replaced on a skin change.
        return tuple(hashlib.sha256(getattr(self.window, tag + "_arrs")[0]).digest()
                     for tag in pet.NIGHT_CLIPS)

    def test_original_poses_and_new_tracking(self):
        """A hold must not be replaced by slightly different images."""
        self.finish_loading("blossom")
        w = self.window
        counts = {"idle": (87, 7), "typing": (12, 12), "mouse": (31, 31),
                  "slam": (26, 21), "offwork": (241, 240), "offwork_sleep": (1, 1)}
        metadata = next(s["meta"] for s in w.skins_info if s["id"] == "blossom")
        for tag, expected in counts.items():
            with self.subTest(clip=tag):
                arrays = getattr(w, tag + "_arrs")
                hashes = [hashlib.sha256(frame).digest() for frame in arrays]
                distinct = len(set(hashes))
                self.assertEqual((len(arrays), distinct), expected)
                print(f"PASS {tag}: {distinct} distinct images in {len(arrays)} frames", flush=True)
        for field, frames in (("blink_start", w.idle_frames), ("wake_start", w.offwork_frames)):
            self.assertIs(type(metadata[field]), int)
            self.assertTrue(0 < metadata[field] < len(frames), f"{field} is outside the clip")

    def test_head_tracks_pointer_and_keyboard_is_anchored(self):
        self.finish_loading("blossom")
        w = self.window
        self.assertIsNotNone(w._surface)
        surface = w._surface
        for tag in (*pet.DAY_CLIPS, *pet.NIGHT_CLIPS):
            self.assertEqual(len(surface.depths[tag]), len(getattr(w, tag + "_arrs")))
        base = w.idle_arrs[0]
        shots = []
        now = 10.0
        for dx in [-3.0, 3.0]:
            for _ in range(12):
                now += 0.08
                frame = surface.render(base, "idle", 0, now, (dx, 0.0))
            self.assertTrue(surface.rendered)
            self.assertTrue((frame[:, :, :3] <= frame[:, :, 3:]).all())
            np.testing.assert_array_equal(frame[round(.81 * len(base)):], base[round(.81 * len(base)):])
            shots.append(frame.copy())
        self.assertGreater(np.count_nonzero(shots[0] != shots[1]), 10000)
        self.assertTrue(all(np.all(shot[[0, -1], :, 3] == 0) for shot in shots))
        print("PASS 3D tracking, grid counts, keyboard anchor and transparency", flush=True)

    def test_corner_pet_tracks_both_axes_and_reverses(self):
        self.finish_loading("blossom")
        w = self.window
        screen = self.app.primaryScreen().geometry()
        w.move(screen.bottomRight() - QPoint(w.width(), w.height()))
        surface = w._surface
        with patch.object(pet, "QCursor") as cursor:
            for point, sign in ((screen.topLeft(), -1), (screen.bottomRight(), 1)):
                cursor.pos.return_value = point
                for _ in range(45):
                    self.tick(mouse=True)
                    w.grab()
                self.assertEqual(w._state, "mouse")
                self.assertAlmostEqual(sign * surface._yaw, surface.MAX_YAW, delta=.002)
                self.assertAlmostEqual(sign * surface._pitch, surface.MAX_PITCH, delta=.002)
                self.assertGreater(sign * surface._eye_x, .95)
                self.assertGreater(sign * surface._eye_y, .95)
            cursor.pos.return_value = screen.center()
            self.tick(mouse=True)
            w.grab()
            self.assertLess(surface._eye_x, surface._yaw / surface.MAX_YAW, "eyes should lead the head")
            for _ in range(50):
                self.tick(mouse=True)
                w.grab()
            self.assertLess(abs(surface._yaw) + abs(surface._pitch), .005)

    def test_face_proportions_and_grip_in_nine_directions(self):
        self.finish_loading("blossom")
        w = self.window
        self.assertTrue(w.mouse_tracking)
        w.setFixedSize(440, 440)
        points = np.array([(192,111), (255,111), (225,160), (225,183),
                           (222,211), (166,151), (282,151)])
        def lengths(p):
            return np.linalg.norm(p[[0,2,3,5,0]] - p[[1,3,4,6,4]], axis=1)
        reference = w.mouse_arrs[-1]
        screen = w.screen().geometry()
        with patch.object(pet, "QCursor") as cursor:
            for dx in (-1,0,1):
                for dy in (-1,0,1):
                    cursor.pos.return_value = QPoint(
                        [screen.left(),screen.center().x(),screen.right()][dx+1],
                        [screen.top(),screen.center().y(),screen.bottom()][dy+1])
                    for _ in range(48):
                        self.tick(mouse=True)
                        w.grab()
                    self.assertEqual(w._grip, 1)
                    frame = w._surface._out.copy()
                    face = np.array([track_patch(reference, frame, x, y) for x,y in points])
                    np.testing.assert_allclose(lengths(face), lengths(points), atol=2)
                    nose = face[2] - points[2]
                    finger = track_patch(reference, frame, 376, 390) - (376,390)
                    mouse = track_patch(reference, frame, 388, 408) - (388,408)
                    np.testing.assert_allclose(finger, mouse, atol=1)
                    for axis, sign in enumerate((dx,dy)):
                        if sign:
                            self.assertGreater(nose[axis]*sign, 3)
                            # The pet faces the viewer. Pushing forward moves
                            # the grip toward us, while the gaze travels up.
                            self.assertGreater(mouse[axis]*sign*(1 if axis == 0 else -1), 3)
                    np.testing.assert_array_equal(frame[380:,:325], reference[380:,:325])
                    self.assertFalse(frame[-1,:,3].any() or frame[:,-1,3].any())

    def test_typing_reach_loop_and_release(self):
        self.finish_loading("blossom")
        w = self.window
        self.assertTrue(w.classic_keys)
        self.assertFalse(w.typing_cyclic)
        self.assertEqual((w.fps, w.typing_loop_start, w.slam_fps), (19, 5, 25))
        for _ in range(80):
            self.tick(mouse=True)
        self.assertEqual(w._grip, 1.)
        for tick in range(8):
            self.tick(typing=tick == 0)
            self.assertAlmostEqual(w._typing_idx, min(5., tick * 19 * 2.4 / 60))
        self.assertEqual(w._state, "typing")
        self.assertEqual(w._grip, 0.)
        for endpoint in (11, 5, 11):
            for _ in range(19):
                self.tick(typing=True)
            self.assertEqual(w._typing_idx, endpoint)
        for _ in range(38):
            self.tick()
        self.assertEqual(w._state, "typing")
        for _ in range(2):
            self.tick()
            if w._state == "retract_to_out":
                break
        self.assertEqual(w._typing_idx, 5.)
        self.tick()
        self.assertAlmostEqual(w._typing_idx, 5 - 19 * 1.8 / 60)
        self.tick(typing=True)
        self.assertEqual(w._state, "enter_typing")
        self.tick()
        self.assertEqual(w._state, "typing")
        for _ in range(50):
            self.tick()
        self.assertEqual(w._state, "idle")

    def test_1_3_source_match(self):
        if not os.environ.get("GOGAPET_BASE_SKIN"):
            self.skipTest("Set GOGAPET_BASE_SKIN to compare the archived 1.3 skin")
        self.finish_loading("blossom")
        base = Path(os.environ["GOGAPET_BASE_SKIN"])
        meta = json.loads((base / "meta.json").read_text(encoding="utf-8"))
        for tag in ("typing", "slam"):
            original = pet.decode_webp_clip(str(base / (tag + ".webp")))
            sequence = meta["sequences"].get(tag, range(len(original)))
            frames = getattr(self.window, tag + "_arrs")
            self.assertEqual(len(frames), len(sequence))
            for i, index in enumerate(sequence):
                frame = frames[i]
                if tag == "typing":
                    for region in (np.s_[:305], np.s_[:380,221:], np.s_[:409,221:348],
                                   np.s_[328:378,136:221]):
                        np.testing.assert_array_equal(frame[region], original[index][region])
                    # The fingers cover different keys as the hand moves.
                    area = np.s_[378:409,120:207]
                    r, g, b = original[index][area].astype(np.int16)[:, :, :3].transpose(2, 0, 1)
                    skin = (r-g > 38) & (r-b > 55)
                    np.testing.assert_array_equal(frame[area][skin], original[index][area][skin])
                else:
                    np.testing.assert_array_equal(frame[:360], original[index][:360])
                    if i in (0, len(sequence)-1):
                        np.testing.assert_array_equal(frame, original[index])

    def test_fixed_keycaps_and_brow_during_blinks(self):
        self.finish_loading("blossom")
        w = self.window
        for frame in w.typing_arrs:
            for area in (np.s_[345:,:80], np.s_[360:,:95], np.s_[375:,:108],
                         np.s_[383:,:116], np.s_[412:,:348], np.s_[388:,348:], np.s_[380:,364:]):
                np.testing.assert_array_equal(frame[area], w.typing_arrs[0][area])
            self.assertGreaterEqual(frame[370:390,109:129,3].min(), 250)
        np.testing.assert_array_equal(w.typing_arrs[6][378,116], w.typing_arrs[7][378,116])
        for frame in w.slam_arrs:
            for area in (np.s_[383:,:68], np.s_[410:], np.s_[389:,340:]):
                np.testing.assert_array_equal(frame[area], w.slam_arrs[0][area])
        for frame in w.idle_arrs[81:]:
            np.testing.assert_array_equal(frame[:124], w.idle_arrs[0][:124])
            np.testing.assert_array_equal(frame[147:], w.idle_arrs[0][147:])
            self.assertTrue(np.any(frame[128:143] != w.idle_arrs[0][128:143]))

    def test_left_keycaps_in_scaled_typing_paints(self):
        self.finish_loading("blossom")
        w = self.window
        for side in (140, 300, 312, 440, 520):
            w.setFixedSize(side, side)
            for _ in range(30):
                self.tick(typing=True)
            reference = None
            seen = set()
            for _ in range(44):
                self.tick(typing=True)
                seen.add(w._current_clip_and_index()[2])
                image = w.grab().toImage()
                # Include the left cuff and the top edge of the first white keys.
                region = image.copy(0, round(image.height() * .858),
                                    round(image.width() * .24), round(image.height() * .108))
                keys = region.constBits().asstring(region.sizeInBytes())
                if reference is None:
                    reference = keys
                self.assertEqual(keys, reference, f"Keycaps moved at {side}px")
            self.assertEqual(seen, set(range(5, 12)))

    def test_classic_enter_after_typing(self):
        self.finish_loading("blossom")
        w = self.window
        for _ in range(20):
            self.tick(typing=True)
        self.tick(enter=True)
        self.assertEqual(w._state, "retract_to_slam")
        self.assertAlmostEqual(w._typing_idx, 5 - 3.8 * 19 / 60)
        for _ in range(4):
            self.tick()
        self.assertEqual(w._state, "slam")
        self.tick()
        self.assertAlmostEqual(w._slam_idx, 25 * 1.85 / 60)
        self.tick(enter=True)
        self.assertFalse(w._slam_pending)
        self.assertAlmostEqual(w._slam_idx, 2 * 25 * 1.85 / 60)
        for _ in range(32):
            self.tick()
            self.assertEqual(w._shake_timer, 0)
        self.assertGreater(w._slam_idx, 15)
        self.tick(enter=True)
        self.assertAlmostEqual(w._slam_idx, 25 * 1.85 / 60)

    def test_night_cadence_and_wake(self):
        self.finish_loading("blossom")
        w = self.window
        w._on_off_work_state_changed(True)
        for _ in range(279):
            self.tick()
        self.assertEqual(w._state, "offwork")
        self.assertAlmostEqual(w._offwork_idx, 160 * 279/280, places=5)
        self.tick()
        self.tick()
        self.assertEqual(w._state, "offwork_sleep")
        self.assertIsNone(w._prev_arr)
        w._on_off_work_state_changed(False)
        self.assertIsNone(w._prev_arr)
        self.assertEqual(w._offwork_idx, 160)
        for _ in range(140):
            before = w._offwork_idx
            self.tick()
            self.assertGreater(w._offwork_idx, before)
        self.assertAlmostEqual(w._offwork_idx, 160 + 140/60 * (80 * 18/43), places=5)
        for _ in range(4):
            self.tick()
        self.assertEqual(w._state, "idle")

    def test_celebration_and_sleep_continuity(self):
        self.finish_loading("blossom")
        w = self.window
        self.assertTrue(w.forward_wake)
        self.assertAlmostEqual(w.wake_start / w.offwork_fps, 84/18)
        self.assertAlmostEqual((len(w.offwork_arrs)-1-w.wake_start) / w.wake_fps, 43/18)
        poses = w.offwork_arrs
        self.assertIs(poses[0], poses[-1])
        changes = [np.abs(a.astype(np.int16)-b).mean() for a,b in zip(poses, poses[1:])]
        self.assertGreater(min(changes), .1, "Frozen frame in the continuous take")
        self.assertLess(max(changes), 15, "Abrupt cut between video frames")
        for frame in poses:
            self.assertFalse(frame[[0,-1],:,3].any() or frame[:,[0,-1],3].any())
            np.testing.assert_array_equal(frame[383:,:68], poses[0][383:,:68])
            np.testing.assert_array_equal(frame[407:], poses[0][407:])
            np.testing.assert_array_equal(frame[386:, 349:], poses[0][386:, 349:])
        base = w.offwork_sleep_arrs[0]
        np.testing.assert_array_equal(poses[int(w.wake_start)], base)
        # Sample three complete breaths. The first frame must match exactly,
        # the shoulder should move and all supported areas must stay still.
        for i in range(73):
            now = 10 + i * 2 * np.pi / (24 * 1.64)
            out = w._surface.render(base, "offwork_sleep", 0, now, (.9, -.7))
            self.assertTrue(w._surface.rendered)
            np.testing.assert_array_equal(out[:, :280], base[:, :280])
            np.testing.assert_array_equal(out[322:], base[322:])
            if i % 12 == 0:
                np.testing.assert_array_equal(out, base)
            if i % 12 == 6:
                self.assertGreater(np.count_nonzero(out != base), 1000)

    def test_actual_pupils_travel_inside_both_lids(self):
        self.finish_loading("blossom")
        w = self.window
        surface = w._surface
        # Isolate iris displacement from the much larger movement of the head.
        # Measure dark-pixel centroids in both eyes in the original portrait space.
        for tag in ("idle", "mouse"):
            index = 0 if tag == "idle" else len(w.mouse_arrs)-1
            base = getattr(w, tag + "_arrs")[index]
            out = np.empty_like(base)
            centers = {}
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    self.assertTrue(surface._draw(
                        base.ctypes.data, surface.depths[tag][index].ctypes.data,
                        out.ctypes.data, 440, 111, 0, 0, 0., 0., 0., dx, dy, 0., 0.))
                    np.testing.assert_array_equal(out[180:], base[180:])
                    for left in (188, 240):
                        eye = out[126:138, left:left+24, :3].mean(axis=-1)
                        weight = np.maximum(82 - eye, 0)
                        self.assertGreater(weight.sum(), 1000)
                        yy, xx = np.indices(eye.shape)
                        centers[left, dx, dy] = (np.average(xx, weights=weight), np.average(yy, weights=weight))
            for left in (188, 240):
                for direction in (-1, 0, 1):
                    self.assertGreater(centers[left, 1, direction][0] - centers[left, -1, direction][0], 3)
                    self.assertGreater(centers[left, direction, 1][1] - centers[left, direction, -1][1], 2)

    def test_holding_mouse_blinks_without_mutating_the_hand_pose(self):
        self.finish_loading("blossom")
        w = self.window
        surface = w._surface
        i = len(w.mouse_arrs) - 1
        pose = w.mouse_arrs[i]
        original = pose.copy()
        for step in range(15):
            first = surface.render(pose, "mouse", i, 1 + step * .08, (.8, -.25)).copy()
        now = 1 + step * .08
        closed = surface.render(pose, "mouse", i, now, (.8, -.25),
                                blink_index=len(w.idle_arrs) - 1, lids=w.idle_arrs)
        self.assertGreater(np.count_nonzero(first[105:155] != closed[105:155]), 500)
        np.testing.assert_array_equal(first[200:], closed[200:])
        np.testing.assert_array_equal(pose, original)

    def test_real_animations_and_switching(self):
        w = self.window
        self.finish_loading("blossom")
        self.assertIs(w.settings["blossom_applied"], True)
        self.assertTrue(any(s["id"] == "piggy" for s in w.skins_info))
        self.check_motion("idle")
        self.check_motion("typing")
        self.check_motion("mouse")
        self.check_motion("slam")
        self.check_motion("idle")
        w._on_off_work_state_changed(True)
        self.check_motion("offwork")
        self.check_motion("offwork_sleep")
        original = self.night_signature()
        w.set_skin("piggy")
        self.finish_loading("piggy")
        piggy = next(s["meta"] for s in w.skins_info if s["id"] == "piggy")
        if piggy.get("portrait_rig") == pet.PORTRAIT_RIG:
            self.assertIsNotNone(w._surface)
            self.assertTrue(w.mouse_tracking)
        else:
            self.assertIsNone(w._surface)
        self.check_motion("offwork")
        self.check_motion("offwork_sleep")
        self.assertTrue(all(a != b for a, b in zip(original, self.night_signature())), "Stale night clips")
        w.set_skin("blossom")
        self.finish_loading("blossom")
        self.assertEqual(original, self.night_signature())
        self.check_motion("offwork")
        self.check_motion("offwork_sleep")
        w._on_off_work_state_changed(False)
        self.check_motion("idle")


if __name__ == "__main__":
    unittest.main()
