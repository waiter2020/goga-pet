"""Animate textured front meshes. The native renderer needs no GPU or model files."""

from __future__ import annotations

import ctypes
import logging
import math
import struct
import sys
from pathlib import Path

import numpy as np
from PyQt6.QtCore import QPoint, QRect

from .env_check import resource_dir
from .eyelids import composite_lids


def screen_target(pos: QPoint, geometry: QRect) -> tuple[float, float]:
    """Map the display containing the pointer to [-1, 1], independent of the pet."""
    def axis(offset: int, size: int) -> float:
        if size <= 1:
            return 0.0
        return min(1.0, max(-1.0, 2 * offset / (size - 1) - 1.0))

    return axis(pos.x() - geometry.x(), geometry.width()), axis(pos.y() - geometry.y(), geometry.height())


class PortraitSurface:
    """One depth grid per animation frame, in the same order as the decoded textures."""

    MAX_YAW = .110
    MAX_PITCH = .074

    def __init__(self, path: Path, tags: tuple[str, ...], blink_start: int | None = None):
        # Keep native code inside the application, never in a user skin directory.
        root = Path(resource_dir())
        macos = sys.platform == "darwin"
        if not getattr(sys, "frozen", False):
            root /= "_build-mac" if macos else "_build-private"
        library = "libGogaSurface.dylib" if macos else "GogaSurface.dll"
        self._library = ctypes.CDLL(str(root / library))
        self._draw = self._library.render_portrait_v3
        self._draw.restype = ctypes.c_int
        self._draw.argtypes = [ctypes.c_void_p] * 3 + [ctypes.c_int] * 4 + [ctypes.c_float] * 7
        header = struct.Struct("<4sH" + "H" * len(tags))
        with path.open("rb") as f:
            magic, grid, *counts = header.unpack(f.read(header.size))
            if magic != b"GS01" or grid != 111 or not all(counts) or sum(counts) > 2048:
                raise ValueError("Invalid mesh header")
            size = sum(counts) * grid * grid
            data = f.read(size + 1)
            if len(data) != size:
                raise ValueError("Invalid mesh length")
        grids = np.frombuffer(data, dtype=np.uint8).reshape(-1, grid, grid)
        self.depths = dict(zip(tags, np.split(grids, np.cumsum(counts)[:-1])))
        self._grid = grid
        # Only the new portrait has matched, forward-facing eyes in every mouse pose.
        self._blink_start = blink_start if type(blink_start) is int and 0 < blink_start < counts[0] else None
        self._lid_sources: dict[int, np.ndarray] = {}
        self.offwork_fps = 18.
        self._yaw = self._pitch = 0.0
        self._eye_x = self._eye_y = 0.0
        self._hand_x = self._hand_y = 0.0
        self._vx = self._vy = 0.0
        self._last = -1.0
        self._sleep_start = None
        self._cache_key = None
        self._out = None
        self.rendered = False

    @classmethod
    def load(cls, directory: str, tags: tuple[str, ...], blink_start: int | None = None) -> PortraitSurface | None:
        path = Path(directory) / "surface.bin"
        if not path.exists():
            return None
        try:
            return cls(path, tags, blink_start)
        except (OSError, ValueError, AttributeError, struct.error):
            logging.exception("Could not load portrait geometry. Playing the base animation.")
            return None

    def prepare_blinks(self, frames: list[np.ndarray]) -> None:
        """Keep original lids for the mouse pose and precompose the idle seams."""
        self._lid_sources.clear()
        if self._blink_start is None:
            return
        for i in range(self._blink_start, len(frames)):
            self._lid_sources[i] = frames[i]
            frames[i] = composite_lids(frames[0], frames[i])

    def render(self, pixels: np.ndarray, tag: str, index: int, now: float,
               cursor: tuple[float, float], *, blending: bool = False,
               blink_index: int = 0, lids: list[np.ndarray] | None = None, grip: float = 0.) -> np.ndarray:
        depth = self.depths[tag]
        side = pixels.shape[0]
        if (not 0 <= index < len(depth) or pixels.shape != (side, side, 4)
                or pixels.dtype != np.uint8 or not pixels.flags.c_contiguous):
            return pixels
        # Repeated texture indices can still have different gazes and breathing phases.
        blink = 0
        if self._blink_start is not None:
            if tag == "idle":
                blink = max(0, index - self._blink_start + 1)
            elif tag == "mouse" and lids and self._blink_start <= blink_index < len(lids):
                blink = blink_index - self._blink_start + 1
        key = (tag, index, cursor, blink, grip)
        dt = max(0.0, now - self._last)
        if not blending and key == self._cache_key and dt < .008:
            return self._out
        self._last = now
        self._cache_key = None if blending else key
        if blink and lids and tag == "mouse":
            pixels = composite_lids(pixels, self._lid_sources.get(blink_index, lids[blink_index]))
        looking = tag in ("idle", "mouse")
        asleep = tag == "offwork_sleep"
        # Settle onto the actual photographed pose before starting a fresh
        # breathing cycle. Switching two absolute clocks jumps in phase.
        if asleep:
            if self._sleep_start is None:
                self._sleep_start = now
            breath = .65 * math.sin((now - self._sleep_start) * 1.64)
        else:
            self._sleep_start = None
            breath = math.sin(now * 2.14)
            if tag == "offwork":
                # Leave held poses and the hairline of the moving head sharp.
                # Keep the original 4/18 s release when increasing the sampling rate.
                breath *= max(0., 1. - index / (self.offwork_fps * (4 / 18)))
        dx, dy = (max(-1., min(1., v)) for v in cursor) if looking else (0., 0.)
        # Fast saccade followed by a slower neck turn. The time constants are
        # independent of clip speed and refresh rate, including on reversals.
        eye_ease = -math.expm1(-min(dt, .08) / .041)
        head_ease = -math.expm1(-min(dt, .08) / (.132 if looking else .052))
        self._eye_x += eye_ease * (dx - self._eye_x)
        self._eye_y += eye_ease * (dy - self._eye_y)
        # A critically damped wrist keeps velocity continuous on reversals.
        # Solve the spring analytically so 60 Hz and slower desktops agree.
        step = min(dt, .08)
        omega = 31.
        decay = math.exp(-omega * step)
        def follow(position, velocity, target):
            error = position - target
            drift = (velocity + omega * error) * step
            return target + (error + drift) * decay, (velocity - omega * drift) * decay

        self._hand_x, self._vx = follow(self._hand_x, self._vx, dx)
        self._hand_y, self._vy = follow(self._hand_y, self._vy, dy)
        grip = grip * grip * (3 - 2 * grip) if tag == "mouse" and index >= len(depth) - 3 else 0.
        self._yaw += head_ease * (self.MAX_YAW * dx - self._yaw)
        self._pitch += head_ease * (self.MAX_PITCH * dy - self._pitch)
        if asleep:
            self._yaw = self._pitch = 0.
        # Keep tracking beneath the lids without drawing an illuminated
        # sclera over an almost closed eye.
        gaze = (1., .85, .55, .12, 0.)[min(blink, 4)] if self._blink_start is not None and looking else 0.
        if self._out is None or self._out.shape != pixels.shape:
            self._out = np.empty_like(pixels)
        self.rendered = bool(self._draw(
            pixels.ctypes.data, depth[index].ctypes.data, self._out.ctypes.data, side, self._grid, blink, asleep,
            self._yaw, self._pitch + (0. if asleep else breath * .005), breath,
            self._eye_x * gaze, self._eye_y * gaze,
            self._hand_x * grip, self._hand_y * grip,
        ))
        if not self.rendered:
            self._cache_key = None
            return pixels
        return self._out
