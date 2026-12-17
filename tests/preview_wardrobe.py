"""Capture all six private outfits through real Qt paints, without global hooks.

Set GOGAPET_PRIVATE_SKIN and GOGAPET_WARDROBE_DIR. Run with
python -m tests.preview_wardrobe <output folder>. Requires ffmpeg.
"""
import os
from pathlib import Path
from math import sin, pi
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QPoint, Qt, QRectF
from PyQt6.QtGui import QColor, QFont, QFontDatabase, QImage, QPainter

from tests.check_blossom import BlossomAcceptance, pet

IDS = ("piggy", "bear", "christmas", "christmas_sweater", "suit", "goga_king")
COLORS = ("#a7375c", "#86502f", "#aa303a", "#147260", "#324873", "#855d1f")
BACKS = ("#fbefee", "#f6f0e4", "#f7ebed", "#e8f3ed", "#ecf0f8", "#fdf4dc")
RATE, COUNT = 60, 1200
W, H = 376, 384
VIDEO = ["-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "13",
         "-preset", "fast", "-movflags", "+faststart"]
FFMPEG = ["ffmpeg", "-nostdin", "-y", "-v", "error"]


def label(painter, x, y, content, size, bold, color):
    font = QFont("Microsoft YaHei UI")
    font.setPixelSize(size)
    font.setBold(bold)
    painter.setFont(font)
    painter.setPen(QColor(color))
    painter.drawText(x, y, content)


def paint(pixmap, name, index):
    frame = QImage(W, H, QImage.Format.Format_RGBA8888)
    frame.fill(QColor("#fffdfa"))
    painter = QPainter(frame)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor(BACKS[index]))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(QRectF(6, 6, W - 12, H - 12), 21, 21)
    label(painter, 27, 41, name, 19, True, COLORS[index])
    label(painter, W - 57, 41, f"{index+1:02d}", 16, True, COLORS[index])
    painter.drawPixmap((W - pixmap.width()) // 2, 53, pixmap)
    painter.end()
    return frame


def capture(index, folder):
    skin = IDS[index]
    case = BlossomAcceptance("test_real_animations_and_switching")
    case.setUp()
    try:
        case.finish_loading("blossom")
        w = case.window
        w.setFixedSize(312, 312)
        w.set_skin(skin)
        case.finish_loading(skin)
        assert w.mouse_tracking and w.forward_wake and w._surface
        name = next(i["name"] for i in w.skins_info if i["id"] == skin).split(" ·")[0]
        path = folder / (skin + ".mp4")
        screen = w.screen().geometry()
        pos = screen.center()
        seen = set()
        keys = None
        with patch.object(pet, "QCursor", SimpleNamespace(pos=lambda: pos)), subprocess.Popen(
            FFMPEG + ["-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}",
                      "-r", str(RATE), "-i", "pipe:0", *VIDEO, str(path)], stdin=subprocess.PIPE
        ) as encoder:
            for k in range(COUNT):
                if k == 525:
                    w._on_off_work_state_changed(True)
                if k == 984:
                    w._on_off_work_state_changed(False)
                if 77 <= k < 257:
                    u = (k - 77) / 180
                    pos = screen.center() + QPoint(round(.47 * screen.width() * sin(2*pi*u)),
                                                   round(.47 * screen.height() * sin(4*pi*u)))
                else:
                    pos = screen.center()
                case.tick(mouse=77 <= k < 257, typing=296 <= k < 397, enter=k == 443)
                pix = w.grab()
                if not w._surface.rendered:
                    raise RuntimeError(f"Renderer missing for {skin}, frame {k}")
                if 320 <= k < 390:
                    roi = pix.toImage().copy(0, 268, 75, 34)
                    stamp = roi.constBits().asstring(roi.sizeInBytes())
                    if keys is not None and stamp != keys:
                        raise ValueError(f"Unstable keyboard for {skin} at frame {k}")
                    keys = stamp
                seen.add(w._state)
                frame = paint(pix, name, index)
                if k in (20, 147, 355, 474, 591, 909, 1032):
                    if not frame.save(str(folder / f"{skin}-{k}.png")):
                        raise OSError("Cannot save preview")
                encoder.stdin.write(frame.constBits().asstring(frame.sizeInBytes()))
            encoder.stdin.close()
            if encoder.wait():
                raise RuntimeError("Preview encoder failed")
        assert set(pet.DAY_CLIPS + pet.NIGHT_CLIPS).issubset(seen), seen
        print("PASS", skin, "all states and stable 312 px typing", flush=True)
    finally:
        case.doCleanups()


def main(folder):
    folder.mkdir(parents=True, exist_ok=True)
    BlossomAcceptance.setUpClass()
    for name in ("msyh.ttc", "msyhbd.ttc"):
        QFontDatabase.addApplicationFont(str(Path(os.environ["WINDIR"]) / "Fonts" / name))
    for i in range(len(IDS)):
        capture(i, folder)
    layout = "|".join(f"{i % 3 * W}_{i // 3 * H}" for i in range(6))
    for source, dest, args in [
        (".mp4", "wardrobe.mp4", VIDEO),
        ("-20.png", "wardrobe.png", ["-frames:v", "1"]),
    ]:
        inputs = [arg for skin in IDS for arg in ("-i", str(folder / (skin + source)))]
        subprocess.run(FFMPEG + inputs + ["-filter_complex", "xstack=inputs=6:layout=" + layout,
                                        *args, str(folder / dest)], check=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
