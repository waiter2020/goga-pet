"""Export only 63 finished data files locally. Do not publish the resulting pack."""
from __future__ import annotations

import argparse
import tempfile
import zipfile
from pathlib import Path

from src.mac_skins import FILES, validate_wardrobe


def export_pack(source: Path, target: Path) -> None:
    validate_wardrobe(source)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        staged = Path(temp) / "wardrobe.ayuan"
        with zipfile.ZipFile(staged, "w") as archive:
            for rel in FILES:
                path = source / rel
                if not path.resolve().is_relative_to(source.resolve()):
                    raise ValueError(f"Unexpected external skin path: {rel}")
                # WebP is already compressed, depth fields compress well.
                method = zipfile.ZIP_STORED if rel.endswith(".webp") else zipfile.ZIP_DEFLATED
                archive.write(path, rel, compress_type=method, compresslevel=3)
        staged.replace(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("dist-private/阿缘桌宠/_internal/assets/skins"))
    parser.add_argument("--output", type=Path, default=Path("dist-private/阿缘桌宠-七套皮肤.ayuan"))
    args = parser.parse_args()
    export_pack(args.source, args.output)
    print(f"Exported {len(FILES)} files to {args.output}")
