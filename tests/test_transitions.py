"""Deterministic 60 Hz playback tests using small, in-memory clips."""
from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import DEFAULT, Mock, patch

import numpy as np
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication

from src import video_pet as pet


class TransitionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["test", "-platform", "offscreen"])

    def setUp(self):
        with patch.multiple(
            pet, load_settings=lambda: {"always_on_top": False},
            discover_skins=lambda: [{"id": pet.PERSONAL_SKIN}], GlobalInputDetector=Mock,
            WorkTimerCard=DEFAULT, TodoWindow=DEFAULT,
        ), patch.multiple(pet.VideoPetWidget, _setup_tray=DEFAULT, set_skin=DEFAULT):
            w = self.w = pet.VideoPetWidget()
        self.addCleanup(w.deleteLater)
        w._timer.stop()
        w._topmost_timer.stop()
        w._last_tick = 10.0
        w._offwork_mode = False
        w._surface = Mock()
        w._sequences = {}
        w._configure_clips(dict(
            fps=36, typing_loop_start=8, mouse_fps=40, mouse_loop_start=18,
            slam_fps=42, slam_start_idle=0, slam_start_retract=0,
            slam_impact_frame=23, slam_end_pose="out", offwork_fps=30,
            wake_start=82, sleep_fps=6,
        ))
        for tag, length in zip(pet.DAY_CLIPS + pet.NIGHT_CLIPS, (87, 25, 31, 41, 152, 18)):
            clip = [np.full((8, 8, 4), i, dtype=np.uint8) for i in range(length)]
            w._on_clip_ready(w._skin_token, tag, clip)
        clock = patch.object(pet, "time", SimpleNamespace(perf_counter=lambda: w._last_tick + 1 / 60))
        clock.start()
        self.addCleanup(clock.stop)

    def tick(self, *, typing=False, mouse=False, enter=False):
        keys = [("a", 0.5)] if typing else []
        self.w.input_detector.poll.return_value = keys, typing, enter, mouse, True
        self.w._tick()
        return self.w._current_clip_and_index()[2]

    def test_surface_loader_defers_pixmap_allocation(self):
        w = self.w
        self.assertEqual(w._timer.timerType(), Qt.TimerType.PreciseTimer)
        with patch.object(pet, "_as_pixmap", wraps=pet._as_pixmap) as convert:
            w._on_clip_ready(w._skin_token, "idle", w.idle_arrs)
            self.tick()
            convert.assert_not_called()
            self.assertFalse(w.idle_frames[0].isNull())
            convert.assert_called_once()

    def test_retrace_from_far_end_before_slam(self):
        w = self.w
        for action, end in (("mouse", 30), ("typing", 24)):
            with self.subTest(action=action):
                for _ in range(80):
                    if self.tick(**{action: True}) == end and w._state == action:
                        break
                else:
                    self.fail(f"Never reached end of {action}")
                actual = [self.tick(enter=i == 0) for i in range(end)]
                self.assertEqual(actual, list(range(end - 1, -1, -1)))
                self.assertEqual(w._state, "slam")
                for _ in range(75):
                    self.tick()
                self.assertEqual(w._state, "idle")

    def test_repeated_enter_does_not_cut_off_recovery(self):
        w = self.w
        impacts = []
        for t in range(160):
            self.tick(enter=t in (0, 37, 40, 42))
            if w._shake_timer > 0.11:
                impacts.append(t)
        self.assertEqual(len(impacts), 2)
        self.assertGreaterEqual(impacts[1] - impacts[0], 57)
        self.assertEqual(w._state, "idle")

    def test_cyclic_typing_does_not_repeat_or_reverse_at_the_seam(self):
        w = self.w
        w._configure_clips(dict(fps=60, typing_loop_start=8, typing_cyclic=True))
        indices = [self.tick(typing=True) for _ in range(8+3*17)]
        self.assertEqual(indices, list(range(8)) + list(range(8,25))*3)
        # One frame from the wrap point: finish the beat before lifting.
        self.assertEqual([self.tick(enter=True) for _ in range(5)], [8,7,6,5,4])

    def test_single_tap_after_grip_and_flick_after_typing(self):
        w = self.w
        w._configure_clips(dict(fps=60, typing_loop_start=16, typing_cyclic=True,
                                mouse_fps=60, mouse_tracking=True))
        w._on_clip_ready(w._skin_token, "typing", w.typing_arrs * 3)
        for _ in range(80):
            self.tick(mouse=True)
        self.assertEqual(w._grip, 1)
        self.assertEqual(self.tick(mouse=True), len(w.mouse_frames) - 1)
        reached = []
        for i in range(72):
            idx = self.tick(typing=i==0)
            if w._state == "typing":
                reached.append(idx)
        self.assertGreater(len(reached), 12)
        self.assertEqual(w._grip, 0)
        for i in range(80):
            self.tick(mouse=i==0)
        self.assertEqual(w._state, "mouse")
        self.assertEqual(w._grip, 1)

    def test_mouse_retracts_to_idle_without_jumping_at_loop_end(self):
        w = self.w
        # Release so the 0.52 s mouse hold expires at the loop's far end.
        for _ in range(51):
            self.tick(mouse=True)
        for _ in range(31):
            self.tick()
        before = w._current_clip_and_index()[2]
        self.assertGreater(before, w.mouse_loop_start + 6)
        self.assertEqual(self.tick(), before - 1)
        for _ in range(31):
            self.tick()
        self.assertEqual(w._state, "idle")

    def test_sleep_drains_input_and_wakes_through_seated_pose(self):
        w = self.w
        self.tick(typing=True)
        self.assertTrue(w._bubbles)
        w._on_off_work_state_changed(True)
        for _ in range(330):
            self.tick(typing=True, mouse=True, enter=True)
        self.assertEqual(w._state, "offwork_sleep")
        self.assertFalse(w._bubbles)
        self.assertFalse(w._shake_timer)
        w._on_off_work_state_changed(False)
        indices = []
        for _ in range(100):
            if w._state == "offwork":
                indices.append(w._current_clip_and_index()[2])
            self.tick()
        # The seated frame is identical to idle frame zero and may be rendered
        # as either clip at the boundary due to floating-point tick rounding.
        self.assertEqual(indices[:69], list(range(151, 82, -1)))
        self.assertIn(indices[69:], ([], [82]))
        self.assertEqual(w._state, "idle")

    def test_cancel_celebration_returns_to_nearest_seated_pose(self):
        w = self.w
        for frame, direction in ((20, -1), (55, 1)):
            w._on_off_work_state_changed(True)
            w._offwork_idx = frame
            w._on_off_work_state_changed(False)
            self.assertEqual(self.tick(), frame + direction)
            for _ in range(35):
                self.tick()
            self.assertEqual(w._state, "idle")
