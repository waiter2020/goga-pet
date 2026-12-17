"""Read-only macOS input state for animations. No text input or event hooks."""
from __future__ import annotations

import ctypes
import logging
import os
import sys
import time

from PyQt6.QtGui import QCursor, QGuiApplication


# Physical macOS key positions (Carbon Events.h) to the pet's shared keycaps.
# The labels describe the illustration's US key layout, independent of IME.
_KEYS = {
    **dict(zip((0, 11, 8, 2, 14, 3, 5, 4, 34, 38, 40, 37, 46,
                45, 31, 35, 12, 15, 1, 17, 32, 9, 13, 7, 16, 6), range(0x41, 0x5B))),
    **dict(zip((29, 18, 19, 20, 21, 23, 22, 26, 28, 25), range(0x30, 0x3A))),
    **dict(zip((82, 83, 84, 85, 86, 87, 88, 89, 91, 92), range(0x60, 0x6A))),
    **dict(zip((122, 120, 99, 118, 96, 97, 98, 100, 101, 109, 103, 111), range(0x70, 0x7C))),
    53: 0x1B, 50: 0xC0, 27: 0xBD, 24: 0xBB, 51: 0x08, 48: 0x09,
    33: 0xDB, 30: 0xDD, 42: 0xDC, 41: 0xBA, 39: 0xDE, 36: 0x0D, 76: 0x0D,
    43: 0xBC, 47: 0xBE, 44: 0xBF, 49: 0x20, 117: 0x2E,
    123: 0x25, 126: 0x26, 124: 0x27, 125: 0x28,
}
_RETURN = 0x0D
_SESSION = 0  # kCGEventSourceStateCombinedSessionState
_KEY_DOWN = 10  # kCGEventKeyDown
_MODIFIERS = ((1 << 18, "⌃"), (1 << 19, "⌥"), (1 << 17, "⇧"), (1 << 20, "⌘"))


def _core_graphics():
    cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    for name, args, result in (
        ("CGPreflightListenEventAccess", [], ctypes.c_bool),
        ("CGRequestListenEventAccess", [], ctypes.c_bool),
        ("CGEventSourceCounterForEventType", [ctypes.c_int32, ctypes.c_uint32], ctypes.c_uint32),
        ("CGEventSourceKeyState", [ctypes.c_int32, ctypes.c_uint16], ctypes.c_bool),
        ("CGEventSourceFlagsState", [ctypes.c_int32], ctypes.c_uint64),
        ("CGEventSourceButtonState", [ctypes.c_int32, ctypes.c_uint32], ctypes.c_bool),
    ):
        fn = getattr(cg, name)
        fn.argtypes, fn.restype = args, result
    return cg


class MacInputDetector:
    """Use Qt logical coordinates for both cursor movement and portrait gaze."""

    def __init__(self, key_specs: dict[int, tuple[str, float]]) -> None:
        self._specs = key_specs
        self._cursor = QCursor.pos()
        self._down: set[int] = set()
        self._counter = 0
        self._cg = None
        self.keyboard_enabled = False
        if (os.environ.get("AYUAN_SELFTEST") == "1" or "--selftest" in sys.argv
                or QGuiApplication.platformName() != "cocoa"):
            return
        try:
            self._cg = _core_graphics()
        except (AttributeError, OSError):
            logging.warning("CoreGraphics input unavailable, using cursor movement only.")
            return
        self._check_access()

    def _check_access(self) -> None:
        self._recheck = time.monotonic() + 3
        allowed = self._cg.CGPreflightListenEventAccess()
        if allowed != self.keyboard_enabled:
            self.keyboard_enabled = allowed
            self._down.clear()
            if allowed:
                # Start at the current count, ignoring all pre-authorization activity.
                self._counter = self._cg.CGEventSourceCounterForEventType(_SESSION, _KEY_DOWN)

    def request_access(self) -> bool:
        """Called only when the user explicitly chooses to enable typing."""
        if self._cg is None:
            return False
        if not self._cg.CGPreflightListenEventAccess():
            self._cg.CGRequestListenEventAccess()
        self._check_access()
        return self.keyboard_enabled

    def stop(self) -> None:
        self._down.clear()
        self._cg = None
        self.keyboard_enabled = False

    def poll(self) -> tuple[list[tuple[str, float]], bool, bool, bool, bool]:
        pos = QCursor.pos()
        delta = pos - self._cursor
        moved = delta.x() ** 2 + delta.y() ** 2 >= 4
        if moved:
            self._cursor = pos

        if self._cg is not None and time.monotonic() >= self._recheck:
            self._check_access()
        if not self.keyboard_enabled:
            return [], False, False, moved, True

        cg = self._cg
        mouse = moved or any(cg.CGEventSourceButtonState(_SESSION, i) for i in range(3))
        # Query the key layout only after the session's key-down count changes.
        # Idle frames only need the counter and any previously held keys.
        count = cg.CGEventSourceCounterForEventType(_SESSION, _KEY_DOWN)
        tapped = count != self._counter
        self._counter = count
        candidates = _KEYS if tapped else self._down
        now = {k for k in candidates if cg.CGEventSourceKeyState(_SESSION, k)}
        fresh = now - self._down
        self._down = now
        enter = any(_KEYS[k] == _RETURN for k in fresh)
        # A tap entirely between paints has no keycap but still moves the hands.
        typing = (tapped and not now) or any(_KEYS[k] != _RETURN for k in now)
        events = []
        if fresh:
            flags = cg.CGEventSourceFlagsState(_SESSION)
            prefix = "".join(label for mask, label in _MODIFIERS if flags & mask)
            for k in sorted(fresh):
                label, x = self._specs[_KEYS[k]]
                events.append((prefix + label, x))
        return events, typing, enter, mouse, True
