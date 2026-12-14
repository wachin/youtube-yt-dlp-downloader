"""Application icons and the bundled logo.

The logo is a small SVG so it scales cleanly on any display. Every other
toolbar and menu icon is drawn with ``QStyle`` standard pixmaps, which follow
the active platform theme.

Two icon sets exist. The runtime icon is the SVG above, used by the window and
the About box. The *platform* icon (``.ico`` on Windows, ``.icns`` on macOS, the
hicolor PNGs on Linux) is generated from the same SVG by
``packaging/icons.py`` and embedded in the packaged build, so the taskbar, the
desktop and the installer all show the same artwork.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication, QStyle

APP_ICON_NAME = "youtube-yt-dlp-downloader"


def icon_path() -> Path:
    """Absolute path of the bundled application logo (SVG).

    Three layouts are checked, in order:

    * a source checkout, where the file sits next to this module;
    * a PyInstaller one-folder build, where the data files live in an
      ``_internal`` directory next to the executable, under the package name;
    * a PyInstaller one-file build, where everything is unpacked into
      ``sys._MEIPASS``.

    The package name is part of the relative path in the packaged layouts:
    the data is installed at ``_internal/youtube_yt_dlp_downloader/resources``
    because the spec embeds it under the package directory.
    """
    name = f"{APP_ICON_NAME}.svg"
    package_relative = Path("youtube_yt_dlp_downloader") / "resources" / "icons" / name
    plain_relative = Path("resources") / "icons" / name

    roots: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        roots.append(Path(meipass))
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        roots.append(exe_dir / "_internal")
        roots.append(exe_dir)
    roots.append(Path(__file__).resolve().parent.parent)

    for root in roots:
        for candidate in (root / package_relative, root / plain_relative):
            if candidate.is_file():
                return candidate
    # Fall back to the package-relative location, so the caller gets a path
    # that can be reported even when the file is missing.
    return Path(__file__).resolve().parent.parent / plain_relative


def app_icon() -> QIcon:
    """Return the bundled application logo."""
    icon = QIcon(str(icon_path()))
    if icon.isNull():
        # Fall back to a standard pixmap if the SVG plugin is unavailable.
        style = QApplication.style()
        if style is not None:
            icon = style.standardIcon(QStyle.StandardPixmap.SP_ArrowDown)
    return icon


#: Maps a semantic name to the closest standard Qt pixmap.
_STANDARD = {
    "paste": QStyle.StandardPixmap.SP_DialogOpenButton,
    "analyze": QStyle.StandardPixmap.SP_BrowserReload,
    "download": QStyle.StandardPixmap.SP_ArrowDown,
    "cancel": QStyle.StandardPixmap.SP_BrowserStop,
    "folder": QStyle.StandardPixmap.SP_DirOpenIcon,
    "settings": QStyle.StandardPixmap.SP_FileDialogDetailedView,
    "quit": QStyle.StandardPixmap.SP_DialogCloseButton,
    "info": QStyle.StandardPixmap.SP_MessageBoxInformation,
    "warning": QStyle.StandardPixmap.SP_MessageBoxWarning,
    "file": QStyle.StandardPixmap.SP_FileIcon,
    "video": QStyle.StandardPixmap.SP_MediaPlay,
    "audio": QStyle.StandardPixmap.SP_MediaVolume,
    "new": QStyle.StandardPixmap.SP_FileIcon,
    "clear": QStyle.StandardPixmap.SP_DialogResetButton,
    "copy": QStyle.StandardPixmap.SP_FileDialogContentsView,
    "update": QStyle.StandardPixmap.SP_BrowserReload,
}


def theme_icon(name: str) -> QIcon:
    """Return a themed standard icon for a semantic ``name``."""
    style = QApplication.style()
    if style is None:
        return QIcon()
    pixmap = _STANDARD.get(name)
    if pixmap is None:
        return QIcon()
    return style.standardIcon(pixmap)
