#!/bin/bash
# Build for this Mac's native architecture, leaving the user's profile alone.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ "$(uname -s)" == Darwin ]] || { echo "Run on macOS." >&2; exit 1; }
arch=$(uname -m)
test "$(python -c 'import platform; print(platform.machine())')" = "$arch"
name="阿缘桌宠"
app="$PWD/dist-mac/$name.app"
image="AyuanPet-macOS-$arch.dmg"
mkdir -p _build-mac dist-mac
scratch=$(mktemp -d "$PWD/_build-mac/test.XXXXXXXX")
trap 'rm -rf -- "$scratch"' EXIT
export AYUAN_DATA_DIR="$scratch/profile" QT_QPA_PLATFORM=offscreen
unset GOGAPET_PRIVATE_SKIN GOGAPET_WARDROBE_DIR GOGAPET_BASE_SKIN

echo "Compiling native renderer for $arch"
# Keep the same deployment target on both GitHub runner images.
export MACOSX_DEPLOYMENT_TARGET=15.0
xcrun clang++ -std=c++17 -arch "$arch" -O3 -ffp-contract=off -fvisibility=hidden \
  -dynamiclib -install_name @rpath/libGogaSurface.dylib native/surface.cpp \
  -o _build-mac/libGogaSurface.dylib
python main.py --check
python -m unittest -v tests.test_native_portability tests.test_mac_input \
  tests.test_mac_startup tests.test_mac_skins tests.test_gaze
python -m tests.check_blend

python -m PyInstaller --noconfirm --clean --distpath dist-mac --workpath _build-mac/work packaging/macos.spec
exe="$app/Contents/MacOS/$name"
lipo "$exe" -verify_arch "$arch"
codesign --verify --deep --strict --verbose=2 "$app"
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
