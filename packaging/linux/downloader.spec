# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Linux (onedir, bundled yt-dlp).

The resulting directory is installed under /usr/lib by package.sh; the FHS
launcher in /usr/bin execs the binary inside it. A one-folder build is used
rather than one-file so the yt-dlp binary can be executed directly without
being extracted on every run.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(SPECPATH).resolve().parent))

from spec_common import APP_NAME, ROOT, datas, hiddenimports  # noqa: E402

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
    icon=None,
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
