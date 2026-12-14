"""Shared PyInstaller configuration for every platform.

The spec files under ``packaging/`` import this module, so the collection of
hidden imports, data files and runtime hooks is written once.

Two things differ per platform and are handled by the caller:

* the **icon** (``.ico`` on Windows, ``.icns`` on macOS, none on Linux), and
* the **name** of the built application.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(os.environ.get("YTDLD_APP_ROOT", Path(__file__).resolve().parent.parent))
SRC = ROOT / "src"
APP_ID = "io.github.wachin.youtube-yt-dlp-downloader"
APP_NAME = "youtube-yt-dlp-downloader"

# The package must be importable before PyInstaller's hooks run: they locate
# the package through sys.path, and a spec file is evaluated before the
# ``pathex`` given to Analysis takes effect. Without this, collect_data_files
# reports "not a package" and the resources are silently dropped.
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

#: The yt-dlp executable bundled next to the application. The packaging
#: scripts download the platform's release asset into this directory before
#: building, so the application works offline on first launch.
BUNDLE_ENGINE_DIR = SRC / "youtube_yt_dlp_downloader" / "resources" / "yt-dlp"


def engine_files() -> list[tuple[str, str]]:
    """``(source, destination)`` pairs for the bundled yt-dlp binary.

    Kept for callers that need the engine on its own; :func:`datas` already
    picks it up through the package's ``resources`` tree.
    """
    if not BUNDLE_ENGINE_DIR.is_dir():
        return []
    result = []
    for entry in sorted(BUNDLE_ENGINE_DIR.iterdir()):
        if entry.is_file():
            result.append(
                (
                    str(entry),
                    "youtube_yt_dlp_downloader/resources/yt-dlp/" + entry.name,
                )
            )
    return result


def datas() -> list[tuple[str, str]]:
    """Data files to embed in the bundle.

    PyInstaller treats every ``datas`` destination as a *directory* and copies
    the source file into it under its own name. The destination must therefore
    be the parent directory of the file, which is what
    ``collect_data_files`` already returns. Naming the file in the
    destination would produce ``yt-dlp/yt-dlp.exe/yt-dlp.exe``.

    The bundled engine is picked up by the same call, because it lives inside
    the package's ``resources`` tree.
    """
    collected = collect_data_files("youtube_yt_dlp_downloader", includes=["resources/**"])
    return [(source, dest.replace("\\", "/")) for source, dest in collected]


def hiddenimports() -> list[str]:
    """Modules PyInstaller cannot discover on its own.

    PyQt6 loads a large part of itself through plugin directories rather than
    imports, so the relevant plugins are declared explicitly.
    """
    imports = [
        "PyQt6.QtSvg",
        "PyQt6.QtPrintSupport",
    ]
    # The Qt SVG image plugin renders the application logo.
    imports += collect_submodules("PyQt6.sip")
    return imports
