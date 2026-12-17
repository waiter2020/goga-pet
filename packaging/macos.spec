# -*- mode: python ; coding: utf-8 -*-
import os
from pathlib import Path
import sys

root = Path(SPECPATH).parent
sys.path.insert(0, str(root))
from main import APP_NAME, APP_VERSION
from src.env_check import DAY_CLIPS, NIGHT_CLIPS, SKIN_IDS

# The CI bundle only accepts the six public outfits. No user directory,
# local private export, DLL or configuration can enter via a wildcard.
assets = root / 'assets'
files = [Path('app_icon.ico'), *(Path(tag + '.webp') for tag in NIGHT_CLIPS)]
for skin in SKIN_IDS:
    directory = Path('skins') / skin
    for filename in ('poster.webp', 'meta.json', *(tag + '.webp' for tag in DAY_CLIPS)):
        files.append(directory / filename)
data_files = [(str(assets / rel), str(Path('assets') / rel.parent)) for rel in files]
analysis = Analysis(
    [str(root / 'main.py')], pathex=[str(root)],
    binaries=[(str(root / '_build-mac' / 'libGogaSurface.dylib'), '.')],
    datas=data_files, hiddenimports=['PIL.WebPImagePlugin'],
    excludes=['tkinter', 'cv2', 'scipy', 'matplotlib', 'pandas', 'torch',
              'PyQt6.QtWebEngineCore', 'PyQt6.QtQuick', 'PyQt6.QtMultimedia'],
)
pyz = PYZ(analysis.pure)
exe = EXE(pyz, analysis.scripts, [], name=APP_NAME, exclude_binaries=True,
          console=False, upx=False, target_arch=os.environ.get('AYUAN_MAC_ARCH'))
bundle = COLLECT(exe, analysis.binaries, analysis.datas, name=APP_NAME, upx=False)
app = BUNDLE(
    bundle, name=APP_NAME + '.app', icon=str(root / 'packaging' / 'ayuan.icns'),
    bundle_identifier='com.waiter2020.ayuanpet', version=APP_VERSION,
    info_plist={'CFBundleDisplayName': APP_NAME, 'CFBundleShortVersionString': APP_VERSION,
                'CFBundleVersion': APP_VERSION, 'LSUIElement': True,
                'LSMinimumSystemVersion': os.environ.get('MACOSX_DEPLOYMENT_TARGET', '15.0'),
                'NSHighResolutionCapable': True},
)
