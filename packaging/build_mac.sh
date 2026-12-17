#!/bin/bash
# Native by default. CI prepares universal2 dependencies in a disposable venv.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ "$(uname -s)" == Darwin ]] || { echo "Run on macOS." >&2; exit 1; }
arch=$(uname -m)
test "$(python -c 'import platform; print(platform.machine())')" = "$arch"
name="阿缘桌宠"
app="$PWD/dist-mac/$name.app"
mkdir -p _build-mac dist-mac
scratch=$(mktemp -d "$PWD/_build-mac/test.XXXXXXXX")
trap 'rm -rf -- "$scratch"' EXIT
export AYUAN_DATA_DIR="$scratch/profile" QT_QPA_PLATFORM=offscreen
unset GOGAPET_PRIVATE_SKIN GOGAPET_WARDROBE_DIR GOGAPET_BASE_SKIN

targets=(-arch "$arch")
if [[ "${1:-}" == --universal2 ]]; then
  [[ "$arch" == x86_64 ]] || { echo "Universal build requires an Intel build host." >&2; exit 1; }
  python -m venv "$scratch/env"
  source "$scratch/env/bin/activate"
  python -m pip install --only-binary=:all: -r requirements.txt 'pyinstaller>=6.16,<7'
  python packaging/mac_universal.py prepare "$scratch/arm"
  arch=universal2
  targets=(-arch x86_64 -arch arm64)
fi
export AYUAN_MAC_ARCH="$arch"
image="AyuanPet-macOS-$arch.dmg"
echo "Compiling native renderer for $arch"
# Keep the same deployment target on both architectures.
export MACOSX_DEPLOYMENT_TARGET=15.0
xcrun clang++ -std=c++17 "${targets[@]}" -O3 -ffp-contract=off -fvisibility=hidden \
  -dynamiclib -install_name @rpath/libGogaSurface.dylib native/surface.cpp \
  -o _build-mac/libGogaSurface.dylib
python main.py --check
python -m unittest -v tests.test_native_portability tests.test_mac_input \
  tests.test_mac_startup tests.test_mac_skins tests.test_gaze
python -m tests.check_blend

python -m PyInstaller --noconfirm --clean --distpath dist-mac --workpath _build-mac/work packaging/macos.spec
exe="$app/Contents/MacOS/$name"
if [[ "$arch" == universal2 ]]; then
  python packaging/mac_universal.py verify "$app"
else
  lipo "$exe" -verify_arch "$arch"
fi
codesign --verify --deep --strict --all-architectures --verbose=2 "$app"
"$exe" --version
"$exe" --check
"$exe" --selftest
# Drive the packaged native renderer with synthetic 440 px sprites only.
python -m tests.test_mac_skins --fixture "$scratch/portrait"
AYUAN_DATA_DIR="$scratch/portrait" "$exe" --check
AYUAN_DATA_DIR="$scratch/portrait" "$exe" --selftest

mkdir "$scratch/disk"
ditto "$app" "$scratch/disk/$name.app"
ln -s /Applications "$scratch/disk/Applications"
hdiutil create -ov -volname "$name" -srcfolder "$scratch/disk" -fs HFS+ \
  -format UDZO "dist-mac/$image"
hdiutil verify "dist-mac/$image"
(cd dist-mac && shasum -a 256 "$image" | tee "$image.sha256")
