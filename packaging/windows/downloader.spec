# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Windows.

Produces a one-folder build (``onedir``) rather than a one-file build. A GUI
application that launches a subprocess engine and writes logs benefits from a
folder layout: startup is faster, antivirus scans a normal directory tree
instead of a self-extracting archive, and the MSI can install the files
directly instead of unpacking an archive on first run.

The ``yt-dlp.exe`` bundled by ``packaging/windows/package.ps1`` is embedded as
a data file, so the installed application works offline on first launch.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(SPECPATH).resolve().parent))

from spec_common import APP_ID, APP_NAME, ROOT, datas, hiddenimports  # noqa: E402

ICON = ROOT / "assets" / "app-icon" / f"{APP_NAME}.ico"

#: Read the version from the package so there is exactly one source of truth.
VERSION = os.environ.get("YTDLD_VERSION", "0.1.0")
VERSION_TUPLE = tuple(int(part) for part in VERSION.split(".")[:3]) + (0,) * (3 - len(VERSION.split(".")[:3]))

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
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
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
    console=False,  # a GUI application: no console window
    disable_windowed_traceback=False,
    icon=str(ICON) if ICON.is_file() else None,
    version=str(ROOT / "packaging" / "windows" / "version_info.txt"),
    uac_admin=False,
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
