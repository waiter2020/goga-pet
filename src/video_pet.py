"""
VideoPet: Silky-smooth frameless transparent multi-state video desktop pet.
Priority hierarchy (strict):
  1. Enter desk-slam (one-shot, highest priority)
  2. Keyboard typing (strictly higher priority than mouse movement!)
  3. Mouse movement (reach for the mouse, then track the pointer)
  4. Idle (resting loop)

The opening frames of each typing clip move the hands onto the keyboard.
Skin metadata sets the first looping frame and the pose after the desk slam.
"""

from __future__ import annotations

import ctypes
import json
import logging
import math
import os
import random
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Any

import numpy as np
from PIL import Image
from PyQt6.QtCore import QPoint, QRectF, Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import (
    QAction,
    QActionGroup,
    QBrush,
    QColor,
    QCursor,
    QFont,
    QFontMetricsF,
    QIcon,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PyQt6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMenu,
    QSlider,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)

from . import APP_NAME
from .env_check import (
    DAY_CLIPS, NIGHT_CLIPS, PERSONAL_SKIN, PORTRAIT_FILES, SKIN_IDS,
    data_dir as _env_data_dir, has_wardrobe, mac_wardrobe_dir, resource_dir as _env_resource_dir,
)
from .surface import PortraitSurface, screen_target
from .todo_dialog import TodoWindow
from .work_timer import WorkTimerCard

RESOURCE_DIR = _env_resource_dir()
DATA_DIR = _env_data_dir()

BASE_DIR = RESOURCE_DIR
SKINS_DIR = os.path.join(RESOURCE_DIR, "assets", "skins")
OFFWORK_PATH = os.path.join(RESOURCE_DIR, "assets", "offwork.webp")
OFFWORK_SLEEP_PATH = os.path.join(RESOURCE_DIR, "assets", "offwork_sleep.webp")
ICON_PATH = os.path.join(RESOURCE_DIR, "assets", "app_icon.ico")
CONFIG_DIR = os.path.join(DATA_DIR, "config")
SETTINGS_PATH = os.path.join(CONFIG_DIR, "settings.json")
TODOS_PATH = os.path.join(CONFIG_DIR, "todos.json")

PORTRAIT_RIG = "blossom-v6"


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


_HWND_TOPMOST = ctypes.c_void_p(-1)
_SWP_NOSIZE = 0x0001
_SWP_NOMOVE = 0x0002
_SWP_NOACTIVATE = 0x0010


_USER32 = ctypes.windll.user32 if sys.platform == "win32" else None
if _USER32 is not None:
    _USER32.SetWindowPos.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_uint,
    ]
    _USER32.SetWindowPos.restype = ctypes.c_bool


def _enforce_win32_topmost(widget: QWidget) -> None:
    """Force Windows Z-order to HWND_TOPMOST without stealing focus or flickering."""
    if _USER32 is None or not widget.isVisible():
        return
    try:
        hwnd = int(widget.winId())
        _USER32.SetWindowPos(
            ctypes.c_void_p(hwnd),
            _HWND_TOPMOST,
            0,
            0,
            0,
            0,
            _SWP_NOMOVE | _SWP_NOSIZE | _SWP_NOACTIVATE,
        )
    except Exception:
        pass


KEY_SPECS: dict[int, tuple[str, float]] = {
    0x1B: ("Esc", 0.17),
    0x70: ("F1", 0.22), 0x71: ("F2", 0.27), 0x72: ("F3", 0.32), 0x73: ("F4", 0.37),
    0x74: ("F5", 0.43), 0x75: ("F6", 0.48), 0x76: ("F7", 0.53), 0x77: ("F8", 0.58),
    0x78: ("F9", 0.64), 0x79: ("F10", 0.69), 0x7A: ("F11", 0.74), 0x7B: ("F12", 0.78),
    0xC0: ("`", 0.17),
    0x31: ("1", 0.21), 0x32: ("2", 0.26), 0x33: ("3", 0.31), 0x34: ("4", 0.36), 0x35: ("5", 0.41),
    0x36: ("6", 0.46), 0x37: ("7", 0.51), 0x38: ("8", 0.56), 0x39: ("9", 0.61), 0x30: ("0", 0.66),
    0xBD: ("-", 0.70), 0xBB: ("=", 0.74), 0x08: ("⌫", 0.78),
    0x09: ("Tab", 0.18),
    0x51: ("Q", 0.23), 0x57: ("W", 0.28), 0x45: ("E", 0.33), 0x52: ("R", 0.38), 0x54: ("T", 0.43),
    0x59: ("Y", 0.48), 0x55: ("U", 0.53), 0x49: ("I", 0.58), 0x4F: ("O", 0.63), 0x50: ("P", 0.68),
    0xDB: ("[", 0.72), 0xDD: ("]", 0.76), 0xDC: ("\\", 0.79),
    0x14: ("Caps", 0.18),
    0x41: ("A", 0.24), 0x53: ("S", 0.29), 0x44: ("D", 0.34), 0x46: ("F", 0.39), 0x47: ("G", 0.44),
    0x48: ("H", 0.50), 0x4A: ("J", 0.55), 0x4B: ("K", 0.60), 0x4C: ("L", 0.65),
    0xBA: (";", 0.70), 0xDE: ("'", 0.74), 0x0D: ("↵", 0.78),
    0x5A: ("Z", 0.26), 0x58: ("X", 0.31), 0x43: ("C", 0.36), 0x56: ("V", 0.41), 0x42: ("B", 0.46),
    0x4E: ("N", 0.52), 0x4D: ("M", 0.57), 0xBC: (",", 0.62), 0xBE: (".", 0.67), 0xBF: ("/", 0.72),
    0x20: ("Space", 0.47),
    0x25: ("←", 0.71), 0x26: ("↑", 0.75), 0x28: ("↓", 0.75), 0x27: ("→", 0.79),
    0x2E: ("Del", 0.79),
    0x60: ("0", 0.74), 0x61: ("1", 0.72), 0x62: ("2", 0.75), 0x63: ("3", 0.78),
    0x64: ("4", 0.72), 0x65: ("5", 0.75), 0x66: ("6", 0.78),
    0x67: ("7", 0.72), 0x68: ("8", 0.75), 0x69: ("9", 0.78),
}

VK_LBUTTON = 0x01
VK_RBUTTON = 0x02
VK_MBUTTON = 0x04
VK_RETURN = 0x0D
VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12

KEYCAP_THEMES: list[tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]] = [
    ((255, 245, 248), (242, 186, 206), (236, 152, 184), (168, 48, 96)),
    ((240, 248, 255), (176, 212, 246), (138, 190, 240), (36, 98, 168)),
    ((255, 252, 242), (240, 216, 168), (228, 192, 128), (138, 92, 32)),
]


@dataclass
class KeyBubble:
    label: str
    x: float
    y: float
    vx: float
    vy: float
    rot: float
    life: float
    max_life: float
    theme_idx: int


class WindowsInputDetector:
    """
    Rock-solid Windows global keyboard & mouse detector.
    Uses GetAsyncKeyState with proper c_short return type, checking BOTH:
      - 0x8000 (key currently held down)
      - 0x0001 (key was pressed at least once since previous poll — never misses fast taps!)
    Immune to Windows LowLevelHooksTimeout silent unhooking during heavy CPU/GIL work.
    """

    def __init__(self) -> None:
        self._user32 = ctypes.windll.user32
        self._user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
        self._user32.GetAsyncKeyState.restype = ctypes.c_short

        self._watched_vks = list(KEY_SPECS.keys())
        self._prev_down: set[int] = set()
        # Drain initial 0x0001 latch bits so keys pressed before launch don't fire on frame 1
        for vk in self._watched_vks:
            self._user32.GetAsyncKeyState(vk)

        pt = POINT()
        self._user32.GetCursorPos(ctypes.byref(pt))
        self._prev_cursor = (pt.x, pt.y)
        # Drain initial mouse button latch bits
        for mvk in (VK_LBUTTON, VK_RBUTTON, VK_MBUTTON):
            self._user32.GetAsyncKeyState(mvk)

    def stop(self) -> None:
        pass

    def _is_down(self, vk: int) -> bool:
        return bool(self._user32.GetAsyncKeyState(vk) & 0x8000)

    def poll(self) -> tuple[list[tuple[str, float]], bool, bool, bool, bool]:
        """Returns (keycap_events, any_non_enter_typing, enter_pressed, mouse_active, ok)."""
        now_down: set[int] = set()
        fresh_vks: list[int] = []

        for vk in self._watched_vks:
            state = int(self._user32.GetAsyncKeyState(vk))
            is_down = bool(state & 0x8000)
            was_tapped = bool(state & 0x0001)
            if is_down:
                now_down.add(vk)
            # Trigger fresh press if newly transitioned down OR latched tap since last poll
            if (is_down and vk not in self._prev_down) or (was_tapped and vk not in self._prev_down):
                fresh_vks.append(vk)

        self._prev_down = now_down

        ctrl = self._is_down(VK_CONTROL)
        alt = self._is_down(VK_MENU)
        shift = self._is_down(VK_SHIFT)

        enter_pressed = VK_RETURN in fresh_vks
        non_enter_pressed = any(vk != VK_RETURN for vk in fresh_vks)
        non_enter_held = any(vk != VK_RETURN for vk in now_down)
        any_non_enter_typing = non_enter_pressed or non_enter_held

        pressed_events: list[tuple[str, float]] = []
        for vk in fresh_vks:
            base_label, norm_x = KEY_SPECS[vk]
            prefix = ""
            if ctrl and alt:
                prefix = "Ctrl+Alt+"
            elif ctrl:
                prefix = "Ctrl+"
            elif alt:
                prefix = "Alt+"
            elif shift and len(base_label) == 1 and base_label.isalpha():
                prefix = "⇧"
            pressed_events.append((f"{prefix}{base_label}", norm_x))

        # Measure from the last accepted position. Slow trackpad moves often
        # have several unchanged polls between one-pixel steps.
        pt = POINT()
        self._user32.GetCursorPos(ctypes.byref(pt))
        dx = pt.x - self._prev_cursor[0]
        dy = pt.y - self._prev_cursor[1]
        mouse_moved = dx*dx + dy*dy >= 4
        if mouse_moved:
            self._prev_cursor = (pt.x, pt.y)

        mouse_clicked = any(
            bool(int(self._user32.GetAsyncKeyState(mvk)) & 0x8001)
            for mvk in (VK_LBUTTON, VK_RBUTTON, VK_MBUTTON)
        )
        mouse_active = mouse_moved or mouse_clicked

        return pressed_events, any_non_enter_typing, enter_pressed, mouse_active, True


if sys.platform == "darwin":
    from .mac_input import MacInputDetector

    GlobalInputDetector = partial(MacInputDetector, KEY_SPECS)
else:
    GlobalInputDetector = WindowsInputDetector


def load_settings() -> dict[str, Any]:
    data: dict[str, Any] = {
        "skin": "piggy",
        "size": 300,
        "always_on_top": True,
        "show_key_popups": True,
        "pos": None,
    }
    if os.path.exists(SETTINGS_PATH):
        try:
            with open(SETTINGS_PATH, "r", encoding="utf-8-sig") as f:
                saved = json.load(f)
            if isinstance(saved, dict):
                data.update(saved)
        except Exception:
            pass
    return data


def save_settings(settings: dict[str, Any]) -> None:
    # A failed write during the first-launch skin migration must not truncate
    # the previous installation's settings.
    tmp_path = None
    try:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=CONFIG_DIR, delete=False) as f:
            tmp_path = f.name
            json.dump(settings, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, SETTINGS_PATH)
    except (OSError, TypeError, ValueError):
        logging.exception("Could not save settings")
        if tmp_path:
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def _premultiplied_frame(frame: Image.Image) -> np.ndarray:
    """Use Qt's native premultiplication in the loader, never QPixmap off the UI thread."""
    w, h = frame.size
    pixels = (frame if frame.mode == "RGBA" else frame.convert("RGBA")).tobytes()
    image = QImage(pixels, w, h, w * 4, QImage.Format.Format_RGBA8888)
    premult = image.convertToFormat(QImage.Format.Format_RGBA8888_Premultiplied)
    # Own the pixels past the lifetime of the temporary QImage.
    data = premult.constBits().asstring(premult.sizeInBytes())
    return np.frombuffer(data, dtype=np.uint8).reshape(h, w, 4)


_FADE_SCALE = 256  # weights sum to 256, so uint16 math peaks at 255*256 = 65280 (no overflow)


def blend_rgba(prev: np.ndarray, cur: np.ndarray, t: float) -> np.ndarray:
    """Linear cross-fade between two premultiplied RGBA frames.

    Pure NumPy integer math equivalent to ``cv2.addWeighted(prev, 1-t, cur, t, 0)``
    with half-up rounding. Kept dependency-free so OpenCV is not needed at runtime
    (OpenCV alone is ~110 MB and by far the most fragile wheel to install).
    """
    w_cur = int(round(max(0.0, min(1.0, t)) * _FADE_SCALE))
    w_prev = _FADE_SCALE - w_cur
    if w_prev == _FADE_SCALE:
        return prev
    if w_cur == _FADE_SCALE:
        return cur
    blended = prev.astype(np.uint16) * w_prev + cur.astype(np.uint16) * w_cur
    blended += _FADE_SCALE // 2
    blended >>= 8
    return blended.astype(np.uint8)


def _as_pixmap(arr: np.ndarray) -> QPixmap:
    h, w = arr.shape[:2]
    qimg = QImage(arr.data, w, h, w * 4, QImage.Format.Format_RGBA8888_Premultiplied)
    return QPixmap.fromImage(qimg)


class _SurfacePixmaps:
    """Mesh rendering only needs RGBA. Materialize a pixmap on request for previews."""

    def __init__(self, arrays: list[np.ndarray]):
        self._arrays = arrays

    def __len__(self) -> int:
        return len(self._arrays)

    def __getitem__(self, index: int) -> QPixmap:
        return _as_pixmap(self._arrays[index])


_Frames = list[QPixmap] | _SurfacePixmaps


def load_single_poster(path: str) -> tuple[list[QPixmap], list[np.ndarray]]:
    with Image.open(path) as im:
        arr = _premultiplied_frame(im)
    return [_as_pixmap(arr)], [arr]


def decode_webp_clip(path: str, *, interrupted: Callable[[], bool] | None = None) -> list[np.ndarray]:
    arrays: list[np.ndarray] = []
    with Image.open(path) as im:
        n = getattr(im, "n_frames", 1)
        for i in range(n):
            if interrupted and interrupted():
                return []
            im.seek(i)
            arrays.append(_premultiplied_frame(im))
    return arrays


def discover_skins() -> list[dict[str, Any]]:
    skins: list[dict[str, Any]] = []
    blossom = os.path.join(SKINS_DIR, PERSONAL_SKIN)
    wardrobe = SKINS_DIR if has_wardrobe(SKINS_DIR) else ""
    # Imported data lives outside the signed Mac app. Preview overrides
    # are only for source builds, never for a packaged executable.
    imported = mac_wardrobe_dir()
    if imported:
        wardrobe = imported
        blossom = os.path.join(imported, PERSONAL_SKIN)
    elif not getattr(sys, "frozen", False):
        local = os.getenv("LOCALAPPDATA")
        default = os.path.join(local, "GogaPet", "skins", PERSONAL_SKIN) if local else ""
        preview = os.getenv("GOGAPET_PRIVATE_SKIN", default)
        if preview and os.path.isdir(preview):
            blossom = preview
        default = os.path.join(local, "GogaPet", "wardrobe") if local else ""
        preview = os.getenv("GOGAPET_WARDROBE_DIR", default)
        if preview and any(os.path.isdir(os.path.join(preview, skin)) for skin in SKIN_IDS):
            wardrobe = preview
    if wardrobe:
        # A missing or damaged outfit must never expose the public character with
        # the same ID, including while the local collection is still being built.
        directories = {PERSONAL_SKIN: blossom}
        directories.update({skin: os.path.join(wardrobe, skin) for skin in SKIN_IDS})
    else:
        folders = sorted(os.listdir(SKINS_DIR)) if os.path.isdir(SKINS_DIR) else []
        ordered = [f for f in SKIN_IDS if f in folders] + [f for f in folders if f not in SKIN_IDS]
        directories = {folder: os.path.join(SKINS_DIR, folder) for folder in ordered}
        if os.path.isdir(blossom):
            directories[PERSONAL_SKIN] = blossom
    for folder, sdir in directories.items():
        try:
            with open(os.path.join(sdir, "meta.json"), encoding="utf-8-sig") as f:
                meta = json.load(f)
            if not isinstance(meta, dict):
                continue
            skin_id = meta.get("id", folder)
            if not isinstance(skin_id, str) or not skin_id:
                continue
            portrait = skin_id == PERSONAL_SKIN or meta.get("portrait_rig") == PORTRAIT_RIG
            if wardrobe or folder == PERSONAL_SKIN or portrait:
                if not portrait or meta.get("id") != folder:
                    continue
                if not all(os.path.isfile(os.path.join(sdir, name)) for name in PORTRAIT_FILES):
                    continue
                if wardrobe and not os.path.isfile(os.path.join(sdir, "surface.bin")):
                    continue
            skins.append({"id": skin_id, "name": str(meta.get("name", folder)),
                          "dir": sdir, "meta": meta, "portrait": portrait})
        except (OSError, ValueError):
            continue
    return skins


class ClipLoaderThread(QThread):
    """Decodes animated RGBA WebP clips in the background so the pet window opens & switches skins instantaneously."""

    clip_ready = pyqtSignal(int, str, object)
    load_failed = pyqtSignal(int)
    loaded = pyqtSignal(int)

    def __init__(self, info: dict[str, Any], token: int, frame_shape: tuple[int, ...], parent: QWidget) -> None:
        super().__init__(parent)
        self._skin_dir = info["dir"]
        self._portrait = info["portrait"]
        self._frame_shape = frame_shape
        self._token = token

    def run(self) -> None:
        for tag in (*DAY_CLIPS, *NIGHT_CLIPS):
            if self.isInterruptionRequested():
                return
            p = os.path.join(self._skin_dir, f"{tag}.webp")
            if not self._portrait and not os.path.isfile(p):
                if tag not in NIGHT_CLIPS:
                    continue
                p = OFFWORK_PATH if tag == "offwork" else OFFWORK_SLEEP_PATH
            try:
                arrays = decode_webp_clip(p, interrupted=self.isInterruptionRequested)
                if self.isInterruptionRequested():
                    return
                if self._portrait and (not arrays or arrays[0].shape != self._frame_shape):
                    raise ValueError(f"Invalid {tag} clip dimensions")
                self.clip_ready.emit(self._token, tag, arrays)
            except Exception:
                # Qt cannot propagate an exception out of QThread.run().
                logging.exception("Cannot decode skin clip %s", p)
                if self._portrait:
                    self.load_failed.emit(self._token)
                    return
        self.loaded.emit(self._token)


def _pingpong(index: float, direction: float, step: float, start: float, end: float) -> tuple[float, float]:
    """Advance a loop without overshooting either key pose."""
    index += direction * step
    if index >= end:
        return end, -1.0
    if index <= start:
        return start, 1.0
    return index, direction


class VideoPetWidget(QWidget):
    # Work clips all meet at the same seated pose. Reach for the keyboard
    # or mouse once, loop while active, then retrace to the shared pose.

    def __init__(self) -> None:
        super().__init__()
        self.settings = load_settings()

        self.skins_info = discover_skins()
        if not self.skins_info:
            raise RuntimeError(f"No skins found in {SKINS_DIR}")

        cur_skin = str(self.settings.get("skin", "piggy"))
        available = {s["id"] for s in self.skins_info}
        if PERSONAL_SKIN in available and not self.settings.get("blossom_applied"):
            # Commit only once all clips decode. A broken bundle must not
            # replace a working skin preference or mark migration complete.
            cur_skin = PERSONAL_SKIN
        elif cur_skin not in available:
            cur_skin = self.skins_info[0]["id"]
            self.settings["skin"] = cur_skin

        self._skin_id = cur_skin
        self._skin_token = 0
        self._loader: ClipLoaderThread | None = None

        self.fps = 22.38
        self.idle_fps = 22.38
        self.slam_fps = 30.0
        self.mouse_fps = 22.38
        self.slam_start_idle = 2.0
        self.slam_start_retract = 14.0
        self.slam_impact_frame = 29.0
        self.slam_end_pose = "in"

        self.idle_frames: _Frames = []
        self.idle_arrs: list[np.ndarray] = []
        self.typing_frames: _Frames = []
        self.typing_arrs: list[np.ndarray] = []
        self.slam_frames: _Frames = []
        self.slam_arrs: list[np.ndarray] = []
        self.mouse_frames: _Frames = []
        self.mouse_arrs: list[np.ndarray] = []
        self.offwork_frames: _Frames = []
        self.offwork_arrs: list[np.ndarray] = []
        self.offwork_sleep_frames: _Frames = []
        self.offwork_sleep_arrs: list[np.ndarray] = []
        self.offwork_fps = 30.0
        self._offwork_idx = 0.0
        self._sleep_idx = 0.0
        self._offwork_mode = False

        self.input_detector = GlobalInputDetector()

        # Clean single-clip FSM state
        self._state = "idle"
        self._idle_idx = 0.0
        self._idle_dir = 1.0
        self._typing_idx = 0.0
        self._typing_dir = 1.0
        self._mouse_idx = 0.0
        self._mouse_dir = 1.0
        self._slam_idx = 0.0
        self._slam_pending = False

        self._last_key_time = -10.0
        self._last_mouse_time = -10.0
        self._typing_debounce_sec = 0.65
        self._mouse_debounce_sec = 0.52
        self.mouse_loop_start = 12.0
        self._slam_impact_fired = False
        self._shake_timer = 0.0

        # Short matched-silhouette seam blend (exact premultiplied RGBA, alpha=255)
        self._prev_arr: np.ndarray | None = None
        self._seam_t = 1.0
        self._seam_dur = 0.08

        self._bubbles: list[KeyBubble] = []
        self._theme_cycle = 0

        self._last_tick = time.perf_counter()
        self._drag_pos: QPoint | None = None
        self._press_pos: QPoint | None = None
        self._drag_moved = False
        self._dbl_clicked = False

        # Single-click vs Double-click disambiguation timer (230ms)
        self._click_timer = QTimer(self)
        self._click_timer.setSingleShot(True)
        self._click_timer.setInterval(230)
        self._click_timer.timeout.connect(self.toggle_work_timer)

        # Floating Work Timer card (single-click) & To-Do List window (double-click)
        self.timer_card = WorkTimerCard(self.settings)
        self.timer_card.settings_dirty.connect(lambda: save_settings(self.settings))
        self.timer_card.off_work_state_changed.connect(self._on_off_work_state_changed)
        self._offwork_mode = self.timer_card.is_off_work_active()
        self.todo_win = TodoWindow(TODOS_PATH)
        self.todo_win.todos_changed.connect(lambda _n: self.tray.setContextMenu(self._build_menu()) if hasattr(self, "tray") else None)

        if sys.platform == "darwin":
            # Cocoa hides Qt tool windows when a different app gets focus.
            for panel in (self, self.timer_card, self.todo_win):
                panel.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._apply_window_flags(initial=True)
        size = int(self.settings.get("size", 300))
        self.setFixedSize(size, size)
        self.setWindowTitle(APP_NAME)
        if os.path.exists(ICON_PATH):
            self.setWindowIcon(QIcon(ICON_PATH))

        self._restore_position()
        self._setup_tray()

        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

        # Keep pet & open companion cards firmly on the absolute topmost Z-order (never steals focus)
        self._menu_open = False
        self._topmost_timer = QTimer(self)
        self._topmost_timer.setInterval(800)
        self._topmost_timer.timeout.connect(self._keep_topmost)
        if _USER32 is not None:
            self._topmost_timer.start()

        self.set_skin(self._skin_id, save=False)

    def _keep_topmost(self) -> None:
        if self._menu_open or not self.settings.get("always_on_top", True):
            return
        _enforce_win32_topmost(self)
        if self.timer_card.isVisible():
            _enforce_win32_topmost(self.timer_card)
        if self.todo_win.isVisible():
            _enforce_win32_topmost(self.todo_win)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self.settings.get("always_on_top", True):
            _enforce_win32_topmost(self)

    def _configure_clips(self, meta: dict[str, Any]) -> None:
        def number(key: str, default: float) -> float:
            value = float(meta.get(key, default))
            if not math.isfinite(value) or value < 0 or (key.endswith("fps") and not value):
                raise ValueError(f"Invalid skin setting: {key}")
            return value

        self.fps = number("fps", 22.38)
        self.idle_fps = number("idle_fps", self.fps)
        self.typing_loop_start = number("typing_loop_start", 16.0)
        self.typing_cyclic = meta.get("typing_cyclic") is True
        self.classic_keys = meta.get("classic_keys") is True and not self.typing_cyclic
        self.mouse_fps = number("mouse_fps", 22.38)
        self.mouse_loop_start = number("mouse_loop_start", 12.0)
        self.mouse_tracking = meta.get("mouse_tracking") is True and self._surface is not None
        # A brief flick still needs enough time for the hand to reach the mouse.
        self._mouse_debounce_sec = .95 if self.mouse_tracking else .52
        self._grip = 0.0
        self.slam_fps = number("slam_fps", 30.0)
        self.slam_start_idle = number("slam_start_idle", 2.0)
        self.slam_start_retract = number("slam_start_retract", 14.0)
        self.slam_impact_frame = number("slam_impact_frame", 29.0)
        self.slam_end_pose = str(meta.get("slam_end_pose", "in"))
        self.offwork_fps = number("offwork_fps", 30.0)
        if self._surface is not None:
            self._surface.offwork_fps = self.offwork_fps
        self.wake_start = number("wake_start", 0.0) if "wake_start" in meta else None
        self.forward_wake = meta.get("forward_wake") is True
        self.shake_on_slam = meta.get("shake_on_slam") is not False
        self.wake_fps = number("wake_fps", min(60., 2 * self.offwork_fps))
        self.sleep_fps = number("sleep_fps", self.idle_fps)

    def set_skin(self, skin_id: str, save: bool = True) -> None:
        info = next((s for s in self.skins_info if s["id"] == skin_id), self.skins_info[0])
        if self._loader is not None:
            self._stop_loader()
            self._loader.deleteLater()
            self._loader = None
        self._skin_token += 1
        token = self._skin_token
        self._skin_id = info["id"]
        self._portrait = info["portrait"]
        self._save_skin = save or (self._skin_id == PERSONAL_SKIN and not self.settings.get("blossom_applied"))
        self._surface = (PortraitSurface.load(info["dir"], DAY_CLIPS + NIGHT_CLIPS,
                                              info["meta"].get("blink_start"))
                         if self._portrait else None)
        self._sequences = info["meta"].get("sequences", {}) if self._portrait else {}

        try:
            self._configure_clips(info["meta"])
            self.idle_frames, self.idle_arrs = load_single_poster(os.path.join(info["dir"], "poster.webp"))
        except (OSError, ValueError, TypeError, OverflowError, Image.DecompressionBombError):
            logging.exception("Cannot load skin %s", self._skin_id)
            self._on_skin_failed(token)
            return
        self.typing_frames, self.typing_arrs = [], []
        self.mouse_frames, self.mouse_arrs = [], []
        self.slam_frames, self.slam_arrs = [], []
        self.offwork_frames, self.offwork_arrs = [], []
        self.offwork_sleep_frames, self.offwork_sleep_arrs = [], []
        self._offwork_idx = self._sleep_idx = 0.0
        self._shake_timer = 0.0
        self._slam_pending = False
        self._bubbles.clear()
        self._state = "idle"
        self._idle_idx = 0.0
        self._idle_dir = 1.0
        self._typing_idx = 0.0
        self._mouse_idx = 0.0
        self._slam_idx = 0.0
        self._prev_arr = None
        self._seam_t = 1.0

        self._loader = ClipLoaderThread(info, token, self.idle_arrs[0].shape, self)
        self._loader.clip_ready.connect(self._on_clip_ready)
        self._loader.load_failed.connect(self._on_skin_failed)
        self._loader.loaded.connect(self._on_skin_loaded)
        self._loader.start()

        if save and not self._portrait:
            # Explicit selection wins even if the initial import is still loading.
            if any(s["id"] == PERSONAL_SKIN for s in self.skins_info):
                self.settings["blossom_applied"] = True
            self.settings["skin"] = self._skin_id
            save_settings(self.settings)
        if hasattr(self, "tray"):
            self.tray.setContextMenu(self._build_menu())
        self.update()

    def _on_skin_loaded(self, token: int) -> None:
        if token != self._skin_token or not self._portrait:
            return
        # Count held poses after sequence expansion, not the compressed WebP frames.
        if self._surface is not None:
            for tag in DAY_CLIPS + NIGHT_CLIPS:
                if len(self._surface.depths[tag]) != len(getattr(self, f"{tag}_frames")):
                    logging.error("Depth count mismatch for %s/%s", self._skin_id, tag)
                    self._on_skin_failed(token)
                    return
        if self._save_skin:
            self.settings.update(skin=self._skin_id, blossom_applied=True)
            save_settings(self.settings)

    def _on_skin_failed(self, token: int) -> None:
        if token != self._skin_token:
            return
        self.skins_info = [s for s in self.skins_info if s["id"] != self._skin_id]
        if not self.skins_info:
            raise RuntimeError("No usable skin available")
        fallback = self.settings.get("skin")
        if not any(s["id"] == fallback for s in self.skins_info):
            fallback = self.skins_info[0]["id"]
            self.settings["skin"] = fallback
        self.set_skin(fallback, save=False)

    def _on_clip_ready(self, token: int, tag: str, arrays: list[np.ndarray]) -> None:
        if token != self._skin_token:
            return
        # A held pose reuses the decoded frame, so a long pause before a blink
        # costs only a list of references. WebP encoders coalesce identical frames.
        sequence = self._sequences.get(tag) if isinstance(self._sequences, dict) else None
        if sequence is not None:
            if (not isinstance(sequence, list) or not 1 <= len(sequence) <= 1024
                    or not all(type(i) is int and 0 <= i < len(arrays) for i in sequence)):
                self._on_skin_failed(token)
                return
            arrays = [arrays[i] for i in sequence]
        if tag == "idle" and self._surface is not None:
            # Precompose before capturing any seams. The entire head and the
            # eyebrows must stay registered even when a blink is interrupted.
            self._surface.prepare_blinks(arrays)
        pms = _SurfacePixmaps(arrays) if self._surface is not None else [_as_pixmap(a) for a in arrays]
        if tag == "idle":
            self.idle_frames, self.idle_arrs = pms, arrays
        elif tag == "typing":
            self.typing_frames, self.typing_arrs = pms, arrays
            self.typing_loop_start = min(self.typing_loop_start, float(max(0, len(pms) - 2)))
        elif tag == "mouse":
            self.mouse_frames, self.mouse_arrs = pms, arrays
            self.mouse_loop_start = min(self.mouse_loop_start, float(max(0, len(pms) - 2)))
        elif tag == "slam":
            self.slam_frames, self.slam_arrs = pms, arrays
            self.slam_impact_frame = min(self.slam_impact_frame, float(len(pms) - 1))
            self.slam_start_idle = min(self.slam_start_idle, self.slam_impact_frame)
            self.slam_start_retract = min(self.slam_start_retract, self.slam_impact_frame)
        elif tag == "offwork":
            self.offwork_frames, self.offwork_arrs = pms, arrays
            if self.forward_wake:
                if not self.wake_start or not self.wake_start.is_integer() or self.wake_start >= len(arrays) - 1:
                    self._on_skin_failed(token)
                    return
            elif self.wake_start is not None and self.wake_start >= len(arrays):
                self.wake_start = None
            if self._offwork_mode and self._state == "idle":
                self._enter_offwork_state()
        elif tag == "offwork_sleep":
            self.offwork_sleep_frames, self.offwork_sleep_arrs = pms, arrays

    def _enter_offwork_state(self) -> None:
        if self.offwork_frames or self.offwork_sleep_frames:
            self._snapshot_seam(0.08)
            self._state = "offwork" if self.offwork_frames else "offwork_sleep"
            self._offwork_idx = self._sleep_idx = 0.0

    def _on_off_work_state_changed(self, active: bool) -> None:
        self._offwork_mode = active
        self._last_key_time = self._last_mouse_time = -10.0
        self._slam_pending = False
        self._shake_timer = 0.0
        self._bubbles.clear()
        if active and self._state == "idle":
            self._enter_offwork_state()
        elif not active and self._state in NIGHT_CLIPS:
            if self.wake_start is None or not self.offwork_frames:
                self._start_action("idle")
            elif self._state == "offwork_sleep":
                start = int(self.wake_start) if self.forward_wake else len(self.offwork_frames) - 1
                if not np.array_equal(self.offwork_sleep_arrs[int(self._sleep_idx)], self.offwork_arrs[start]):
                    self._snapshot_seam(0.08)
                self._offwork_idx = float(start)
                self._state = "offwork"
        if hasattr(self, "tray"):
            self.tray.setContextMenu(self._build_menu())

    def _advance_offwork(self, dt: float) -> None:
        if not self._offwork_mode:
            # New clips include a separate take of waking up. Their first and
            # last frames are seated, with sleep in the middle. Older clips
            # put sleep at the end and reverse to an earlier seated frame.
            split = self.wake_start or 0.0
            if self.forward_wake:
                target = 0.0 if self._offwork_idx < split / 2 else len(self.offwork_frames) - 1
            else:
                target = 0.0 if self._offwork_idx < split / 2 else split
            step = self.wake_fps * dt
            if abs(self._offwork_idx - target) <= step:
                self._offwork_idx = target
                self._start_action("idle")
            else:
                self._offwork_idx += math.copysign(step, target - self._offwork_idx)
        elif self._state == "offwork_sleep":
            self._sleep_idx = (self._sleep_idx + self.sleep_fps * dt) % len(self.offwork_sleep_frames)
        else:
            last = int(self.wake_start) if self.forward_wake else len(self.offwork_frames) - 1
            step = self.offwork_fps * dt
            if self._offwork_idx > last:  # Reactivated while waking up.
                self._offwork_idx = max(last, self._offwork_idx - step)
            else:
                self._offwork_idx = min(last, self._offwork_idx + step)
            if self._offwork_idx == last and self.offwork_sleep_frames:
                if not np.array_equal(self.offwork_arrs[last], self.offwork_sleep_arrs[0]):
                    self._snapshot_seam(0.12)
                self._sleep_idx = 0.0
                self._state = "offwork_sleep"

    def _current_clip_and_index(self) -> tuple[_Frames, list[np.ndarray], int]:
        if self._state == "offwork_sleep" and self.offwork_sleep_frames:
            return self.offwork_sleep_frames, self.offwork_sleep_arrs, int(self._sleep_idx)
        if self._state == "offwork" and self.offwork_frames:
            idx = max(0, min(len(self.offwork_frames) - 1, int(round(self._offwork_idx))))
            return self.offwork_frames, self.offwork_arrs, idx
        if self._state == "idle":
            idx = max(0, min(len(self.idle_frames) - 1, int(round(self._idle_idx))))
            return self.idle_frames, self.idle_arrs, idx
        if self._state == "mouse" and self.mouse_frames:
            idx = max(0, min(len(self.mouse_frames) - 1, int(round(self._mouse_idx))))
            return self.mouse_frames, self.mouse_arrs, idx
        if self._state == "slam" and self.slam_frames:
            idx = max(0, min(len(self.slam_frames) - 1, int(round(self._slam_idx))))
            return self.slam_frames, self.slam_arrs, idx
        idx = round(self._typing_idx)
        if self.typing_cyclic and idx == len(self.typing_frames):
            idx = int(self.typing_loop_start)
        idx = max(0, min(len(self.typing_frames) - 1, idx))
        return self.typing_frames, self.typing_arrs, idx

    def _snapshot_seam(self, duration: float = 0.08) -> None:
        _, arrs, idx = self._current_clip_and_index()
        self._prev_arr = arrs[idx]
        self._seam_t = 0.0
        self._seam_dur = max(0.03, duration)

    def _apply_window_flags(self, initial: bool = False) -> None:
        was_visible = self.isVisible()
        top = self.settings.get("always_on_top", True)
        # An NSPanel stays above ordinary windows even without the topmost hint.
        kind = Qt.WindowType.Window if sys.platform == "darwin" and not top else Qt.WindowType.Tool
        flags = Qt.WindowType.FramelessWindowHint | kind
        if top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        if not initial and was_visible:
            self.show()

    def _restore_position(self) -> None:
        pos = self.settings.get("pos")
        screen = QApplication.primaryScreen()
        geo = screen.availableGeometry() if screen else None
        if isinstance(pos, list) and len(pos) == 2 and geo is not None:
            x = max(geo.left() - self.width() // 2, min(int(pos[0]), geo.right() - self.width() // 2))
            y = max(geo.top(), min(int(pos[1]), geo.bottom() - self.height() // 2))
            self.move(x, y)
        elif geo is not None:
            self.move(geo.right() - self.width() - 24, geo.bottom() - self.height() - 6)

    def _reset_position(self) -> None:
        screen = QApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            self.move(geo.right() - self.width() - 24, geo.bottom() - self.height() - 6)
            self.settings["pos"] = [self.x(), self.y()]
            save_settings(self.settings)

    def _setup_tray(self) -> None:
        self.tray = QSystemTrayIcon(self)
        if os.path.exists(ICON_PATH):
            self.tray.setIcon(QIcon(ICON_PATH))
        self.tray.setToolTip(f"{APP_NAME} · 右键调节大小或退出")
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.setContextMenu(self._build_menu())
        self.tray.show()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.show()
            self.raise_()

    def _build_menu(self) -> QMenu:
        menu = QMenu(self)
        menu.setStyleSheet(
            """
            QMenu {
                background-color: #fffdfd;
                border: 1px solid #f0dfe4;
                border-radius: 12px;
                padding: 8px 6px;
                font-family: "Microsoft YaHei UI";
                font-size: 12px;
                color: #2f2a2c;
            }
            QMenu::item {
                padding: 6px 18px;
                border-radius: 7px;
                margin: 1px 4px;
            }
            QMenu::item:selected {
                background-color: #fde8ef;
                color: #be185d;
            }
            QMenu::separator {
                height: 1px;
                background: #f5e6eb;
                margin: 6px 10px;
            }
            """
        )

        slider_box = QWidget(menu)
        slider_box.setStyleSheet("background: transparent;")
        vb = QVBoxLayout(slider_box)
        vb.setContentsMargins(12, 6, 12, 8)
        vb.setSpacing(6)

        top_row = QHBoxLayout()
        lbl = QLabel("🔍 调节大小")
        lbl.setStyleSheet('font-family: "Microsoft YaHei UI"; font-size: 12px; font-weight: 600; color: #374151;')
        val_lbl = QLabel(f"{self.width()} px")
        val_lbl.setStyleSheet('font-family: "Microsoft YaHei UI"; font-size: 12px; font-weight: 700; color: #db2777;')
        top_row.addWidget(lbl)
        top_row.addStretch()
        top_row.addWidget(val_lbl)
        vb.addLayout(top_row)

        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setFixedWidth(185)
        slider.setRange(140, 520)
        slider.setValue(self.width())
        slider.setStyleSheet(
            """
            QSlider::groove:horizontal {
                height: 6px;
                background: #f3dfe6;
                border-radius: 3px;
            }
            QSlider::sub-page:horizontal {
                background: #f472b6;
                border-radius: 3px;
            }
            QSlider::handle:horizontal {
                width: 15px;
                height: 15px;
                margin: -5px 0;
                border-radius: 7px;
                background: #ec4899;
                border: 2px solid #ffffff;
            }
            """
        )

        def on_slide(v: int) -> None:
            val_lbl.setText(f"{v} px")
            self.set_pet_size(v)

        slider.valueChanged.connect(on_slide)
        vb.addWidget(slider)

        slider_action = QWidgetAction(menu)
        slider_action.setDefaultWidget(slider_box)
        menu.addAction(slider_action)

        menu.addSeparator()

        act_timer = menu.addAction("⏰ 上下班计时  (单击桌宠)")
        act_timer.triggered.connect(self.toggle_work_timer)

        act_offwork = QAction("🎉 下班庆祝视频", menu, checkable=True)
        act_offwork.setChecked(self._offwork_mode)
        act_offwork.toggled.connect(self._on_off_work_state_changed)
        menu.addAction(act_offwork)

        pending = self.todo_win.pending_count()
        todo_lbl = f"📝 待办清单  [{pending}]  (双击桌宠)" if pending > 0 else "📝 待办清单  (双击桌宠)"
        act_todo = menu.addAction(todo_lbl)
        act_todo.triggered.connect(self.toggle_todo_list)

        skin_menu = menu.addMenu("👕 切换皮肤")
        skin_group = QActionGroup(skin_menu)
        skin_group.setExclusive(True)
        for sk in self.skins_info:
            act_sk = QAction(sk["name"], skin_menu, checkable=True)
            act_sk.setChecked(sk["id"] == self._skin_id)
            act_sk.triggered.connect(lambda _=False, sid=sk["id"]: self.set_skin(sid))
            skin_group.addAction(act_sk)
            skin_menu.addAction(act_sk)

        if sys.platform == "darwin":
            skin_menu.addSeparator()
            action = skin_menu.addAction("导入私人皮肤包…")
            action.triggered.connect(lambda: QTimer.singleShot(0, self._import_wardrobe))

        menu.addSeparator()

        if sys.platform == "darwin":
            act_input = menu.addAction("⌨️ 启用打字跟随…")
            act_input.triggered.connect(self._enable_typing)
            act_input.setVisible(not self.input_detector.keyboard_enabled)
            menu.aboutToShow.connect(lambda: act_input.setVisible(not self.input_detector.keyboard_enabled))

        act_pop = QAction("✨ 按键冒泡动效", menu, checkable=True)
        act_pop.setChecked(bool(self.settings.get("show_key_popups", True)))
        act_pop.toggled.connect(self._set_key_popups)
        menu.addAction(act_pop)

        act_top = QAction("📌 窗口始终置顶", menu, checkable=True)
        act_top.setChecked(bool(self.settings.get("always_on_top", True)))
        act_top.toggled.connect(self._set_always_on_top)
        menu.addAction(act_top)

        act_reset = menu.addAction("📍 重置到右下角")
        act_reset.triggered.connect(self._reset_position)

        menu.addSeparator()

        act_quit = menu.addAction("❌ 退出")
        act_quit.triggered.connect(self.quit_app)
        return menu

    def _enable_typing(self) -> None:
        from PyQt6.QtWidgets import QMessageBox

        if not self.input_detector.request_access():
            QMessageBox.information(
                self, "启用打字跟随",
                f"请在「系统设置 → 隐私与安全性 → 输入监视」中允许「{APP_NAME}」，"
                "如系统提示，请退出后重新打开。\n\n"
                "按键状态仅用于本地打字、拍桌和键帽动画。未授权时，桌宠仍可跟随鼠标。",
            )

    def _position_timer_card(self) -> None:
        self.timer_card.adjustSize()
        cw, ch = self.timer_card.width(), self.timer_card.height()
        x = self.x() + (self.width() - cw) // 2
        y = self.y() - ch + 8
        screen = QApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            x = max(geo.left() + 6, min(x, geo.right() - cw - 6))
            if y < geo.top() + 6:
                y = self.y() + self.height() - 6
        self.timer_card.move(x, y)

    def toggle_work_timer(self) -> None:
        if self.timer_card.isVisible():
            self.timer_card.hide()
        else:
            self.timer_card._refresh_display()
            self._position_timer_card()
            self.timer_card.show()
            self.timer_card.raise_()
            if self.settings.get("always_on_top", True):
                _enforce_win32_topmost(self.timer_card)

    def toggle_todo_list(self) -> None:
        if self.todo_win.isVisible():
            self.todo_win.hide()
        else:
            x = self.x() - self.todo_win.width() - 8
            y = max(40, self.y() + self.height() - self.todo_win.height())
            if x < 16:
                x = self.x() + self.width() + 8
            self.todo_win.move(x, y)
            self.todo_win.show()
            self.todo_win.raise_()
            self.todo_win.activateWindow()
            if self.todo_win.add_bar.isVisible():
                self.todo_win.input_box.setFocus()
            if self.settings.get("always_on_top", True):
                _enforce_win32_topmost(self.todo_win)

    def set_pet_size(self, px: int) -> None:
        px = max(140, min(520, int(px)))
        old_w, old_h = self.width(), self.height()
        cx = self.x() + old_w // 2
        bottom = self.y() + old_h
        self.setFixedSize(px, px)
        self.move(cx - px // 2, bottom - px)
        if self.timer_card.isVisible():
            self._position_timer_card()
        self.settings["size"] = px
        self.settings["pos"] = [self.x(), self.y()]
        save_settings(self.settings)
        self.update()

    def _set_always_on_top(self, checked: bool) -> None:
        self.settings["always_on_top"] = bool(checked)
        self._apply_window_flags()
        save_settings(self.settings)

    def _import_wardrobe(self) -> None:
        from zipfile import BadZipFile

        from PyQt6.QtWidgets import QFileDialog, QMessageBox

        from .mac_skins import install_wardrobe

        filename, _ = QFileDialog.getOpenFileName(
            self, "导入私人皮肤包", "", "阿缘桌宠皮肤包 (*.ayuan)"
        )
        if not filename:
            return
        if mac_wardrobe_dir() and QMessageBox.question(
                self, APP_NAME, "替换已导入的七套皮肤？设置和待办会保留。",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            install_wardrobe(filename)
        except (OSError, ValueError, BadZipFile, RuntimeError, Image.DecompressionBombError) as exc:
            QMessageBox.warning(self, APP_NAME, f"未能导入皮肤包。请检查文件是否完整。\n{exc}")
            return
        finally:
            QApplication.restoreOverrideCursor()
        self.skins_info = discover_skins()
        self.set_skin(PERSONAL_SKIN)

    def _set_key_popups(self, checked: bool) -> None:
        self.settings["show_key_popups"] = bool(checked)
        if not checked:
            self._bubbles.clear()
        save_settings(self.settings)

    def _spawn_key_bubble(self, label: str, norm_x: float) -> None:
        portrait = self._surface is not None
        x = max(0.14, min(0.84, norm_x + random.uniform(-0.025, 0.025)))
        y = .71 if portrait else random.uniform(0.77, 0.82)
        self._bubbles.append(
            KeyBubble(
                label=label,
                x=x,
                y=y,
                vx=0.0 if portrait else random.uniform(-0.06, 0.06),
                vy=-.17 if portrait else random.uniform(-0.48, -0.36),
                rot=0.0 if portrait else random.uniform(-7.0, 7.0),
                life=0.0,
                max_life=.58 if portrait else .82,
                theme_idx=self._theme_cycle % len(KEYCAP_THEMES),
            )
        )
        self._theme_cycle += 1
        if len(self._bubbles) > 14:
            self._bubbles = self._bubbles[-14:]

    def _stop_loader(self, timeout_ms: int = 3000) -> None:
        """Stop the background clip decoder without leaving a running QThread behind.

        ``QThread.quit()`` only leaves the thread's event loop, and this loader has
        none — it must be interrupted, otherwise Qt destroys a running QThread and
        the process aborts on exit (0xC0000409 / "Destroyed while thread is still
        running").
        """
        loader = self._loader
        if loader is None or not loader.isRunning():
            return
        loader.requestInterruption()
        if not loader.wait(timeout_ms):
            loader.terminate()
            loader.wait(1000)

    def quit_app(self) -> None:
        self._stop_loader()
        self.input_detector.stop()
        self.timer_card.hide()
        self.todo_win.hide()
        self.settings["pos"] = [self.x(), self.y()]
        save_settings(self.settings)
        self.tray.hide()
        QApplication.quit()

    def _start_action(self, action: str, seam: float = .06) -> None:
        """Start a new clip at the shared rest pose, after the previous motion finishes."""
        if action == "offwork":
            self._enter_offwork_state()
            return
        self._snapshot_seam(seam)
        if action == "slam":
            from_keys = self._state in ("typing", "enter_typing", "retract_to_slam")
            self._slam_idx = self.slam_start_retract if from_keys else self.slam_start_idle
            self._slam_pending = self._slam_impact_fired = False
        elif action == "typing":
            self._typing_idx, self._typing_dir = 0.0, 1.0
            action = "enter_typing"
        elif action == "mouse":
            self._mouse_idx, self._mouse_dir = 0.0, 1.0
            self._grip = 0.0
        elif self._state != "mouse" or self._surface is None:
            self._idle_idx, self._idle_dir = 0.0, 1.0
        self._state = action

    def _advance_classic_keys(self, dt: float, wanted: str) -> None:
        """The short 1.3 take has a five-frame reach and a reversible hand loop."""
        start = self.typing_loop_start
        step = self.fps * dt
        if wanted == "slam" and self._state != "retract_to_slam":
            if self._state == "typing":
                self._snapshot_seam(.05)
                self._typing_idx = start
            self._state = "retract_to_slam"

        if self._state == "enter_typing":
            self._typing_idx = min(start, self._typing_idx + 2.4 * step)
            if self._typing_idx >= start:
                self._state = "typing"
                self._typing_dir = 1.
        elif self._state == "typing":
            if wanted == "typing":
                self._typing_idx, self._typing_dir = _pingpong(
                    self._typing_idx, self._typing_dir, step, start, len(self.typing_frames) - 1)
            else:
                self._snapshot_seam(.06)
                self._typing_idx = start
                self._state = "retract_to_out"
        elif wanted == "typing":
            self._state = "enter_typing"
        else:
            speed = 3.8 if wanted == "slam" else 1.8
            self._typing_idx = max(0., self._typing_idx - speed * step)
            if self._typing_idx == 0.:
                self._start_action(wanted, .06 if wanted == "slam" else .09)

    def _advance_work(self, dt: float, wanted: str) -> None:
        # The mouse pose shares the forward-facing head and blink cycle with idle.
        if self._state == "idle" or (self._state == "mouse" and self._surface is not None):
            self._idle_idx, self._idle_dir = _pingpong(
                self._idle_idx, self._idle_dir, self.idle_fps * dt, 0.0, len(self.idle_frames) - 1)
        if self.classic_keys:
            if self._state in ("idle", "mouse") and wanted in ("typing", "slam"):
                # A key used to wait for the entire mouse reach to play backwards.
                self._grip = 0.
                self._start_action(wanted, .07 if wanted == "typing" else .09)
                if wanted == "typing":
                    return
            elif self._state in ("enter_typing", "typing", "retract_to_out", "retract_to_slam"):
                self._advance_classic_keys(dt, wanted)
                return
        if self._state == "idle":
            if wanted != "idle":
                self._start_action(wanted)
            return

        if self._state == "slam":
            last = len(self.slam_frames) - 1
            speed = 1.
            if self.classic_keys:
                speed = 1.85 if self._slam_idx < self.slam_impact_frame - 9 else 1.05
            self._slam_idx = min(last, self._slam_idx + speed * self.slam_fps * dt)
            if not self._slam_impact_fired and self._slam_idx >= self.slam_impact_frame:
                self._slam_impact_fired = True
                if not self._offwork_mode and self.shake_on_slam:
                    self._shake_timer = 0.13
            if self._slam_idx >= last:
                if self.slam_end_pose == "in" and self.typing_frames:
                    # Some older skins finish with both hands still on the keys.
                    self._snapshot_seam(0.08)
                    self._typing_idx, self._typing_dir = self.typing_loop_start, 1.0
                    self._state = "typing"
                else:
                    self._start_action(wanted, .11 if self.classic_keys else .06)
            return

        mouse = self._state == "mouse"
        if mouse:
            index, direction = self._mouse_idx, self._mouse_dir
            start, last = self.mouse_loop_start, len(self.mouse_frames) - 1
            fps, active = self.mouse_fps, wanted == "mouse"
        else:
            index, direction = self._typing_idx, self._typing_dir
            start, last = self.typing_loop_start, len(self.typing_frames) - 1
            fps, active = self.fps, wanted == "typing"

        if mouse and self.mouse_tracking:
            # Only the reach is prerecorded. Move the hand and the physical
            # mouse together once the fingers have cleared the keyboard.
            if active:
                index = min(last, index + fps * dt)
                if index >= last - 2:
                    self._grip = min(1.0, self._grip + dt / .09)
            elif self._grip > 0:
                self._grip = max(0.0, self._grip - dt / .09)
            else:
                index = max(0.0, index - fps * dt)
        elif not mouse and self.typing_cyclic:
            # The last sample leads straight back to the first keystroke.
            # Keep fractional time across this seam. On release take the
            # shorter path back to the neutral hands, then lift the head.
            period = last + 1 - start
            step = fps * dt
            if active:
                index += step
                if index >= start:
                    index = start + (index - start) % period
            elif index > start + period / 2:
                index += step
                if index >= last + 1:
                    index = max(0.0, start - (index - last - 1))
            else:
                index = max(0.0, index - step)
        elif not active:
            # Always retract from the actual position, including the far end of
            # the hand loop. Bound latency for legacy clips with very long tails.
            index = max(0.0, index - max(60.0, last / 0.55) * dt)
            direction = 1.0
        elif index < start:
            index = min(start, index + max(36.0, fps) * dt)
            direction = 1.0
        else:
            index, direction = _pingpong(index, direction, fps * dt, start, last)

        if mouse:
            self._mouse_idx, self._mouse_dir = index, direction
        else:
            self._typing_idx, self._typing_dir = index, direction
            self._state = "typing" if index >= start else "enter_typing"
        if not active and index <= 0.0:
            self._start_action(wanted)

    def _tick(self) -> None:
        now = time.perf_counter()
        dt = min(0.05, max(0.001, now - self._last_tick))
        self._last_tick = now

        # Poll through sleep to drain the OS key latches, but never enqueue
        # sleeping input or replay keycaps and impact effects on wake-up.
        pressed_events, typing, enter, mouse, _ = self.input_detector.poll()
        if self._state in NIGHT_CLIPS:
            self._advance_offwork(dt)
        elif self._offwork_mode:
            self._advance_work(dt, "offwork")
        else:
            if typing:
                self._last_key_time = now
                self._last_mouse_time = -10.0
            elif mouse and (not self.classic_keys or now - self._last_key_time > .25):
                self._last_mouse_time = now
                self._last_key_time = -10.0
            if pressed_events and self.settings.get("show_key_popups", True):
                for label, norm_x in pressed_events[:3]:
                    self._spawn_key_bubble(label, norm_x)

            # The original short take can restart once the impact has landed.
            # Longer takes buffer one press until their recovery is complete.
            if enter and self.classic_keys and self._state == "slam":
                if self._slam_idx >= self.slam_impact_frame + 2:
                    self._start_action("slam")
            elif enter and self.slam_frames:
                self._slam_pending = True
                self._last_key_time = self._last_mouse_time = -10.0
            if self._slam_pending:
                wanted = "slam"
            elif self.typing_frames and now - self._last_key_time <= self._typing_debounce_sec:
                wanted = "typing"
                # A single tap must survive the previous action's retraction.
                if self._state not in ("enter_typing", "typing"):
                    self._last_key_time = now
            elif self.mouse_frames and now - self._last_mouse_time <= self._mouse_debounce_sec:
                wanted = "mouse"
                if self._state != "mouse":
                    self._last_mouse_time = now
            else:
                wanted = "idle"
            self._advance_work(dt, wanted)

        if self._seam_t < 1.0:
            self._seam_t = min(1.0, self._seam_t + dt / self._seam_dur)
            if self._seam_t >= 1.0:
                self._prev_arr = None

        if self._shake_timer > 0.0:
            self._shake_timer = max(0.0, self._shake_timer - dt)

        alive: list[KeyBubble] = []
        for b in self._bubbles:
            b.life += dt
            if b.life < b.max_life:
                b.x += b.vx * dt
                b.y += b.vy * dt
                b.vy *= 0.94
                b.vx *= 0.96
                alive.append(b)
        self._bubbles = alive

        self.update()

    def _draw_key_bubbles(self, painter: QPainter) -> None:
        if not self._bubbles:
            return
        w, h = float(self.width()), float(self.height())
        font_px = max(10, int(round(w * 0.044)))
        font = QFont("Segoe UI")
        font.setPixelSize(font_px)
        font.setBold(True)
        painter.setFont(font)
        fm = QFontMetricsF(font)

        for b in self._bubbles:
            t = b.life / b.max_life
            if self._surface is not None:
                # No scale or rotation jumps over the fingers while typing.
                pop_scale = .90
                alpha = .78 * math.sin(math.pi * t) ** 2
            else:
                if t < 0.14:
                    u = t / 0.14
                    pop_scale = 0.45 + 0.73 * math.sin(u * math.pi * 0.5)
                elif t < 0.28:
                    u = (t - 0.14) / 0.14
                    pop_scale = 1.18 - 0.18 * u
                else:
                    pop_scale = 1.0 - 0.12 * ((t - 0.28) / 0.72)

                if t < 0.08:
                    alpha = t / 0.08
                elif t > 0.58:
                    alpha = max(0.0, 1.0 - ((t - 0.58) / 0.42) ** 1.35)
                else:
                    alpha = 1.0

            top_rgb, lip_rgb, border_rgb, text_rgb = KEYCAP_THEMES[b.theme_idx]
            a_u8 = int(max(0, min(255, round(alpha * 255))))

            text_w = fm.horizontalAdvance(b.label)
            pad_x = max(6.0, w * 0.020)
            cap_h = max(19.0, w * 0.072)
            cap_w = max(cap_h, text_w + pad_x * 2.0)
            lip_h = max(2.5, w * 0.010)
            radius = max(5.0, cap_h * 0.30)

            cx = max(cap_w * 0.55, min(w - cap_w * 0.55, b.x * w))
            cy = b.y * h

            painter.save()
            painter.translate(cx, cy)
            painter.rotate(b.rot * (1.0 - t * 0.4))
            painter.scale(pop_scale, pop_scale)

            shadow_rect = QRectF(-cap_w * 0.5, -cap_h * 0.5 + lip_h + 2.0, cap_w, cap_h)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor(40, 28, 36, int(a_u8 * 0.22))))
            painter.drawRoundedRect(shadow_rect, radius, radius)

            lip_rect = QRectF(-cap_w * 0.5, -cap_h * 0.5 + lip_h, cap_w, cap_h)
            painter.setBrush(QBrush(QColor(lip_rgb[0], lip_rgb[1], lip_rgb[2], a_u8)))
            painter.setPen(QPen(QColor(border_rgb[0], border_rgb[1], border_rgb[2], a_u8), 1.4))
            painter.drawRoundedRect(lip_rect, radius, radius)

            top_rect = QRectF(-cap_w * 0.5, -cap_h * 0.5, cap_w, cap_h)
            painter.setBrush(QBrush(QColor(top_rgb[0], top_rgb[1], top_rgb[2], a_u8)))
            painter.setPen(QPen(QColor(border_rgb[0], border_rgb[1], border_rgb[2], a_u8), 1.4))
            painter.drawRoundedRect(top_rect, radius, radius)

            painter.setPen(QColor(text_rgb[0], text_rgb[1], text_rgb[2], a_u8))
            painter.drawText(top_rect, Qt.AlignmentFlag.AlignCenter, b.label)
            painter.restore()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        if self._shake_timer > 0.0:
            u = 1.0 - (self._shake_timer / 0.13)
            amp = max(2.5, self.width() * 0.014)
            dy = math.sin(u * math.pi) * amp
            painter.translate(0.0, dy)

        target = self.rect()
        pms, arrs, idx = self._current_clip_and_index()

        blending = self._prev_arr is not None and self._seam_t < 0.995
        if blending or self._surface is not None:
            out = arrs[idx]
            if blending and self._prev_arr.shape == out.shape:
                out = blend_rgba(self._prev_arr, out, self._seam_t)
            if self._surface is not None:
                tag = self._state if self._state in DAY_CLIPS + NIGHT_CLIPS else "typing"
                # Both APIs use Qt logical screen coordinates, even on mixed-DPI desktops.
                pos = QCursor.pos()
                screen = QApplication.screenAt(pos) or self.screen()
                gaze = screen_target(pos, screen.geometry()) if screen else (0.0, 0.0)
                out = self._surface.render(out, tag, idx, time.perf_counter(), gaze, blending=blending,
                                           blink_index=round(self._idle_idx), lids=self.idle_arrs,
                                           grip=self._grip if tag == "mouse" else 0.0)
            h, w = out.shape[:2]
            qimg = QImage(out.data, w, h, w * 4, QImage.Format.Format_RGBA8888_Premultiplied)
            painter.drawImage(target, qimg)
        else:
            painter.drawPixmap(target, pms[idx])

        self._draw_key_bubbles(painter)
        if self._state == "offwork_sleep":
            self._draw_sleep_zzz(painter)

    def _draw_sleep_zzz(self, painter: QPainter) -> None:
        now = time.perf_counter()
        w, h = float(self.width()), float(self.height())
        base_px = max(12, int(round(w * 0.058)))
        for i, ch in enumerate(("z", "Z", "z")):
            phase = ((now * 0.42) + i * 0.33) % 1.0
            alpha = math.sin(phase * math.pi)
            if alpha <= 0.03:
                continue
            a_u8 = int(round(alpha * 220))
            px = max(10, int(round(base_px * (0.72 + phase * 0.55))))
            x = w * (0.68 + phase * 0.16) + math.sin(phase * math.pi * 2.0) * (w * 0.022)
            y = h * (0.28 - phase * 0.20)
            painter.save()
            painter.translate(x, y)
            painter.rotate(-10.0 + phase * 18.0)
            # Use a small rounded stroke so sleep marks stay legible even
            # without a font database (including the offscreen Qt driver).
            height = px * (0.74 if ch == "Z" else 0.56)
            path = QPainterPath()
            path.moveTo(0, -height)
            path.lineTo(height * .87, -height)
            path.lineTo(0, 0)
            path.lineTo(height * .94, 0)
            for color, weight in ((QColor(75, 53, 74, int(a_u8 * .62)), .41),
                                  (QColor(255, 245, 250, a_u8), .23)):
                pen = QPen(color, height * weight)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                painter.strokePath(path, pen)
            painter.restore()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.globalPosition().toPoint()
            self._drag_pos = self._press_pos - self.frameGeometry().topLeft()
            self._drag_moved = False
            self._dbl_clicked = False
            event.accept()
        elif event.button() == Qt.MouseButton.RightButton:
            self._menu_open = True
            try:
                menu = self._build_menu()
                menu.exec(event.globalPosition().toPoint())
            finally:
                self._menu_open = False
            self.tray.setContextMenu(self._build_menu())
            self._keep_topmost()
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
            cur = event.globalPosition().toPoint()
            if self._press_pos is not None and (cur - self._press_pos).manhattanLength() >= 5:
                self._drag_moved = True
                self._click_timer.stop()
            if self._drag_moved:
                self.move(cur - self._drag_pos)
                if self.timer_card.isVisible():
                    self._position_timer_card()
            event.accept()

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._click_timer.stop()
            self._dbl_clicked = True
            self.toggle_todo_list()
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            was_drag = self._drag_moved
            was_dbl = self._dbl_clicked
            self._drag_pos = None
            self._press_pos = None
            self._drag_moved = False
            self._dbl_clicked = False
            if was_drag:
                self.settings["pos"] = [self.x(), self.y()]
                save_settings(self.settings)
            elif not was_dbl:
                self._click_timer.start()
            event.accept()
