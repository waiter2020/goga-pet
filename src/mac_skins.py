"""Import the local seven-outfit wardrobe without modifying the signed app."""
from __future__ import annotations

import json
import os
import shutil
import struct
import tempfile
import zipfile
from pathlib import Path

from . import env_check

FILES = tuple(Path(f).as_posix() for f in env_check.WARDROBE_FILES)
TAGS = env_check.DAY_CLIPS + env_check.NIGHT_CLIPS
HEADER = struct.Struct("<4s7H")


def installed_skins_dir() -> str:
    directory = Path(env_check.data_dir()) / "skins"
    return str(directory) if directory.is_dir() else ""


def validate_wardrobe(root: Path) -> None:
    """Check frame references against WebP pages and expanded GS01 lengths."""
    from PIL import Image

    for skin in (env_check.PERSONAL_SKIN, *env_check.SKIN_IDS):
        folder = root / skin
        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8-sig"))
        if (not isinstance(meta, dict) or meta.get("id") != skin or
                (skin != env_check.PERSONAL_SKIN and meta.get("portrait_rig") != "blossom-v6")):
            raise ValueError(f"皮肤标识不匹配（{skin}）")
        mesh = folder / "surface.bin"
        with mesh.open("rb") as stream:
            header = stream.read(HEADER.size)
        if len(header) != HEADER.size:
            raise ValueError(f"深度数据不完整（{skin}）")
        magic, grid, *counts = HEADER.unpack(header)
        if (magic != b"GS01" or grid != 111 or min(counts) < 1 or sum(counts) > 2048
                or mesh.stat().st_size != HEADER.size + sum(counts) * grid * grid):
            raise ValueError(f"深度数据格式错误（{skin}）")
        sequences = meta.get("sequences", {})
        if not isinstance(sequences, dict):
            raise ValueError(f"动画序列错误（{skin}）")
        for tag, count in zip((*TAGS, "poster"), (*counts, 1)):
            with Image.open(folder / f"{tag}.webp", formats=["WEBP"]) as im:
                if im.size != (440, 440) or not 1 <= im.n_frames <= 1024:
                    raise ValueError(f"动画规格错误（{skin}/{tag}）")
                sequence = sequences.get(tag)
                if sequence is None:
                    valid = im.n_frames == count
                else:
                    valid = (isinstance(sequence, list) and len(sequence) == count <= 1024
                             and all(type(i) is int and 0 <= i < im.n_frames for i in sequence))
                if not valid:
                    raise ValueError(f"动画帧与深度不匹配（{skin}/{tag}）")


def install_wardrobe(filename: str | Path, profile: Path | None = None) -> None:
    """Stage only expected data files, then swap. Never unpack arbitrary paths."""
    root = profile if profile is not None else Path(env_check.data_dir())
    root.mkdir(parents=True, exist_ok=True)
    current = root / "skins"
    if current.is_symlink() or (current.exists() and not current.is_dir()):
        raise ValueError("皮肤目录异常")
    if current.exists():
        # Never delete unrelated files from a user-created directory.
        existing = {p.relative_to(current).as_posix() for p in current.rglob("*")
                    if p.is_symlink() or not p.is_dir()}
        if existing - set(FILES) - {".DS_Store"} - {f"{Path(f).parent}/.DS_Store" for f in FILES}:
            raise ValueError("原皮肤目录包含其他文件，请先备份并移走")
    with tempfile.TemporaryDirectory(prefix=".import-", dir=root) as temp:
        staged = Path(temp) / "skins"
        previous = Path(temp) / "previous"
        with zipfile.ZipFile(filename) as pack:
            if len(pack.infolist()) != len(FILES) or set(pack.namelist()) != set(FILES):
                raise ValueError("请选择完整的七套皮肤包")
            if sum(entry.file_size for entry in pack.infolist()) > 512 * 1024**2:
                raise ValueError("皮肤包过大")
            for name in FILES:
                entry = pack.getinfo(name)
                limit = 256 * 1024 if name.endswith(".json") else 96 * 1024**2
                if not 0 < entry.file_size <= limit or entry.compress_type not in (
                        zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                    raise ValueError(f"文件规格错误（{name}）")
                dest = staged / name
                dest.parent.mkdir(exist_ok=True, parents=True)
                with pack.open(entry) as src, dest.open("xb") as out:
                    shutil.copyfileobj(src, out)
        validate_wardrobe(staged)
        if current.exists():
            current.rename(previous)
        try:
            staged.rename(current)
        except OSError:
            if previous.exists():
                previous.rename(current)
            raise
