# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for macOS.

Produces a .app bundle. The icon file is the .icns generated from the master
SVG by packaging/icons.py, so the Finder icon matches the window icon.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(SPECPATH).resolve().parent))

from spec_common import APP_NAME, ROOT, datas, hiddenimports  # noqa: E402

ICON = ROOT / "assets" / "app-icon" / f"{APP_NAME}.icns"

block_cipher = None

a = Analysis(
    [str(ROOT / "run.py")],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=datas(),
    hiddenimports=hiddenimports(),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "numpy", "PyQt5", "PySide6"],
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(ICON) if ICON.is_file() else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name=APP_NAME,
)

app = BUNDLE(
    coll,
    name=f"{APP_NAME}.app",
    icon=str(ICON) if ICON.is_file() else None,
    bundle_identifier="io.github.wachin.youtube-yt-dlp-downloader",
    info_plist={
        "CFBundleName": "YouTube yt-dlp Downloader",
        "CFBundleDisplayName": "YouTube yt-dlp Downloader",
        "CFBundleVersion": os.environ.get("YTDLD_VERSION", "0.1.0"),
        "CFBundleShortVersionString": os.environ.get("YTDLD_VERSION", "0.1.0"),
        "LSMinimumSystemVersion": "11.0",
        "NSHighResolutionCapable": True,
    },
)
