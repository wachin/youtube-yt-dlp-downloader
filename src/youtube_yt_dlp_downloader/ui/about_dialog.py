"""About dialog: logo, description, credits, technology and license."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
)

from .. import (
    __app_name__,
    __author__,
    __author_email__,
    __copyright_year__,
    __description__,
    __license__,
    __project_url__,
    __version__,
)
from ..services.engine import EngineManager
from ..services.settings_service import SettingsService
from ..services.ytdlp_service import ffmpeg_available, ffmpeg_version
from ..utils.icons import app_icon
from ..utils.paths import engine_path

#: Libraries the application is built on, shown in the About dialog.
TECHNOLOGY: tuple[tuple[str, str], ...] = (
    ("Python 3.9+", "programming language"),
    ("PyQt6 (Qt 6)", "graphical user interface"),
    ("yt-dlp", "download engine, driven as a subprocess"),
    ("ffmpeg", "optional; merging streams and audio extraction"),
    ("GitHub Releases API", "engine download, verification and updates"),
    ("SHA-256", "verification of the downloaded engine"),
)


class AboutDialog(QDialog):
    """Credits, description and technology used by the program."""

    def __init__(self, settings: SettingsService, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"About {__app_name__}")
        self.setMinimumWidth(640)
        self.setWindowIcon(app_icon())

        root = QVBoxLayout(self)

        # -- logo on the left, text on the right -----------------------
        header = QHBoxLayout()
        header.setSpacing(18)

        logo = QLabel(self)
        logo.setFixedSize(96, 96)
        logo.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        logo.setContentsMargins(4, 4, 4, 4)
        pixmap = app_icon().pixmap(96, 96)
        logo.setPixmap(pixmap)
        header.addWidget(logo, 0, Qt.AlignmentFlag.AlignTop)

        text_col = QVBoxLayout()
        text_col.setSpacing(4)

        name_label = QLabel(f"<b>{__app_name__}</b>", self)
        name_label.setStyleSheet("font-size: 15pt;")
        name_label.setWordWrap(True)
        version_label = QLabel(f"Version {__version__}", self)
        version_label.setStyleSheet("color: gray;")
        description_label = QLabel(__description__, self)
        description_label.setWordWrap(True)

        text_col.addWidget(name_label)
        text_col.addWidget(version_label)
        text_col.addWidget(description_label)
        text_col.addStretch(1)
        header.addLayout(text_col, 1)
        root.addLayout(header)

        root.addWidget(self._separator())

        # -- credits ---------------------------------------------------
        credits = QLabel(
            f"<b>Author:</b> {__author__}<br>"
            f'<b>Email:</b> <a href="mailto:{__author_email__}">{__author_email__}</a><br>'
            f'<b>Project:</b> <a href="{__project_url__}">{__project_url__}</a>',
            self,
        )
        credits.setWordWrap(True)
        credits.setOpenExternalLinks(True)
        credits.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextBrowserInteraction
        )
        root.addWidget(credits)

        root.addWidget(self._separator())

        # -- technology -------------------------------------------------
        tech_title = QLabel("<b>Technology used</b>", self)
        root.addWidget(tech_title)

        rows: list[str] = []
        for name, purpose in TECHNOLOGY:
            rows.append(f"<tr><td style='padding-right:14px;'>{name}</td>"
                        f"<td style='color:gray;'>{purpose}</td></tr>")
        tech_label = QLabel(f"<table cellspacing='2'>{''.join(rows)}</table>", self)
        tech_label.setTextFormat(Qt.TextFormat.RichText)
        tech_label.setWordWrap(True)
        root.addWidget(tech_label)

        root.addWidget(self._separator())

        # -- runtime state and license ---------------------------------
        status = EngineManager(settings.engine_path()).status()
        if status.available:
            engine_text = f"yt-dlp {status.version} ({status.source})"
        else:
            engine_text = "not installed"
        ffmpeg_text = (
            f"ffmpeg {ffmpeg_version() or ''}".strip() if ffmpeg_available() else "not found"
        )
        runtime = QLabel(
            f"<b>Engine:</b> {engine_text}<br>"
            f"<b>ffmpeg:</b> {ffmpeg_text}<br>"
            f"<b>Engine location:</b> {engine_path()}",
            self,
        )
        runtime.setWordWrap(True)
        runtime.setStyleSheet("color: gray;")
        root.addWidget(runtime)

        license_label = QLabel(
            f"Licensed under the <b>{__license__}</b> license.<br>"
            f"Copyright © {__copyright_year__} {__author__}.",
            self,
        )
        license_label.setWordWrap(True)
        root.addWidget(license_label)

        disclaimer = QLabel(
            "This program uses <b>yt-dlp</b>, a separate open-source project, to "
            "communicate with YouTube. It is not affiliated with YouTube or Google.",
            self,
        )
        disclaimer.setWordWrap(True)
        disclaimer.setStyleSheet("color: gray;")
        root.addWidget(disclaimer)

        # -- buttons ----------------------------------------------------
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, parent=self)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        root.addWidget(buttons)

    def _separator(self) -> QFrame:
        line = QFrame(self)
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFrameShadow(QFrame.Shadow.Sunken)
        return line
