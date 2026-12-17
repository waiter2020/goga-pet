"""Exercise Quartz state handling on any host without touching real input."""
from __future__ import annotations

import os
import unittest
from unittest.mock import Mock, patch

from PyQt6.QtCore import QPoint

from src import mac_input
from src.video_pet import KEY_SPECS


class MacInputTests(unittest.TestCase):
    def setUp(self):
        self.cg = Mock()
        self.cg.CGPreflightListenEventAccess.return_value = False
        self.cg.CGEventSourceCounterForEventType.return_value = 19
        self.cg.CGEventSourceFlagsState.return_value = 0
        self.cg.CGEventSourceButtonState.return_value = False
        self.down: set[int] = set()
        self.cg.CGEventSourceKeyState.side_effect = lambda _state, key: key in self.down
        self.cursor = Mock()
        self.cursor.pos.return_value = QPoint()
        self.gui = Mock()
        self.gui.platformName.return_value = "cocoa"
        self.load = Mock(return_value=self.cg)
        for guard in (
            patch.dict(os.environ, AYUAN_SELFTEST="0"),
            patch.multiple(mac_input, QCursor=self.cursor, QGuiApplication=self.gui,
                           _core_graphics=self.load),
        ):
            guard.start()
            self.addCleanup(guard.stop)

    def test_no_keyboard_queries_on_denial_or_during_selftest(self):
        with patch.dict(os.environ, AYUAN_SELFTEST="1"):
            self.assertFalse(mac_input.MacInputDetector(KEY_SPECS).request_access())
        self.gui.platformName.return_value = "offscreen"
        self.assertFalse(mac_input.MacInputDetector(KEY_SPECS).request_access())
        self.load.assert_not_called()
        self.gui.platformName.return_value = "cocoa"
        detector = mac_input.MacInputDetector(KEY_SPECS)
        self.cursor.pos.side_effect = [QPoint(i, 0) for i in (0, 1, 1, 1, 2, 2, 2, 3, 3, 3, 4)]
        self.assertEqual([i for i in range(11) if detector.poll()[3]], [4, 10])
        self.cg.CGEventSourceCounterForEventType.assert_not_called()
        self.cg.CGEventSourceKeyState.assert_not_called()
        self.cg.CGRequestListenEventAccess.assert_not_called()
        self.assertFalse(detector.request_access())
        self.cg.CGRequestListenEventAccess.assert_called_once()

    def test_grant_and_revoke_do_not_replay_input(self):
        detector = mac_input.MacInputDetector(KEY_SPECS)
        self.cg.CGPreflightListenEventAccess.return_value = True
        detector._recheck = 0
        self.assertEqual(detector.poll(), ([], False, False, False, True))
        self.cg.CGRequestListenEventAccess.assert_not_called()
        self.cg.CGEventSourceKeyState.assert_not_called()
        self.cg.CGEventSourceCounterForEventType.return_value += 1
        self.down.add(0)
        self.cg.CGEventSourceFlagsState.return_value = 1 << 20
        self.assertEqual(detector.poll(), ([("⌘A", .24)], True, False, False, True))
        self.assertEqual(detector.poll(), ([], True, False, False, True))
        self.cg.CGPreflightListenEventAccess.return_value = False
        detector._recheck = 0
        self.assertEqual(detector.poll(), ([], False, False, False, True))
        self.assertFalse(detector.keyboard_enabled)

    def test_enter_edges_quick_tap_and_mouse_button(self):
        self.cg.CGPreflightListenEventAccess.return_value = True
        detector = mac_input.MacInputDetector(KEY_SPECS)
        for key in (36, 76):
            self.cg.CGEventSourceCounterForEventType.return_value += 1
            self.down.add(key)
            self.assertEqual(detector.poll(), ([KEY_SPECS[0x0D]], False, True, False, True))
            self.assertEqual(detector.poll(), ([], False, False, False, True))
            self.down.clear()
            self.assertEqual(detector.poll(), ([], False, False, False, True))
        self.cg.CGEventSourceCounterForEventType.return_value += 1
        self.assertEqual(detector.poll(), ([], True, False, False, True))
        self.cg.CGEventSourceButtonState.return_value = True
        self.assertEqual(detector.poll(), ([], False, False, True, True))
        detector.stop()
        self.assertEqual(detector.poll(), ([], False, False, False, True))

    def test_physical_key_mapping(self):
        self.assertEqual(set(mac_input._KEYS.values()), set(KEY_SPECS) - {0x14})
        self.assertEqual(len(mac_input._KEYS), len(KEY_SPECS))
