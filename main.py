"""Entry point for 阿缘桌宠.

Every third-party import happens *after* the environment preflight, so a missing
or broken package produces one clear, actionable message instead of a raw
traceback (or, in the ``--windowed`` build, no message at all).
"""

from __future__ import annotations

import faulthandler
import os
import sys

from src import APP_NAME, env_check

APP_VERSION = "1.9.1"
MUTEX_NAME = "Global\\VideoPet_SingleInstance_v1"

USAGE = f"""{APP_NAME}

用法:
  python main.py            启动桌宠
  python main.py --check    检查运行环境（缺依赖、缺资源、目录不可写）
  python main.py --selftest 启动窗口并检查动作素材，完成后自动退出
  python main.py --version  打印版本
  python main.py --help     显示本帮助
"""


def _ensure_single_instance() -> bool:
    """Keep one instance per Mac user and preserve the existing Windows mutex."""
    if sys.platform == "darwin":
        from PyQt6.QtCore import QLockFile

        directory = env_check.data_dir()
        os.makedirs(directory, mode=0o700, exist_ok=True)
        lock = QLockFile(os.path.join(directory, "AyuanPet.lock"))
        lock.setStaleLockTime(0)  # A live desktop pet can run for days.
        if not lock.tryLock(0):
            if lock.error() == QLockFile.LockError.LockFailedError:
                return False
            raise OSError(f"无法锁定桌宠数据目录 {directory} ({lock.error().name})")
        _ensure_single_instance._lock = lock  # type: ignore[attr-defined]
        return True

    import ctypes

    kernel32 = ctypes.windll.kernel32
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    mutex = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        return False
    _ensure_single_instance._mutex = mutex  # type: ignore[attr-defined]
    return True


def _install_crash_handler() -> None:
    """Dump crashes to a file and show a dialog — a windowed app has no console."""
    try:
        log_dir = os.path.join(env_check.data_dir(), "logs")
        os.makedirs(log_dir, exist_ok=True)
        log_path = os.path.join(log_dir, "goga-crash.log")
        # 只保留最近的记录：超过 256 KB 就在启动时截断，避免日志无限增长。
        try:
            if os.path.getsize(log_path) > 256 * 1024:
                os.replace(log_path, log_path + ".old")
        except OSError:
            pass
        # faulthandler 需要一个打开的文件描述符，所以这里必须提前打开；
        # 首次创建时写一行说明，避免用户看到一个空文件以为自己装错了。
        is_new = not os.path.exists(log_path) or os.path.getsize(log_path) == 0
        log_file = open(log_path, "a", encoding="utf-8", buffering=1)
        if is_new:
            log_file.write(
                f"# {APP_NAME} 崩溃日志：程序正常运行时本文件只有这两行说明，\n"
                "# 一旦出现 Python 异常或原生崩溃，堆栈会追加在下面。\n"
            )
    except Exception:
        return

    faulthandler.enable(log_file)
    reported = False

    def _hook(exc_type, exc, tb) -> None:
        nonlocal reported
        import traceback

        traceback.print_exception(exc_type, exc, tb, file=log_file)
        log_file.flush()
        if reported:
            return
        reported = True
        try:
            from PyQt6.QtWidgets import QApplication, QMessageBox

            if QApplication.instance() is None:
                return
            QMessageBox.critical(
                None,
                f"{APP_NAME} 运行出错",
                f"程序遇到未处理的异常，已写入日志：\n{log_path}\n\n"
                f"{exc_type.__name__}: {exc}",
            )
        except Exception:
            pass

    sys.excepthook = _hook


def _report_missing_dependencies(missing: list[tuple[str, str]]) -> int:
    names = "、".join(dist for dist, _ in missing)
    lines = [
        "",
        f"{APP_NAME} 缺少运行所需的 Python 包：{names}",
        "",
        env_check.INSTALL_HINT,
        "",
        "查看完整环境自检：python main.py --check",
        "",
    ]
    sys.stderr.write("\n".join(lines))
    sys.stderr.flush()
    return 2


def _create_application():
    from PyQt6.QtGui import QIcon
    from PyQt6.QtWidgets import QApplication

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setWindowIcon(QIcon(os.path.join(env_check.resource_dir(), "assets", "app_icon.ico")))
    app.setQuitOnLastWindowClosed(False)
    return app


def _mac_self_test() -> int:
    """Test the bundled assets without writing to the desktop user's profile."""
    from tempfile import TemporaryDirectory

    os.environ["AYUAN_SELFTEST"] = "1"
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    if os.environ.get("AYUAN_DATA_DIR"):
        # Build scripts can supply a separate sandbox with imported skins.
        return _run_self_test()
    with TemporaryDirectory(prefix="ayuan-selftest-") as sandbox:
        os.environ["AYUAN_DATA_DIR"] = sandbox
        try:
            return _run_self_test()
        finally:
            del os.environ["AYUAN_DATA_DIR"]


def _run_self_test() -> int:
    """Exercise the real window and wait for its asynchronous decoder.

    Used by the build script and CI, which cannot eyeball a GUI.
    """
    import time

    from PyQt6.QtCore import QTimer
    from src.video_pet import DAY_CLIPS, NIGHT_CLIPS, PERSONAL_SKIN, VideoPetWidget

    app = _create_application()
    paints: list[float] = []

    class MeasuredPet(VideoPetWidget):
        def paintEvent(self, event) -> None:
            super().paintEvent(event)
            paints.append(time.perf_counter())

    pet = MeasuredPet()
    pet.show()
    # On slower disks the poster can appear well before the first real frame.
    # A fallback must not make a damaged personal build pass its smoke test.
    initial_skin = pet._skin_id
    portrait = pet._portrait
    bundled = os.path.join(env_check.resource_dir(), "assets", "skins")
    private_expected = os.path.isdir(os.path.join(bundled, PERSONAL_SKIN))
    wardrobe = env_check.has_wardrobe(bundled) or bool(env_check.mac_wardrobe_dir()) or any(
        info["portrait"] and info["id"] != PERSONAL_SKIN for info in pet.skins_info
    )
    probe = QTimer(app)
    probe.setInterval(100)

    def finish_when_loaded() -> None:
        if pet._loader is not None and pet._loader.isFinished():
            probe.stop()
            # Measure completed Qt paints after decoding, independent of clip fps.
            paints.clear()
            QTimer.singleShot(2000 if portrait else 100, pet.quit_app)

    probe.timeout.connect(finish_when_loaded)
    probe.start()
    QTimer.singleShot(30000, pet.quit_app)
    app.exec()

    skins = [info.get("id", "?") for info in getattr(pet, "skins_info", [])]
    frames = len(getattr(pet, "idle_arrs", []) or [])
    counts = {tag: len(getattr(pet, f"{tag}_frames")) for tag in (*DAY_CLIPS, *NIGHT_CLIPS)}
    ok = bool(skins) and pet._skin_id == initial_skin and all(counts.values())
    ok = ok and pet.windowTitle() == APP_NAME and pet.tray.toolTip().startswith(APP_NAME)
    ok = ok and not app.windowIcon().pixmap(32).isNull() and not pet.tray.icon().pixmap(16).isNull()
    if wardrobe:
        ok = ok and portrait and pet.mouse_tracking and set(skins) == {PERSONAL_SKIN, *env_check.SKIN_IDS}
    if wardrobe or private_expected:
        ok = ok and PERSONAL_SKIN in skins and bool(pet.settings.get("blossom_applied"))
    if portrait:
        ok = ok and all(counts[tag] > 1 for tag in (*DAY_CLIPS, "offwork"))
        if wardrobe or private_expected:
            ok = ok and pet._surface is not None and pet._surface.rendered and all(
                len(pet._surface.depths[tag]) == count for tag, count in counts.items()
            )
    timing = ""
    if portrait and len(paints) > 1:
        times = sorted((b - a) * 1000 for a, b in zip(paints, paints[1:]))
        rate = len(times) / (paints[-1] - paints[0])
        timing = f"paints={len(paints)} rate={rate:.1f}/s p95={times[int(.95 * len(times))]:.1f}ms "
    env_check.emit(
        f"{APP_NAME} self-test: skin={','.join(skins) or 'none'} idle_frames={frames} "
        f"active={pet._skin_id} frames={counts} surface={bool(pet._surface and pet._surface.rendered)} "
        f"{timing}-> {'PASS' if ok else 'FAIL'}\n",
        filename="self-test.txt",
    )
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--help" in args or "-h" in args:
        env_check.emit(USAGE)
        return 0
    if "--version" in args or "-V" in args:
        env_check.emit(f"{APP_NAME} {APP_VERSION} (Python {sys.version.split()[0]})\n")
        return 0
    if "--check" in args or "--doctor" in args:
        return env_check.main(args)

    if sys.platform not in ("win32", "darwin"):
        env_check.emit(f"{APP_NAME} 支持 Windows 10 / 11 和 macOS（当前系统：{sys.platform}）。\n")
        return 3

    missing = env_check.missing_packages()
    if missing:
        return _report_missing_dependencies(missing)

    if "--selftest" in args:
        return _mac_self_test() if sys.platform == "darwin" else _run_self_test()

    from src.video_pet import VideoPetWidget

    if not _ensure_single_instance():
        return 0

    _install_crash_handler()

    app = _create_application()
    pet = VideoPetWidget()
    pet.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
