"""Application icons and the bundled logo.

The logo is a small SVG so it scales cleanly on any Windows display. Windows
icon themes do not exist, so every toolbar and menu icon is drawn here with
``QStyle`` standard pixmaps, which follow the active Windows theme.
"""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication, QStyle

APP_ICON_NAME = "youtube-yt-dlp-downloader"


def icon_path() -> Path:
    """Absolute path of the bundled application logo (SVG)."""
    return (
        Path(__file__).resolve().parent.parent
        / "resources"
        / "icons"
        / f"{APP_ICON_NAME}.svg"
    )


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
