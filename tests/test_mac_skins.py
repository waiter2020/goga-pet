"""Use generated textures to exercise the private importer on public CI."""
import json
import os
import struct
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from scripts.export_mac_skins import export_pack
from src import env_check, mac_skins


def make_fixture(root: Path) -> Path:
    """Produce a tiny, complete wardrobe with distinct WebP pages and an idle hold."""
    frames = [Image.new("RGBA", (440, 440), (n, 81, 152, 255)) for n in (32, 128, 208)]
    mesh = struct.pack("<4s7H", b"GS01", 111, 4, 3, 3, 3, 3, 1) + bytes([170]) * (17 * 111**2)
    for skin in (env_check.PERSONAL_SKIN, *env_check.SKIN_IDS):
        folder = root / "source" / skin
        folder.mkdir(parents=True)
        meta = {"id": skin, "portrait_rig": "blossom-v6", "mouse_tracking": True,
                "typing_loop_start": 0, "mouse_loop_start": 0, "sequences": {"idle": [0, 0, 1, 2]}}
        (folder / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
        (folder / "surface.bin").write_bytes(mesh)
        for tag in (*mac_skins.TAGS, "poster"):
            tail = [] if tag in ("offwork_sleep", "poster") else frames[1:]
            frames[0].save(folder / f"{tag}.webp", save_all=True, append_images=tail,
                           duration=60, lossless=True)
    target = root / "test.ayuan"
    export_pack(root / "source", target)
    return target


class MacSkinTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.pack = make_fixture(Path(tmp.name))

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "独立用户"
        with patch.object(env_check, "data_dir", return_value=str(self.root)):
            mac_skins.install_wardrobe(self.pack)
            self.assertEqual(mac_skins.installed_skins_dir(), str(self.root / "skins"))

    def test_replace_and_discover(self):
        from src import video_pet
        note = self.root / "todos.json"
        note.write_bytes(b"keep")
        mac_skins.install_wardrobe(self.pack, self.root)
        with patch.object(video_pet, "mac_wardrobe_dir", return_value=str(self.root / "skins")):
            discovered = video_pet.discover_skins()
        self.assertEqual([s["id"] for s in discovered], [env_check.PERSONAL_SKIN, *env_check.SKIN_IDS])
        self.assertTrue(all(s["portrait"] for s in discovered))
        self.assertEqual(note.read_bytes(), b"keep")

    def test_bad_archive_preserves_previous(self):
        bad = self.root / "bad.ayuan"
        with zipfile.ZipFile(self.pack) as good, zipfile.ZipFile(bad, "w") as out:
            for path in good.namelist():
                out.writestr(path, b"bad" if path.endswith("surface.bin") else good.read(path))
        with self.assertRaises(ValueError):
            mac_skins.install_wardrobe(bad, self.root)
        mac_skins.validate_wardrobe(self.root / "skins")
        with zipfile.ZipFile(bad, "a") as out:
            out.writestr("../escape", b"unexpected")
        with self.assertRaises(ValueError):
            mac_skins.install_wardrobe(bad, self.root)
        self.assertFalse((self.root / "escape").exists())


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--fixture":
        profile = Path(sys.argv[2])
        profile.mkdir(parents=True, exist_ok=False)
        with tempfile.TemporaryDirectory() as work:
            mac_skins.install_wardrobe(make_fixture(Path(work)), profile)
    else:
        unittest.main()
