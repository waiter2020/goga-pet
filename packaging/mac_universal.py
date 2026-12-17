"""Prepare universal2 libraries in the CI virtualenv and audit the finished app."""
import struct
import subprocess
import sys
import sysconfig
from importlib.metadata import version
from pathlib import Path


def binaries(directory):
    # Qt framework libraries have no extension. Skip symlinks and data files.
    for path in directory.rglob("*"):
        if path.is_symlink() or not path.is_file():
            continue
        with path.open("rb") as stream:
            magic = stream.read(4)
        if magic in (struct.pack("<I", 0xFEEDFACF), struct.pack(">I", 0xCAFEBABE),
                     struct.pack(">I", 0xCAFEBABF)):
            yield path


def verify(path):
    subprocess.run(["lipo", path, "-verify_arch", "x86_64", "arm64"], check=True)


def prepare(arm):
    # Never change a developer's Python or installed packages.
    if sys.prefix == sys.base_prefix or sys.platform != "darwin":
        raise RuntimeError("Expected a disposable macOS virtual environment")
    from PyInstaller.depend.bindepend import get_python_library_path

    verify(get_python_library_path())
    packages = ["PyQt6-Qt6", "numpy", "Pillow"]
    subprocess.run([
        sys.executable, "-m", "pip", "install", "--target", arm,
        "--no-deps", "--only-binary=:all:", "--platform", "macosx_15_0_arm64",
        *(f"{name}=={version(name)}" for name in packages),
    ], check=True)
    site = Path(sysconfig.get_path("platlib")).resolve()
    if not site.is_relative_to(Path(sys.prefix).resolve()):
        raise RuntimeError("Expected virtualenv-local wheels")
    # Only merge the matching native binaries, before PyInstaller embeds its archive.
    for other in binaries(arm):
        native = site / other.relative_to(arm)
        if not native.resolve().is_relative_to(site) or not native.is_file():
            raise ValueError(f"Missing or external library {native}")
        archs = subprocess.check_output(["lipo", "-archs", native], text=True).split()
        if "arm64" in archs:
            verify(native)
            continue
        merged = native.with_name(native.name + ".universal2")
        subprocess.run(["lipo", "-create", native, other, "-output", merged], check=True)
        verify(merged)
        merged.replace(native)


if __name__ == "__main__":
    command, folder = sys.argv[1:]
    if command == "prepare":
        prepare(Path(folder))
    elif command == "verify":
        paths = list(binaries(Path(folder)))
        if not paths:
            raise ValueError("No Mach-O binaries found")
        for binary in paths:
            verify(binary)
        print(f"Verified x86_64 and arm64 slices in {len(paths)} Mach-O binaries")
    else:
        raise ValueError(command)
