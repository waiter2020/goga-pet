"""The pointer and the monitor rectangle must use the same Qt coordinates."""

import sys
import unittest
from unittest.mock import Mock, patch

from PyQt6.QtCore import QPoint, QRect

from src.surface import screen_target
from src import video_pet as pet


class ScreenTargetTests(unittest.TestCase):
    def test_center_edges_and_corners_on_offset_displays(self):
        for display in (QRect(0, 0, 1920, 1080), QRect(-1536, -140, 1536, 864),
                        QRect(0, 1080, 1081, 1921)):
            for x in (-1, 0, 1):
                for y in (-1, 0, 1):
                    pos = QPoint([display.left(), display.center().x(), display.right()][x + 1],
                                 [display.top(), display.center().y(), display.bottom()][y + 1])
                    tx, ty = screen_target(pos, display)
                    self.assertAlmostEqual(tx, x, delta=.002)
                    self.assertAlmostEqual(ty, y, delta=.002)

    def test_outside_and_degenerate_geometry(self):
        self.assertEqual(screen_target(QPoint(-50, 900), QRect(0, 0, 800, 600)), (-1, 1))
        self.assertEqual(screen_target(QPoint(), QRect()), (0, 0))

    @unittest.skipUnless(sys.platform == "win32", "GetAsyncKeyState is Windows-only")
    def test_slow_mouse_motion_accumulates_across_unchanged_polls(self):
        api = Mock()
        api.GetAsyncKeyState.return_value = 0
        positions = iter([0,1,1,1,2,2,2,3,3,3,4])
        def cursor(ptr):
            ptr._obj.x = next(positions)
            return 1
        api.GetCursorPos.side_effect = cursor
        with patch.object(pet.ctypes.windll, "user32", api):
            detector = pet.GlobalInputDetector()
            self.assertEqual([i for i in range(10) if detector.poll()[3]], [3,9])
