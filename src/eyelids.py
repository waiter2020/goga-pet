"""Blend the six blink poses into the front-facing Blossom portrait."""

import numpy as np


def _lid_weights() -> np.ndarray:
    # The lash line spans the central, fully opaque part of this superellipse.
    # Fade only the surrounding skin, stopping below the eyebrows.
    y, x = np.ogrid[-12:13, -24:25]
    radius = ((x / 24) ** 4 + (y / 12) ** 4) ** .25
    t = np.clip((1 - radius) / .36, 0, 1)
    return np.rint(256 * t * t * (3 - 2 * t)).astype(np.uint16)[..., None]


_LID = _lid_weights()
_SKIN = 256 - _LID


def composite_lids(base: np.ndarray, closed: np.ndarray) -> np.ndarray:
    """Preserve the original head and hands while blinking in idle or mouse mode."""
    result = base.copy()
    if base.shape != (440, 440, 4) or closed.shape != base.shape:
        return result
    # All four premultiplied channels share the same weights. The sum,
    # including rounding, fits in uint16 even for fully opaque pixels.
    for x in (198, 253):
        area = np.s_[123:148, x - 24:x + 25]
        result[area] = (base[area] * _SKIN + closed[area] * _LID + 128) >> 8
    return result
