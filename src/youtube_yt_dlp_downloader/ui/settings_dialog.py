"""Settings dialog: output, engine, YouTube access and general behaviour."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..services.engine import GITHUB_RELEASES_PAGE, EngineManager
from ..services.settings_service import PRESET_TEMPLATES, SettingsService
from ..services.ytdlp_service import BROWSERS, ffmpeg_available, ffmpeg_version
from ..utils.icons import theme_icon
from ..utils.paths import engine_path


class SettingsDialog(QDialog):
    """Edit the persistent settings; changes are written on accept."""

    def __init__(self, settings: SettingsService, parent=None) -> None:
        super().__init__(parent)
        self._settings = settings
        self.setWindowTitle("Settings")
        self.setMinimumWidth(600)

        layout = QVBoxLayout(self)
        tabs = QTabWidget(self)
        tabs.addTab(self._build_output_tab(), "Output")
        tabs.addTab(self._build_engine_tab(), "yt-dlp engine")
        tabs.addTab(self._build_youtube_tab(), "YouTube")
        tabs.addTab(self._build_general_tab(), "General")
        layout.addWidget(tabs)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            parent=self,
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._load()

    # -- tabs --------------------------------------------------------------
    def _build_output_tab(self) -> QWidget:
        page = QWidget(self)
        layout = QVBoxLayout(page)

        form = QFormLayout()
        dir_row = QHBoxLayout()
        self._dir_edit = QLineEdit(page)
        dir_row.addWidget(self._dir_edit, 1)
        browse = QPushButton("Browse…", page)
        browse.setIcon(theme_icon("folder"))
        browse.clicked.connect(self._browse_dir)
        dir_row.addWidget(browse)
        form.addRow("Default folder:", dir_row)

        self._template_combo = QComboBox(page)
        self._template_combo.setEditable(True)
        for label, template in PRESET_TEMPLATES.items():
            self._template_combo.addItem(f"{label}  →  {template}", template)
        form.addRow("File name template:", self._template_combo)

        hint = QLabel(
            "yt-dlp placeholders work, e.g. %(title)s, %(id)s, %(ext)s, "
            "%(uploader)s, %(upload_date)s.",
            page,
        )
        hint.setWordWrap(True)
        hint.setStyleSheet("color: gray;")
        form.addRow("", hint)
        layout.addLayout(form)

        self._embed_metadata = QCheckBox("Embed metadata (title, channel, date)", page)
        self._embed_thumbnail = QCheckBox("Embed thumbnail as cover art", page)
        self._write_subtitles = QCheckBox("Also download subtitles (English)", page)
        self._sponsorblock = QCheckBox("Remove sponsor segments (SponsorBlock)", page)
        for box in (
            self._embed_metadata,
            self._embed_thumbnail,
            self._write_subtitles,
            self._sponsorblock,
        ):
            layout.addWidget(box)
        layout.addStretch(1)
        return page

    def _build_engine_tab(self) -> QWidget:
        page = QWidget(self)
        layout = QVBoxLayout(page)

        info_box = QGroupBox("Current engine", page)
        info_layout = QVBoxLayout(info_box)
        self._engine_status = QLabel(page)
        self._engine_status.setWordWrap(True)
        self._engine_status.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        info_layout.addWidget(self._engine_status)
        self._engine_path = QLabel(page)
        self._engine_path.setWordWrap(True)
        self._engine_path.setStyleSheet("color: gray;")
        self._engine_path.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        info_layout.addWidget(self._engine_path)
        layout.addWidget(info_box)

        custom_box = QGroupBox("Use a different yt-dlp.exe (optional)", page)
        custom_layout = QVBoxLayout(custom_box)
        row = QHBoxLayout()
        self._custom_edit = QLineEdit(custom_box)
        self._custom_edit.setPlaceholderText("Leave empty to use the bundled engine")
        row.addWidget(self._custom_edit, 1)
        browse = QPushButton("Browse…", custom_box)
        browse.setIcon(theme_icon("file"))
        browse.clicked.connect(self._browse_engine)
        row.addWidget(browse)
        clear = QPushButton("Use bundled", custom_box)
        clear.clicked.connect(lambda: self._custom_edit.clear())
        row.addWidget(clear)
        custom_layout.addLayout(row)
        layout.addWidget(custom_box)

        self._auto_update = QCheckBox(
            "Check for a newer yt-dlp when the application starts", page
        )
        layout.addWidget(self._auto_update)

        note = QLabel(
            f"The engine is downloaded from the official releases page:\n{GITHUB_RELEASES_PAGE}",
            page,
        )
        note.setWordWrap(True)
        note.setStyleSheet("color: gray;")
        layout.addWidget(note)
        layout.addStretch(1)
        return page

    def _build_youtube_tab(self) -> QWidget:
        page = QWidget(self)
        layout = QVBoxLayout(page)

        form = QFormLayout()
        self._browser_combo = QComboBox(page)
        self._browser_combo.addItem("Do not use cookies", "")
        for key in BROWSERS:
            self._browser_combo.addItem(key.capitalize(), key)
        form.addRow("Cookies from browser:", self._browser_combo)

        cookie_row = QHBoxLayout()
        self._cookie_file_edit = QLineEdit(page)
        self._cookie_file_edit.setPlaceholderText("Optional cookies.txt (Netscape format)")
        cookie_row.addWidget(self._cookie_file_edit, 1)
        cookie_browse = QPushButton("Browse…", page)
        cookie_browse.setIcon(theme_icon("file"))
        cookie_browse.clicked.connect(self._browse_cookies)
        cookie_row.addWidget(cookie_browse)
        form.addRow("Cookies file:", cookie_row)
        layout.addLayout(form)

        explain = QLabel(
            "Cookies let yt-dlp access private, age-restricted or members-only "
            "videos, and usually help when YouTube asks you to “confirm you're "
            "not a bot”.\n\n"
            "For “cookies from browser”, close the browser first: Chrome and "
            "Edge lock their cookie database while running, which makes the "
            "read fail on Windows.",
            page,
        )
        explain.setWordWrap(True)
        explain.setStyleSheet("color: gray;")
        layout.addWidget(explain)
        layout.addStretch(1)
        return page

    def _build_general_tab(self) -> QWidget:
        page = QWidget(self)
        layout = QVBoxLayout(page)

        self._auto_analyze = QCheckBox(
            "Analyze automatically when a YouTube URL is pasted", page
        )
        self._notify = QCheckBox("Show a notification when a download finishes", page)
        self._open_folder = QCheckBox("Open the folder when a download finishes", page)
        self._history = QCheckBox("Keep a local history of downloads", page)
        for box in (self._auto_analyze, self._notify, self._open_folder, self._history):
            layout.addWidget(box)

        layout.addSpacing(8)
        ffmpeg_box = QGroupBox("ffmpeg", page)
        ffmpeg_layout = QVBoxLayout(ffmpeg_box)
        self._ffmpeg_label = QLabel(ffmpeg_box)
        self._ffmpeg_label.setWordWrap(True)
        ffmpeg_layout.addWidget(self._ffmpeg_label)
        layout.addWidget(ffmpeg_box)
        layout.addStretch(1)
        return page

    # -- load / save -------------------------------------------------------
    def _load(self) -> None:
        settings = self._settings
        self._dir_edit.setText(settings.output_dir())
        template = settings.output_template()
        index = self._template_combo.findData(template)
        if index >= 0:
            self._template_combo.setCurrentIndex(index)
        else:
            self._template_combo.setEditText(template)
        self._embed_metadata.setChecked(settings.embed_metadata())
        self._embed_thumbnail.setChecked(settings.embed_thumbnail())
        self._write_subtitles.setChecked(settings.write_subtitles())
        self._sponsorblock.setChecked(settings.use_sponsorblock())

        self._custom_edit.setText(settings.engine_path())
        self._auto_update.setChecked(settings.auto_update_engine())
        self._refresh_engine_status()

        browser = settings.cookies_browser()
        idx = self._browser_combo.findData(browser)
        self._browser_combo.setCurrentIndex(max(idx, 0))
        self._cookie_file_edit.setText(settings.cookies_file())

        self._auto_analyze.setChecked(settings.auto_analyze_after_paste())
        self._notify.setChecked(settings.notify_on_finish())
        self._open_folder.setChecked(settings.open_folder_when_done())
        self._history.setChecked(settings.history_enabled())

        if ffmpeg_available():
            self._ffmpeg_label.setText(
                f"ffmpeg {ffmpeg_version() or ''} found — needed for merging "
                "high-quality video with audio and for audio extraction."
            )
        else:
            self._ffmpeg_label.setText(
                "ffmpeg was not found on PATH. Downloads of a single stream still "
                "work, but the best quality (separate video + audio) and audio "
                "extraction (MP3/M4A) need ffmpeg. Install it and add its bin "
                "folder to PATH."
            )

    def _refresh_engine_status(self) -> None:
        engine = EngineManager(self._custom_edit.text())
        status = engine.status()
        if status.available:
            self._engine_status.setText(f"Installed: yt-dlp {status.version}")
        else:
            self._engine_status.setText("No working yt-dlp engine found.")
        self._engine_path.setText(f"Expected location: {engine_path()}")

    def _save(self) -> None:
        settings = self._settings
        settings.set_output_dir(self._dir_edit.text().strip())
        template = (
            self._template_combo.currentData() or self._template_combo.currentText().strip()
        )
        settings.set_output_template(str(template))
        settings.set_embed_metadata(self._embed_metadata.isChecked())
        settings.set_embed_thumbnail(self._embed_thumbnail.isChecked())
        settings.set_write_subtitles(self._write_subtitles.isChecked())
        settings.set_use_sponsorblock(self._sponsorblock.isChecked())

        settings.set_engine_path(self._custom_edit.text().strip())
        settings.set_auto_update_engine(self._auto_update.isChecked())

        settings.set_cookies_browser(self._browser_combo.currentData() or "")
        settings.set_cookies_file(self._cookie_file_edit.text().strip())

        settings.set_auto_analyze_after_paste(self._auto_analyze.isChecked())
        settings.set_notify_on_finish(self._notify.isChecked())
        settings.set_open_folder_when_done(self._open_folder.isChecked())
        settings.set_history_enabled(self._history.isChecked())
        settings.sync()
        self.accept()

    # -- browsing ----------------------------------------------------------
    def _browse_dir(self) -> None:
        path = QFileDialog.getExistingDirectory(
            self, "Select destination folder", self._dir_edit.text() or str(Path.home())
        )
        if path:
            self._dir_edit.setText(path)

    def _browse_engine(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select yt-dlp.exe", self._custom_edit.text() or "", "Executable (*.exe)"
        )
        if path:
            self._custom_edit.setText(path)
            self._refresh_engine_status()

    def _browse_cookies(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select cookies.txt", self._cookie_file_edit.text() or "", "Text (*.txt)"
        )
        if path:
            self._cookie_file_edit.setText(path)
