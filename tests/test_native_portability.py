"""Run the production CPU renderer with synthetic pixels and a GS01 mesh."""

import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from src import surface


class NativePortabilityTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "surface.bin"
        self.tags = ("idle", "mouse")
        header = struct.pack("<4sHHH", b"GS01", 111, 2, 1)
        self.path.write_bytes(header + bytes([204]) * (3 * 111 * 111))

    def test_frozen_library_comes_from_application(self):
        root = self.path.parent / "application"
        for platform, name in (("win32", "GogaSurface.dll"), ("darwin", "libGogaSurface.dylib")):
            with (
                self.subTest(platform=platform),
                patch.object(sys, "platform", platform),
                patch.object(sys, "frozen", True, create=True),
                patch.object(surface, "resource_dir", return_value=str(root)),
                patch.object(surface.ctypes, "CDLL") as loader,
            ):
                surface.PortraitSurface(self.path, self.tags)
                loader.assert_called_once_with(str(root / name))

    @unittest.skipUnless(sys.platform == "darwin" or
                         (Path(surface.resource_dir()) / "_build-private/GogaSurface.dll").is_file(),
                         "Windows native renderer not built")
    def test_native_head_hand_and_keyboard(self):
        mesh = surface.PortraitSurface(self.path, self.tags, blink_start=1)
        # The red and green channels encode original X and Y coordinates.
        y, x = np.indices((440, 440), dtype=np.uint8)
        pixels = np.stack((x, y, x ^ y, np.full_like(x, 255)), axis=-1)
        original = pixels.copy()
        neutral = mesh.render(pixels, "idle", 0, 0., (0., 0.))
        self.assertTrue(mesh.rendered)
        np.testing.assert_array_equal(neutral, original)
        for i, direction in enumerate((-1., 1.)):
            for tick in range(1, 7):
                frame = mesh.render(pixels, "mouse", 0, i + tick * .08, (direction, direction), grip=1.)
            self.assertTrue(mesh.rendered)
            # The face moves with the pointer. A forward push moves the
            # mouse down towards the viewer, leaving keyboard texels fixed.
            self.assertGreater(direction * (220 - int(frame[135, 220, 0])), 4)
            self.assertGreater(direction * (int(frame[396, 386, 1]) - (396 % 256)), 2)
            np.testing.assert_array_equal(frame[362:, :306], original[362:, :306])
        np.testing.assert_array_equal(pixels, original)
