"""Read-only checks for GogaPet 1.8 (blossom-v6) skins. Python 3.10+, Pillow, NumPy."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from math import isclose
from pathlib import Path
import struct
import sys

import numpy as np
from PIL import Image, features


# surface.bin is indexed by playback position, including holds, in this order.
SEQUENCES = {
    "idle": [0] * 81 + list(range(1, 7)),
    "typing": list(range(12)),
    "mouse": list(range(31)),
    "slam": list(range(13)) + [13] * 4 + list(range(14, 23)),
    "offwork": list(range(240)) + [0],
    "offwork_sleep": [0],
}
PAGES = {"poster": 1, **{k: max(v) + 1 for k, v in SEQUENCES.items()}}
FILES = {"meta.json", "surface.bin", *(tag + ".webp" for tag in PAGES)}
KNOWN_IDS = {"blossom", "piggy", "bear", "christmas", "christmas_sweater", "suit", "goga_king"}
WAKE = 160
SETTINGS = {
    "fps": 19, "idle_fps": 40, "blink_start": 81, "typing_loop_start": 5,
    "mouse_fps": 60, "mouse_loop_start": 18, "mouse_tracking": True, "classic_keys": True,
    "slam_fps": 25, "slam_start_idle": 0, "slam_start_retract": 0,
    "slam_impact_frame": 13, "slam_end_pose": "out", "shake_on_slam": False,
    "offwork_fps": WAKE * 18 / 84, "wake_start": WAKE, "wake_fps": 80 * 18 / 43,
    "forward_wake": True, "sleep_fps": 8,
}
# Fixed areas from tests/check_blossom.py, in 440px source coordinates (y, x).
ANCHORS = {
    "typing": {
        "left cuff/keys": [np.s_[345:, :80], np.s_[360:, :95], np.s_[375:, :108],
                           np.s_[383:, :116], np.s_[412:, :348]],
        "mouse": [np.s_[388:, 348:], np.s_[380:, 364:]],
    },
    "slam": {"keys": [np.s_[383:, :68], np.s_[410:]], "mouse": [np.s_[389:, 340:]]},
    "offwork": {"keys": [np.s_[383:, :68], np.s_[407:]], "mouse": [np.s_[386:, 349:]]},
}


def check(valid, message):
    if not valid:
        raise ValueError(message)


def check_meta(folder):
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8-sig"))
    check(isinstance(meta, dict), "meta.json must be an object")
    check(meta.get("id") == folder.name, f"meta.id must match folder {folder.name!r}")
    check(isinstance(meta.get("name"), str) and meta["name"].strip(), "empty or invalid meta.name")
    if folder.name != "blossom" or "portrait_rig" in meta:
        check(meta.get("portrait_rig") == "blossom-v6", "expected meta.portrait_rig = blossom-v6")
    check(meta.get("typing_cyclic", False) is False, "typing_cyclic must be absent or false")
    for key, expected in SETTINGS.items():
        actual = meta.get(key)
        if type(expected) is float:
            valid = type(actual) in (float, int) and isclose(actual, expected, rel_tol=1e-7)
        else:
            valid = type(actual) is type(expected) and actual == expected
        check(valid, f"meta.{key} = {actual!r}, expected {expected!r}")

    sequences = meta.get("sequences")
    check(isinstance(sequences, dict), "missing or invalid meta.sequences")
    check(not sequences.keys() - SEQUENCES.keys(), "unknown clip in meta.sequences")
    for tag, expected in SEQUENCES.items():
        seq = sequences.get(tag, list(range(PAGES[tag])))
        check(isinstance(seq, list) and len(seq) == len(expected),
              f"meta.sequences.{tag} must have {len(expected)} playback positions")
        for pos, (page, wanted) in enumerate(zip(seq, expected)):
            check(type(page) is int and page == wanted,
                  f"meta.sequences.{tag}[{pos}] = {page!r}, expected page {wanted}")


def check_surface(path):
    header = struct.Struct("<4s7H")
    counts = [len(seq) for seq in SEQUENCES.values()]
    size = header.size + sum(counts) * 111 * 111
    check(path.stat().st_size == size, f"surface.bin must be {size} bytes")
    raw = path.read_bytes()
    check(header.unpack_from(raw) == (b"GS01", 111, *counts),
          f"surface.bin expected GS01, grid 111, frame counts {counts}")
    grids = np.frombuffer(raw, dtype=np.uint8, offset=header.size).reshape(-1, 111 * 111)
    night = grids[sum(counts[:4]):-1]
    check(np.array_equal(night[WAKE], grids[-1]) and np.array_equal(night[0], night[-1]),
          "surface.bin has mismatched sleep or return grids")
    check(np.ptp(grids[0]) and np.ptp(grids[-1]), "surface.bin has flat idle or sleep grids")
    return sha256(raw).digest()


def check_frame(tag, i, frame, first, prev):
    label = f"{tag}.webp[{i}]"
    a = frame[:, :, 3]
    check(a.min() == 0 and a.max() == 255, f"{label} needs both clear and opaque pixels")
    for name, regions in ANCHORS.get(tag, {}).items():
        for region in regions:
            check(np.array_equal(frame[region], first[region]), f"{label} shifted {name}")
    if tag == "typing":
        check(a[370:390, 109:129].min() >= 250, f"{label} gap at left cuff")
        if i == 7:
            check(np.array_equal(frame[378, 116], prev[378, 116]), f"{label} flickering left key")
    if tag == "offwork":
        check(not (a[0].any() or a[-1].any() or a[:, 0].any() or a[:, -1].any()),
              f"{label} reaches canvas edge")
        if i:
            check_step(i - 1, i, prev, frame)


def check_step(i, j, prev, frame):
    change = np.abs(np.subtract(frame, prev, dtype=np.int16)).mean()
    check(0.1 < change < 15, f"offwork {i}->{j} frozen or abrupt, mean change {change:.4f}")


def face_digest(frame, tag, page):
    """Sample the untouched central face, following the mouth during sleep."""
    if tag not in ("offwork", "offwork_sleep"):
        return sha256(frame[100:194, 168:270].tobytes()).digest()
    # Landmark windows measured on the approved video, separate from the
    # pigment classifier. Check a mouth and an upper-face patch on every page.
    keys = np.array([
        (0, 222, 180), (20, 218, 178), (33, 220, 176), (57, 223, 171),
        (69, 220, 162), (82, 218, 181), (101, 221, 181), (110, 243, 214),
        (120, 254, 253), (130, 257, 280), (160, 252, 288), (179, 249, 282),
        (182, 247, 274), (185, 245, 268), (188, 243, 258), (192, 239, 236),
        (198, 228, 209), (212, 220, 187), (239, 220, 182),
    ])
    n = WAKE if tag == "offwork_sleep" else page
    x, y = (round(np.interp(n, keys[:, 0], keys[:, c])) for c in (1, 2))
    return sha256(frame[y-43:y+9, x-19:x+20].tobytes()).digest()


def collar_candidates(alpha, rgb):
    """Record only eligible offsets and original alpha values from the master."""
    roi = alpha[180:309, 115:325]
    r, g, b = rgb[180:309, 115:325, :3].astype(np.int16).transpose(2, 0, 1)
    y, x = np.nonzero((roi >= 50) & (roi < 250) & (r-g > 20) & (g-b > 12))
    y += 180
    x += 115
    windows = np.lib.stride_tricks.sliding_window_view(alpha, (9, 9))
    inside = windows[y - 4, x - 4].all(axis=(1, 2))
    y, x = y[inside], x[inside]
    return (y * alpha.shape[1] + x).astype(np.int32), alpha[y, x]


def check_collar(alpha, candidates, expected, key):
    # Undo only permitted fills in a temporary buffer, then verify the entire page.
    offsets, original = candidates
    restored = alpha.flatten()
    filled = restored[offsets] == 255
    restored[offsets[filled]] = original[filled]
    check(sha256(restored).digest() == expected,
          f"{key} alpha differs from master beyond allowed collar repairs")
    return int(filled.sum())


def audit(folder, master=None, *, allow_collar_repair=False):
    items = {p.name for p in folder.iterdir()}
    check(items == FILES, f"missing {sorted(FILES - items)}, unexpected {sorted(items - FILES)}")
    for name in sorted(FILES):
        path = folder / name
        check(path.is_file() and path.stat().st_size, f"missing or empty {name}")
    check_meta(folder)
    signature = {"surface.bin": check_surface(folder / "surface.bin")}
    if master:
        check(signature["surface.bin"] == master["surface.bin"], "surface.bin differs from master")
    if allow_collar_repair:
        if master:
            signature["repairs"] = 0
        else:
            signature["collar"] = {}

    # Stream each WebP and keep compact digests plus any requested repair data.
    for tag, count in PAGES.items():
        path = folder / (tag + ".webp")
        seen = set()
        prev = None
        with Image.open(path, formats=["WEBP"]) as im:
            check(im.size == (440, 440) and im.mode == "RGBA" and im.n_frames == count,
                  f"{path.name} expected 440x440 RGBA, {count} pages, got {im.size}, {im.mode}, {im.n_frames}")
            for i in range(count):
                im.seek(i)
                # Premultiply as the runtime does. Invisible RGB can change across WebP pages.
                frame = np.asarray(im.convert("RGBa"))
                if i == 0:
                    first = frame
                key = f"{path.name}[{i}]"
                alpha = np.asarray(im.getchannel("A"))
                signature[key] = sha256(alpha).digest()
                signature["face:" + key] = face_digest(frame, tag, i)
                if master:
                    check(signature["face:" + key] == master["face:" + key],
                          f"{key} face sample differs from master")
                collar = allow_collar_repair and (tag == "offwork_sleep" or (tag == "offwork" and i > 0))
                if collar and not master:
                    signature["collar"][key] = collar_candidates(alpha, np.asarray(im))
                if master and signature[key] != master[key]:
                    check(collar and key in master.get("collar", {}), f"{key} alpha differs from master")
                    signature["repairs"] += check_collar(alpha, master["collar"][key], master[key], key)
                check_frame(tag, i, frame, first, prev)
                digest = sha256(frame).digest()
                seen.add(digest)
                if tag == "offwork" and i == WAKE:
                    sleep = digest
                if tag == "offwork_sleep":
                    check(digest == sleep, f"{key} does not match offwork[{WAKE}]")
                prev = frame
        if tag == "offwork":
            check_step(count - 1, 0, prev, first)
        # The slam returns through two poses already seen on the outward stroke.
        minimum = 21 if tag == "slam" else count
        check(len(seen) >= minimum, f"{path.name} only {len(seen)} distinct visible pages, expected >= {minimum}")
    return signature


def discover(root):
    children = sorted(root.iterdir())
    if root.name in KNOWN_IDS or any(p.name in FILES for p in children):
        return [root]
    skins = []
    for p in children:
        if not p.is_dir():
            continue
        # A work directory may contain an isolated typing.webp or poster.webp.
        found = FILES.intersection(f.name for f in p.iterdir())
        if p.name in KNOWN_IDS or found & {"meta.json", "surface.bin"} or len(found) >= 2:
            skins.append(p)
    check(skins, f"no skins in {root}")
    return skins


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path, help="skin folder(s) or direct parent(s)")
    parser.add_argument("--master", type=Path, help="1.8 reference skin for exact alpha and surface comparisons")
    parser.add_argument("--allow-collar-repair", action="store_true",
                        help="with --master, allow interior collar alpha fills to 255 in night clips only")
    args = parser.parse_args()
    if args.allow_collar_repair and not args.master:
        parser.error("--allow-collar-repair requires --master")
    if not features.check("webp"):
        parser.error("Pillow needs WebP animation support")
    master = None
    try:
        if args.master:
            args.master = args.master.resolve()
            master = audit(args.master, allow_collar_repair=args.allow_collar_repair)
            print(f"MASTER OK {args.master}", flush=True)
        skins = dict.fromkeys(p for root in args.paths for p in discover(root.resolve()))
    except (OSError, ValueError, EOFError, SyntaxError, OverflowError, Image.DecompressionBombError) as e:
        parser.error(str(e))
    failures = 0
    for folder in skins:
        try:
            repairs = 0
            if folder != args.master:
                result = audit(folder, master, allow_collar_repair=args.allow_collar_repair)
                repairs = result.get("repairs", 0)
            detail = f" | collar fills across pages={repairs}" if args.allow_collar_repair else ""
            print(f"PASS {folder}{detail}", flush=True)
        except (OSError, ValueError, EOFError, SyntaxError, OverflowError, Image.DecompressionBombError) as e:
            print(f"FAIL {folder}: {e}", file=sys.stderr, flush=True)
            failures += 1
    counts = " ".join(f"{tag}={len(seq)}" for tag, seq in SEQUENCES.items())
    comparison = "exact alpha + face patches + surface" if master else "no master comparison"
    if args.allow_collar_repair:
        comparison = "alpha with collar repair + exact face patches + surface"
    print(f"{len(skins) - failures}/{len(skins)} passed | {comparison} | playback {counts}")
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
