"""Environment self-check for 阿缘桌宠.

This module is deliberately free of third-party imports at module scope, so the
diagnostics always run — even on a machine where nothing has been installed yet:

    python main.py --check

It answers the two questions people actually hit when they deploy this project:
"is my Python usable?" and "are the runtime packages / asset files present?".
"""

from __future__ import annotations

import importlib
import importlib.metadata as importlib_metadata
import os
import platform
import sys
import tempfile
from dataclasses import dataclass

from . import APP_NAME

MIN_PYTHON: tuple[int, int] = (3, 10)
RECOMMENDED_PYTHON = "3.12"

# (import name, distribution name, purpose)
REQUIRED_MODULES: tuple[tuple[str, str, str], ...] = (
    ("PyQt6.QtWidgets", "PyQt6", "窗口 / 托盘 / 自绘界面"),
    ("numpy", "numpy", "帧数组与淡入淡出运算"),
    ("PIL", "Pillow", "WebP 动画解码"),
)

SKIN_IDS = ("piggy", "bear", "christmas", "christmas_sweater", "suit", "goga_king")
PERSONAL_SKIN = "blossom"
DAY_CLIPS = ("idle", "typing", "mouse", "slam")
NIGHT_CLIPS = ("offwork", "offwork_sleep")
PORTRAIT_FILES = ("meta.json", "poster.webp", *(f"{tag}.webp" for tag in DAY_CLIPS + NIGHT_CLIPS))

# The public bundle and the original single-portrait bundle share the night clips.
REQUIRED_ASSETS: tuple[str, ...] = (
    "app_icon.ico",
    "offwork.webp",
    "offwork_sleep.webp",
    *(os.path.join("skins", skin, name) for skin in SKIN_IDS for name in ("idle.webp", "meta.json")),
)
WARDROBE_FILES = tuple(
    os.path.join(skin, name) for skin in (PERSONAL_SKIN, *SKIN_IDS)
    for name in (*PORTRAIT_FILES, "surface.bin")
)
WARDROBE_ASSETS = ("app_icon.ico", *(os.path.join("skins", name) for name in WARDROBE_FILES))

INSTALL_HINT = (
    "请在本项目根目录执行：\n"
    "    python -m pip install -r requirements.txt\n"
    "若安装过程报错或很慢，建议使用 Python 3.12 + 64 位官方安装包，\n"
    "或直接运行一键脚本：powershell -ExecutionPolicy Bypass -File setup.ps1"
)

# Printed instead of INSTALL_HINT inside a frozen build: there is no pip to run,
# so the honest advice is "your download is incomplete", not "install packages".
FROZEN_HINT = (
    "这个可执行文件是绿色版，正常机器上不需要额外安装任何环境。\n"
    "出现上面的错误通常意味着压缩包没有解压完整：\n"
    f"    1. 请先把整个 zip 完整解压到一个文件夹，再双击其中的 {APP_NAME}.exe。\n"
    "    2. 不要在压缩包预览窗口里直接运行，也不要只复制 exe 一个文件；\n"
    f"    3. 若仍然失败，请重新下载或使用 {APP_NAME} 安装包。\n"
    "同目录下的 env-check.txt / logs\\ 里有完整诊断信息（可提交 issue）。"
)

if sys.platform == "darwin":
    INSTALL_HINT = "请在项目的 Python 3.12 虚拟环境中运行 python -m pip install -r requirements.txt。"
    FROZEN_HINT = f"请从磁盘映像将完整的 {APP_NAME}.app 拖到“应用程序”，然后重试。"


@dataclass
class Row:
    """One line of the self-check report."""

    label: str
    detail: str
    ok: bool
    fatal: bool = True


def is_writable_dir(path: str) -> bool:
    """True when we can actually create files in ``path`` (not just when it exists)."""
    try:
        os.makedirs(path, mode=0o700, exist_ok=True)
        with tempfile.TemporaryFile(dir=path) as probe:
            probe.write(b"ok")
        return True
    except OSError:
        return False


def resource_dir() -> str:
    """Where the bundled read-only assets live (``_internal`` once frozen)."""
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def data_dir() -> str:
    """Where user data (settings.json / todos.json) lives.

    Portable builds keep everything beside the exe. When the app is installed into
    a protected location (e.g. ``C:\\Program Files`` via the "for all users"
    installer option) that folder is read-only for a normal user, so fall back to
    ``%LOCALAPPDATA%\\GogaPet`` instead of silently failing to save settings.
    """
    if sys.platform == "darwin":
        # A signed .app must remain read-only, even when run from a writable location.
        override = os.environ.get("AYUAN_DATA_DIR")
        if override:
            return os.path.abspath(os.path.expanduser(override))
        return os.path.expanduser("~/Library/Application Support/AyuanPet")

    preferred = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else resource_dir()
    try:
        if is_writable_dir(preferred):
            return preferred
    except Exception:
        pass
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or os.path.expanduser("~")
    fallback = os.path.join(base, "GogaPet")
    try:
        os.makedirs(fallback, exist_ok=True)
    except Exception:
        return preferred
    return fallback


def _dist_version(dist_name: str) -> str:
    try:
        return importlib_metadata.version(dist_name)
    except Exception:
        return ""


def probe_module(module_name: str, dist_name: str) -> Row:
    """Import a module for real: a broken ABI shows up here and nowhere else."""
    try:
        importlib.import_module(module_name)
    except Exception as exc:  # ImportError, but also DLL/ABI failures
        return Row(dist_name, f"缺失（{type(exc).__name__}: {exc}）", ok=False)
    version = _dist_version(dist_name)
    return Row(dist_name, version or "已安装", ok=True)


def check_python() -> Row:
    version = platform.python_version()
    if sys.version_info < MIN_PYTHON:
        return Row(
            "Python",
            f"{version} 版本过低，需要 {MIN_PYTHON[0]}.{MIN_PYTHON[1]}+",
            ok=False,
        )
    detail = f"{version} ({platform.machine()})"
    if sys.version_info[:2] > (3, 13):
        detail += f"，建议 {RECOMMENDED_PYTHON}"
    return Row("Python", detail, ok=True)


def check_platform() -> Row:
    if sys.platform == "darwin":
        return Row("操作系统", f"macOS {platform.mac_ver()[0]} ({platform.machine()})", ok=True)
    if sys.platform != "win32":
        return Row("操作系统", f"{platform.system()} — 本项目支持 Windows 10/11 和 macOS", ok=False)
    return Row("操作系统", f"{platform.system()} {platform.release()}", ok=True)


def has_wardrobe(skins_dir: str) -> bool:
    # A single portrait mesh under blossom also exists in 1.8 bundles.
    return any(os.path.isfile(os.path.join(skins_dir, skin, "surface.bin")) for skin in SKIN_IDS)


def mac_wardrobe_dir() -> str:
    if sys.platform != "darwin":
        return ""
    from .mac_skins import installed_skins_dir

    return installed_skins_dir()


def check_assets(root: str | None = None) -> Row:
    assets = os.path.join(root or resource_dir(), "assets")
    required = WARDROBE_ASSETS if has_wardrobe(os.path.join(assets, "skins")) else REQUIRED_ASSETS
    missing = [rel for rel in required if not os.path.isfile(os.path.join(assets, rel))]
    imported = mac_wardrobe_dir() if root is None else ""
    if imported:
        missing.extend(os.path.join(imported, rel) for rel in WARDROBE_FILES
                       if not os.path.isfile(os.path.join(imported, rel)))
    if missing:
        preview = "、".join(missing[:4]) + ("…" if len(missing) > 4 else "")
        return Row("资源文件", f"缺少 {len(missing)} 个：{preview}", ok=False)
    return Row("资源文件", f"{assets} + {imported}" if imported else assets, ok=True)


def check_qt_platform_plugin() -> Row:
    """Require the real desktop plugin even when CI starts Qt offscreen."""
    if not getattr(sys, "frozen", False):
        return Row("Qt 平台插件", "源码运行，跳过", ok=True, fatal=False)
    root = resource_dir()
    plugin = "libqcocoa.dylib" if sys.platform == "darwin" else "qwindows.dll"
    for base, _dirs, files in os.walk(root):
        if os.path.basename(base).lower() == "platforms" and plugin in (f.lower() for f in files):
            return Row("Qt 平台插件", os.path.join(base, plugin), ok=True)
    return Row("Qt 平台插件", f"缺少 platforms/{plugin}，窗口无法创建", ok=False)


def check_mac_renderer() -> Row:
    """Catch missing library, wrong CPU architecture and incompatible exports."""
    import ctypes

    path = os.path.join(resource_dir(), "libGogaSurface.dylib")
    try:
        ctypes.CDLL(path).render_portrait_v3
    except (OSError, AttributeError) as exc:
        return Row("角色渲染器", f"{path} 加载失败（{exc}）", ok=False)
    return Row("角色渲染器", path, ok=True)


def check_data_dir() -> Row:
    path = data_dir()
    if is_writable_dir(path):
        return Row("配置目录", path, ok=True)
    return Row("配置目录", f"{path} 不可写（设置将无法保存）", ok=False, fatal=False)


def missing_packages() -> list[tuple[str, str]]:
    """Return ``(distribution, import path)`` for every unusable runtime package."""
    missing: list[tuple[str, str]] = []
    if getattr(sys, "frozen", False):
        return missing
    for module_name, dist_name, _ in REQUIRED_MODULES:
        try:
            importlib.import_module(module_name)
        except Exception:
            missing.append((dist_name, module_name))
    return missing


def collect(include_assets: bool = True) -> list[Row]:
    rows: list[Row] = [check_python(), check_platform()]
    # Always verify core runtime modules can actually be imported (catches broken DLLs in frozen builds too).
    rows.extend(probe_module(mod, dist) for mod, dist, _ in REQUIRED_MODULES)
    rows.append(check_qt_platform_plugin())
    if sys.platform == "darwin" and getattr(sys, "frozen", False):
        rows.append(check_mac_renderer())
    if include_assets:
        rows.append(check_assets())
    rows.append(check_data_dir())
    return rows


def _display_width(text: str) -> int:
    """Terminal column count: CJK characters occupy two columns."""
    import unicodedata

    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text)


def _pad(text: str, width: int) -> str:
    return text + " " * max(0, width - _display_width(text))


def render(rows: list[Row]) -> str:
    width = max(_display_width(r.label) for r in rows)
    lines = ["", f"{APP_NAME} 环境自检 / environment self-check", "=" * 46]
    for row in rows:
        mark = "[ OK ]" if row.ok else ("[FAIL]" if row.fatal else "[WARN]")
        lines.append(f"{mark} {_pad(row.label, width)}  {row.detail}")
    lines.append("=" * 46)

    failed = [r for r in rows if not r.ok and r.fatal]
    frozen = bool(getattr(sys, "frozen", False))
    if failed:
        lines.append("自检未通过：安装文件不完整。" if frozen else "自检未通过：缺少运行环境。")
        lines.append(FROZEN_HINT if frozen else INSTALL_HINT)
    else:
        warned = [r for r in rows if not r.ok]
        if warned:
            lines.append("自检通过（有警告，见上）。")
        else:
            lines.append("自检通过，可以运行：" + (os.path.basename(sys.executable) if frozen else "python main.py"))
    lines.append("")
    return "\n".join(lines)


REPORT_FILENAME = "env-check.txt"


def _force_utf8_stdout() -> None:
    """Keep redirected output (CI logs, .log files) readable on any console code page."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
        except Exception:
            pass


def emit(text: str, filename: str = REPORT_FILENAME) -> None:
    """Print when a console exists; otherwise drop the report next to the settings.

    ``--windowed`` PyInstaller builds have ``sys.stdout is None``, so a plain
    ``print`` would raise. Writing ``env-check.txt`` keeps the diagnostics usable
    for the packaged app and makes the build smoke test verifiable.

    ``filename`` lets self-test output go to its own file so it does not
    overwrite the environment report the build script reads right before it.
    """
    stream = sys.stdout if sys.stdout is not None else getattr(sys, "__stdout__", None)
    if stream is not None:
        try:
            stream.write(text)
            stream.flush()
            return
        except Exception:
            pass
    try:
        directory = data_dir()
        os.makedirs(directory, mode=0o700, exist_ok=True)
        with open(os.path.join(directory, filename), "w", encoding="utf-8") as f:
            f.write(text)
    except Exception:
        pass


def main(argv: list[str] | None = None) -> int:
    """Entry point for ``python -m src.env_check`` and ``main.py --check``."""
    _force_utf8_stdout()
    include_assets = "--no-assets" not in (argv if argv is not None else sys.argv[1:])
    rows = collect(include_assets=include_assets)
    emit(render(rows))
    return 0 if all(r.ok or not r.fatal for r in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
