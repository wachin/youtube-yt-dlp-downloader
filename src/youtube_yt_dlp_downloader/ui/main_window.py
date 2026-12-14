"""Main application window."""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer, QUrl
from PyQt6.QtGui import QAction, QDesktopServices, QKeySequence, QPixmap
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .. import __app_name__, __version__
from ..models.media import (
    AUDIO_PRESETS,
    VIDEO_PRESETS,
    MediaKind,
    QualityPreset,
    VideoInfo,
    preset_by_key,
)
from ..services.engine import GITHUB_RELEASES_PAGE, EngineManager
from ..services.settings_service import PRESET_TEMPLATES, SettingsService
from ..services.ytdlp_service import is_youtube_url
from ..utils.formatting import human_size
from ..utils.icons import app_icon, theme_icon
from ..utils.logging import get_logger
from ..utils.paths import default_download_dir, engine_path
from ..workers.download_worker import DownloadWorker
from ..workers.video_info_worker import EngineUpdateWorker, VideoInfoWorker
from .settings_dialog import SettingsDialog

log = get_logger()


class MainWindow(QMainWindow):
    """Paste a URL, analyze it, choose a quality and download."""

    def __init__(self, settings: SettingsService, parent=None) -> None:
        super().__init__(parent)
        self._settings = settings
        self._video: VideoInfo | None = None
        self._worker = None
        self._engine_worker = None
        self._update_timer = QTimer(self)
        self._update_timer.setSingleShot(True)
        self._update_timer.setInterval(2500)
        self._update_timer.timeout.connect(lambda: self._check_engine_update(interactive=False))
        self._update_check_queued = False
        self._thumbnail_reply: QNetworkReply | None = None
        self._download_running = False

        self.setWindowTitle(__app_name__)
        self.setWindowIcon(app_icon())
        self.resize(900, 680)

        self._network = QNetworkAccessManager(self)
        self._network.finished.connect(self._on_thumbnail_loaded)

        self._build_ui()
        self._build_menus()
        self._build_shortcuts()
        self.setAcceptDrops(True)
        self._restore_window_state()
        self._apply_settings_to_ui()
        self._update_state()
        self._refresh_engine_status()
        self._check_environment()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        central = QWidget(self)
        root = QVBoxLayout(central)

        # -- URL row ---------------------------------------------------
        url_row = QHBoxLayout()
        url_row.addWidget(QLabel("URL:", central))
        self._url_edit = QLineEdit(central)
        self._url_edit.setClearButtonEnabled(True)
        self._url_edit.setPlaceholderText(
            "https://www.youtube.com/watch?v=…  or  https://youtu.be/…"
        )
        self._url_edit.returnPressed.connect(self._analyze)
        url_row.addWidget(self._url_edit, 1)

        self._paste_btn = QPushButton("Paste URL", central)
        self._paste_btn.setIcon(theme_icon("paste"))
        self._paste_btn.clicked.connect(self._paste_url)
        url_row.addWidget(self._paste_btn)

        self._analyze_btn = QPushButton("Analyze", central)
        self._analyze_btn.setIcon(theme_icon("analyze"))
        self._analyze_btn.setDefault(True)
        self._analyze_btn.clicked.connect(self._analyze)
        url_row.addWidget(self._analyze_btn)
        root.addLayout(url_row)

        # -- video info ------------------------------------------------
        info_row = QHBoxLayout()
        self._thumb_label = QLabel(central)
        self._thumb_label.setFixedSize(176, 99)
        self._thumb_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._thumb_label.setStyleSheet(
            "background: rgba(128,128,128,0.15); border-radius: 6px; color: gray;"
        )
        self._thumb_label.setText("No image")
        info_row.addWidget(self._thumb_label)

        info_col = QVBoxLayout()
        self._title_label = QLabel("No video analyzed yet.", central)
        self._title_label.setWordWrap(True)
        self._title_label.setStyleSheet("font-size: 14pt; font-weight: bold;")
        self._title_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self._channel_label = QLabel("", central)
        self._meta_label = QLabel("", central)
        self._meta_label.setStyleSheet("color: gray;")
        self._meta_label.setWordWrap(True)
        info_col.addWidget(self._title_label)
        info_col.addWidget(self._channel_label)
        info_col.addWidget(self._meta_label)
        info_col.addStretch(1)
        info_row.addLayout(info_col, 1)
        root.addLayout(info_row)

        # -- options ---------------------------------------------------
        self._options_box = QGroupBox("Download options", central)
        opt = QVBoxLayout(self._options_box)

        row1 = QHBoxLayout()
        row1.addWidget(QLabel("Quality:", self._options_box))
        self._quality_combo = QComboBox(self._options_box)
        self._quality_combo.setMinimumWidth(320)
        self._quality_combo.currentIndexChanged.connect(self._on_quality_changed)
        row1.addWidget(self._quality_combo, 1)
        self._quality_note = QLabel("", self._options_box)
        self._quality_note.setStyleSheet("color: gray;")
        self._quality_note.setWordWrap(True)
        row1.addWidget(self._quality_note, 2)
        opt.addLayout(row1)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Save to:", self._options_box))
        self._dir_edit = QLineEdit(self._options_box)
        row2.addWidget(self._dir_edit, 1)
        self._browse_btn = QPushButton("Browse…", self._options_box)
        self._browse_btn.setIcon(theme_icon("folder"))
        self._browse_btn.clicked.connect(self._browse_output_dir)
        row2.addWidget(self._browse_btn)
        self._open_folder_btn = QPushButton("Open", self._options_box)
        self._open_folder_btn.clicked.connect(self._open_output_folder)
        row2.addWidget(self._open_folder_btn)
        opt.addLayout(row2)

        row3 = QHBoxLayout()
        row3.addWidget(QLabel("File name:", self._options_box))
        self._template_combo = QComboBox(self._options_box)
        self._template_combo.setEditable(True)
        for label, template in PRESET_TEMPLATES.items():
            self._template_combo.addItem(f"{label}  →  {template}", template)
        row3.addWidget(self._template_combo, 1)
        opt.addLayout(row3)
        root.addWidget(self._options_box)

        # -- progress + actions ----------------------------------------
        action_row = QHBoxLayout()
        self._status_label = QLabel("Ready.", central)
        self._status_label.setStyleSheet("color: gray;")
        action_row.addWidget(self._status_label, 1)

        self._cancel_btn = QPushButton("Cancel", central)
        self._cancel_btn.setIcon(theme_icon("cancel"))
        self._cancel_btn.clicked.connect(self._cancel_download)
        self._cancel_btn.setEnabled(False)
        action_row.addWidget(self._cancel_btn)

        self._download_btn = QPushButton("Download", central)
        self._download_btn.setIcon(theme_icon("download"))
        self._download_btn.clicked.connect(self._download)
        action_row.addWidget(self._download_btn)
        root.addLayout(action_row)

        self._progress = QProgressBar(central)
        self._progress.setVisible(False)
        self._progress.setTextVisible(True)
        root.addWidget(self._progress)

        # -- log -------------------------------------------------------
        log_header = QHBoxLayout()
        self._log_toggle = QToolButton(central)
        self._log_toggle.setText("Details / Log")
        self._log_toggle.setCheckable(True)
        self._log_toggle.setChecked(False)
        self._log_toggle.toggled.connect(self._toggle_log)
        self._copy_log_btn = QPushButton("Copy log", central)
        self._copy_log_btn.setIcon(theme_icon("copy"))
        self._copy_log_btn.clicked.connect(self._copy_log)
        self._clear_log_btn = QPushButton("Clear log", central)
        self._clear_log_btn.setIcon(theme_icon("clear"))
        self._clear_log_btn.clicked.connect(lambda: self._log_edit.clear())
        log_header.addWidget(self._log_toggle)
        log_header.addWidget(self._copy_log_btn)
        log_header.addWidget(self._clear_log_btn)
        log_header.addStretch(1)
        root.addLayout(log_header)

        self._log_edit = QPlainTextEdit(central)
        self._log_edit.setReadOnly(True)
        self._log_edit.setMaximumBlockCount(4000)
        self._log_edit.setVisible(False)
        root.addWidget(self._log_edit, 1)

        self.setCentralWidget(central)

    def _build_menus(self) -> None:
        menu_bar = self.menuBar()

        file_menu = menu_bar.addMenu("&File")
        new_action = QAction("&New URL", self)
        new_action.setShortcut(QKeySequence("Ctrl+N"))
        new_action.triggered.connect(self._new_url)
        file_menu.addAction(new_action)
        open_action = QAction("Open &downloads folder", self)
        open_action.triggered.connect(self._open_output_folder)
        file_menu.addAction(open_action)
        file_menu.addSeparator()
        quit_action = QAction("&Quit", self)
        quit_action.setShortcut(QKeySequence("Ctrl+Q"))
        quit_action.triggered.connect(self.close)
        file_menu.addAction(quit_action)

        tools_menu = menu_bar.addMenu("&Tools")
        settings_action = QAction("&Settings…", self)
        settings_action.setShortcut(QKeySequence("Ctrl+,"))
        settings_action.triggered.connect(self._show_settings)
        tools_menu.addAction(settings_action)
        tools_menu.addSeparator()
        install_action = QAction("&Install / update yt-dlp", self)
        install_action.triggered.connect(lambda: self._install_engine(interactive=True))
        tools_menu.addAction(install_action)
        check_action = QAction("&Check for yt-dlp update", self)
        check_action.triggered.connect(lambda: self._check_engine_update(interactive=True))
        tools_menu.addAction(check_action)
        self._engine_status_action = QAction("Engine: unknown", self)
        self._engine_status_action.setEnabled(False)
        tools_menu.addAction(self._engine_status_action)

        help_menu = menu_bar.addMenu("&Help")
        help_action = QAction("&How to use", self)
        help_action.setShortcut(QKeySequence("F1"))
        help_action.triggered.connect(self._show_help)
        help_menu.addAction(help_action)
        releases_action = QAction("yt-dlp &releases page", self)
        releases_action.triggered.connect(
            lambda: QDesktopServices.openUrl(QUrl(GITHUB_RELEASES_PAGE))
        )
        help_menu.addAction(releases_action)
        about_action = QAction("&About", self)
        about_action.triggered.connect(self._show_about)
        help_menu.addAction(about_action)

    def _build_shortcuts(self) -> None:
        focus_url = QAction(self)
        focus_url.setShortcut(QKeySequence("Ctrl+L"))
        focus_url.triggered.connect(lambda: self._url_edit.setFocus())
        self.addAction(focus_url)

        download = QAction(self)
        download.setShortcut(QKeySequence("Ctrl+D"))
        download.triggered.connect(self._download)
        self.addAction(download)

    # ------------------------------------------------------------------
    # Settings / quality list
    # ------------------------------------------------------------------
    def _apply_settings_to_ui(self) -> None:
        settings = self._settings
        self._dir_edit.setText(settings.output_dir())
        self._rebuild_quality_combo(settings.quality())

        template = settings.output_template()
        index = self._template_combo.findData(template)
        if index >= 0:
            self._template_combo.setCurrentIndex(index)
        else:
            self._template_combo.setEditText(template)

    def _rebuild_quality_combo(self, selected_key: str) -> None:
        """Fill the quality list, hiding resolutions the video cannot offer.

        Offering "2160p" for a 240p video only produces a confusing fallback,
        so the list is trimmed to the video's real maximum height. Before a
        video is analyzed every preset is shown.
        """
        combo = self._quality_combo
        combo.blockSignals(True)
        combo.clear()

        max_height = self._video.max_height if self._video else None
        combo.addItem("── Video ──", None)
        for preset in VIDEO_PRESETS:
            if self._is_offered(preset, max_height):
                combo.addItem(preset.label, preset.key)
        combo.addItem("── Audio only ──", None)
        for preset in AUDIO_PRESETS:
            combo.addItem(preset.label, preset.key)

        index = combo.findData(selected_key)
        if index < 0:
            # First real entry after the video header.
            index = combo.findData(VIDEO_PRESETS[0].key)
        combo.setCurrentIndex(max(index, 0))
        combo.blockSignals(False)
        self._on_quality_changed()

    @staticmethod
    def _is_offered(preset: QualityPreset, max_height: int | None) -> bool:
        """True when a resolution preset is worth showing for this video."""
        if max_height is None:
            return True
        if preset.key in ("best", "mp4"):
            return True
        digits = "".join(ch for ch in preset.key if ch.isdigit())
        if not digits:
            return True
        # Keep the preset when the video reaches it, plus one step below so a
        # user who wants a smaller file still has a choice.
        return max_height >= int(digits) or int(digits) <= 720

    def _current_preset(self) -> QualityPreset:
        key = self._quality_combo.currentData()
        return preset_by_key(key or VIDEO_PRESETS[0].key)

    def _on_quality_changed(self, *_args) -> None:
        preset = self._current_preset()
        note = preset.note
        if preset.kind is MediaKind.AUDIO and not note:
            note = "Needs ffmpeg."
        self._quality_note.setText(note)

    # ------------------------------------------------------------------
    # Engine status and updates
    # ------------------------------------------------------------------
    def _refresh_engine_status(self) -> None:
        status = EngineManager(self._settings.engine_path()).status()
        if status.available:
            self.statusBar().showMessage(f"Ready — {status.summary}")
            self._engine_status_action.setText(f"Engine: {status.summary}")
        else:
            self.statusBar().showMessage("yt-dlp engine not installed yet.")
            self._engine_status_action.setText("Engine: not installed")

    def _check_environment(self) -> None:
        """Warn once at startup when no engine is available."""
        if EngineManager(self._settings.engine_path()).resolve() is None:
            self._append_log("yt-dlp engine not found.")
            answer = QMessageBox.question(
                self,
                "yt-dlp not installed",
                "This application needs the yt-dlp engine, which is not installed "
                "yet.\n\n"
                "It can download the official Windows build (about 24 MB) from "
                "GitHub now. Do you want to do that?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if answer == QMessageBox.StandardButton.Yes:
                self._install_engine(interactive=True)

    def _check_engine_update(self, interactive: bool = False) -> None:
        """Tell the user whether a newer yt-dlp exists (read-only check)."""
        if self._engine_worker is not None and self._engine_worker.isRunning():
            return
        engine = EngineManager(self._settings.engine_path())
        if engine.resolve() is None:
            return
        if interactive:
            self.statusBar().showMessage("Checking for yt-dlp updates…")
        try:
            available, latest = engine.check_update()
        except Exception as exc:  # noqa: BLE001 - never break the UI
            log.warning("Update check failed: %s", exc)
            if interactive:
                QMessageBox.warning(
                    self, "Update check", "Could not check for yt-dlp updates."
                )
            return

        current = engine.status().version or "unknown"
        if available:
            self._append_log(f"A newer yt-dlp is available: {latest} (you have {current}).")
            if interactive:
                answer = QMessageBox.question(
                    self,
                    "yt-dlp update available",
                    f"A newer yt-dlp is available: {latest} (you have {current}).\n\n"
                    "Update it now?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.Yes,
                )
                if answer == QMessageBox.StandardButton.Yes:
                    self._install_engine(interactive=True)
            else:
                self.statusBar().showMessage(
                    f"yt-dlp {latest} is available (you have {current}). "
                    "Tools → Install / update yt-dlp."
                )
        elif interactive:
            QMessageBox.information(
                self, "yt-dlp up to date", f"yt-dlp is up to date (version {current})."
            )

    def _install_engine(self, interactive: bool = False) -> None:
        if self._engine_worker is not None and self._engine_worker.isRunning():
            return
        worker = EngineUpdateWorker(self._settings, self)
        self._engine_worker = worker
        worker.log.connect(self._append_log)
        worker.progress.connect(self._on_engine_progress)
        worker.done.connect(self._on_engine_ready)
        worker.failed.connect(self._on_engine_failed)
        worker.finished.connect(lambda: self._on_engine_worker_finished(worker))
        self._progress.setVisible(True)
        self._progress.setRange(0, 100)
        self._progress.setValue(0)
        self._status_label.setText("Preparing yt-dlp…")
        worker.start()

    def _on_engine_progress(self, message: str, fraction) -> None:
        self._status_label.setText(message)
        if fraction is None:
            self._progress.setRange(0, 0)
        else:
            self._progress.setRange(0, 100)
            self._progress.setValue(int(float(fraction) * 100))

    def _on_engine_ready(self, version: str) -> None:
        self._append_log(f"yt-dlp {version} ready.")
        self._refresh_engine_status()
        self._update_state()

    def _on_engine_failed(self, message: str) -> None:
        self._append_log(f"Engine error: {message}")
        QMessageBox.warning(
            self,
            "yt-dlp install failed",
            f"{message}\n\nYou can also download yt-dlp.exe manually from:\n"
            f"{GITHUB_RELEASES_PAGE}\n\nand select it in Settings → yt-dlp engine.",
        )

    def _on_engine_worker_finished(self, worker) -> None:
        if self._engine_worker is worker:
            self._engine_worker = None
        self._progress.setVisible(False)
        self._update_state()

    # ------------------------------------------------------------------
    # Analysis
    # ------------------------------------------------------------------
    def _analyze(self) -> None:
        url = self._url_edit.text().strip()
        if not url:
            self._status_label.setText("Enter a YouTube URL first.")
            return
        if self._worker is not None and self._worker.isRunning():
            return

        self._video = None
        self._thumb_label.setPixmap(QPixmap())
        self._thumb_label.setText("Loading…")
        self._title_label.setText("Analyzing…")
        self._channel_label.setText("")
        self._meta_label.setText("")

        worker = VideoInfoWorker(url, self._settings, self)
        self._start_worker(worker)
        worker.info_ready.connect(self._on_info_ready)
        self._set_busy(True, "Analyzing video…")
        worker.start()

    def _on_info_ready(self, info: VideoInfo) -> None:
        self._video = info
        self._title_label.setText(info.title)
        self._channel_label.setText(info.channel)

        meta: list[str] = []
        if info.formatted_duration:
            meta.append(info.formatted_duration)
        if info.formatted_upload_date:
            meta.append(f"Published {info.formatted_upload_date}")
        if info.view_count:
            meta.append(f"{info.view_count:,} views")
        if info.max_height:
            meta.append(f"up to {info.max_height}p")
        if info.is_live:
            meta.append("LIVE")
        if info.video_id:
            meta.append(f"ID: {info.video_id}")
        self._meta_label.setText(" · ".join(meta))

        if info.thumbnail_url:
            self._thumbnail_reply = self._network.get(QNetworkRequest(QUrl(info.thumbnail_url)))
        else:
            self._thumb_label.setText("No image")

        self._rebuild_quality_combo(self._settings.quality())
        self._set_busy(False, info.title)
        self._update_state()
        self._append_log(f"{len(info.formats)} format(s) available.")

    # ------------------------------------------------------------------
    # Download
    # ------------------------------------------------------------------
    def _download(self) -> None:
        if self._download_running:
            return
        url = self._url_edit.text().strip()
        if not url:
            self._status_label.setText("Enter a YouTube URL first.")
            return

        outdir_text = self._dir_edit.text().strip() or str(default_download_dir())
        outdir = Path(outdir_text).expanduser()
        try:
            outdir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.warning(
                self, "Error", f"Cannot create the destination folder:\n{exc}"
            )
            return

        preset = self._current_preset()
        if preset.extra_args and not _ffmpeg_ok():
            answer = QMessageBox.question(
                self,
                "ffmpeg required",
                "The selected quality needs ffmpeg, which was not found on PATH.\n\n"
                "Install ffmpeg and add it to PATH, or choose “Best MP4” / a "
                "single-stream quality instead.\n\nDownload anyway?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return

        options = {
            "quality": preset.key,
            "template": self._template_combo.currentText().strip()
            or self._template_combo.currentData()
            or "%(title)s [%(id)s].%(ext)s",
            "output_dir": str(outdir),
            "embed_metadata": self._settings.embed_metadata(),
            "embed_thumbnail": self._settings.embed_thumbnail(),
            "write_subtitles": self._settings.write_subtitles(),
            "sponsorblock": self._settings.use_sponsorblock(),
        }

        worker = DownloadWorker([url], self._settings, options, self)
        self._start_worker(worker)
        worker.progress.connect(self._on_download_progress)
        worker.file_started.connect(self._on_file_started)
        worker.file_finished.connect(self._on_file_finished)
        worker.batch_finished.connect(self._on_batch_finished)

        self._download_running = True
        self._progress.setVisible(True)
        self._progress.setRange(0, 100)
        self._progress.setValue(0)
        self._set_busy(True, f"Downloading ({preset.label})…")
        self._append_log(f"Downloading with preset “{preset.label}” into {outdir}")
        worker.start()

    def _on_file_started(self, index: int, total: int, url: str) -> None:
        self._append_log(f"Starting: {url}")

    def _on_download_progress(self, percent: float, speed: str, eta: str) -> None:
        self._progress.setValue(int(percent))
        parts = [f"{percent:.1f}%"]
        if speed:
            parts.append(speed)
        if eta:
            parts.append(f"ETA {eta}")
        self._status_label.setText("  ·  ".join(parts))

    def _on_file_finished(self, result) -> None:
        if result.ok:
            self._append_log(f"Completed: {result.path or result.url}")
        else:
            self._append_log(f"Failed: {result.error}")

    def _on_batch_finished(self, results) -> None:
        self._download_running = False
        self._progress.setVisible(False)
        self._set_busy(False, "Download finished.")
        self._update_state()

        ok = [r for r in results if r.ok]
        if ok:
            self._save_history(ok)
            if self._settings.open_folder_when_done():
                self._open_output_folder()
            if self._settings.notify_on_finish():
                QApplication.beep()
        else:
            failed = [r for r in results if not r.ok and r.error]
            if failed:
                QMessageBox.warning(self, "Download failed", failed[0].error)

    def _save_history(self, results) -> None:
        if not self._settings.history_enabled():
            return
        for result in results:
            path = Path(result.path) if result.path else None
            size = ""
            if path and path.exists():
                size = human_size(path.stat().st_size)
            self._settings.add_history(
                {
                    "date": datetime.now().isoformat(timespec="seconds"),
                    "title": result.title or (path.stem if path else ""),
                    "url": result.url,
                    "path": result.path,
                    "size": size,
                }
            )

    def _cancel_download(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._append_log("Cancellation requested…")
            self._status_label.setText("Cancelling…")

    # ------------------------------------------------------------------
    # State helpers
    # ------------------------------------------------------------------
    def _set_busy(self, busy: bool, message: str) -> None:
        self._analyze_btn.setEnabled(not busy)
        self._download_btn.setEnabled(not busy)
        self._cancel_btn.setEnabled(busy)
        self._url_edit.setEnabled(not busy)
        self._status_label.setText(message)
        if busy:
            self._progress.setVisible(True)
        QApplication.processEvents()

    def _update_state(self) -> None:
        busy = self._cancel_btn.isEnabled()
        has_engine = EngineManager(self._settings.engine_path()).resolve() is not None
        self._download_btn.setEnabled(not busy and has_engine)
        self._analyze_btn.setEnabled(not busy and has_engine)

    def _toggle_log(self, visible: bool) -> None:
        self._log_edit.setVisible(visible)

    def _append_log(self, message: str) -> None:
        self._log_edit.appendPlainText(message)
        log.info(message)

    def _copy_log(self) -> None:
        QApplication.clipboard().setText(self._log_edit.toPlainText())

    # ------------------------------------------------------------------
    # Misc actions
    # ------------------------------------------------------------------
    def _paste_url(self) -> None:
        text = QApplication.clipboard().text().strip()
        if is_youtube_url(text):
            self._url_edit.setText(text)
            self._append_log("Pasted a YouTube URL from the clipboard.")
            if self._settings.auto_analyze_after_paste():
                self._analyze()
        else:
            self._status_label.setText("The clipboard does not contain a YouTube URL.")

    def _new_url(self) -> None:
        self._video = None
        self._url_edit.clear()
        self._thumb_label.setPixmap(QPixmap())
        self._thumb_label.setText("No image")
        self._title_label.setText("No video analyzed yet.")
        self._channel_label.setText("")
        self._meta_label.setText("")
        self._rebuild_quality_combo(self._settings.quality())
        self._status_label.setText("Ready.")
        self._url_edit.setFocus()

    def _browse_output_dir(self) -> None:
        path = QFileDialog.getExistingDirectory(
            self, "Select destination folder", self._dir_edit.text() or str(Path.home())
        )
        if path:
            self._dir_edit.setText(path)

    def _open_output_folder(self) -> None:
        folder = self._dir_edit.text().strip() or str(default_download_dir())
        QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def _show_settings(self) -> None:
        dialog = SettingsDialog(self._settings, self)
        if dialog.exec() == SettingsDialog.DialogCode.Accepted:
            self._apply_settings_to_ui()
            self._refresh_engine_status()
            self._update_state()

    def _show_help(self) -> None:
        QMessageBox.information(
            self,
            "How to use",
            "1. Paste a YouTube URL (or drag & drop it onto the window).\n"
            "2. Press Analyze.\n"
            "3. Pick a quality — video resolutions up to the video's maximum, "
            "or an audio-only format.\n"
            "4. Choose the destination folder and press Download.\n\n"
            "Shortcuts: Ctrl+L URL · Ctrl+D download · Ctrl+, settings · Ctrl+Q quit.\n\n"
            "The yt-dlp engine is managed from Tools → Install / update yt-dlp.",
        )

    def _show_about(self) -> None:
        status = EngineManager(self._settings.engine_path()).status()
        QMessageBox.about(
            self,
            f"About {__app_name__}",
            f"<b>{__app_name__}</b> {__version__}<br><br>"
            "Downloads video and audio from YouTube on Windows using yt-dlp.<br><br>"
            f"yt-dlp engine: {status.summary}<br>"
            f"Engine location: {engine_path()}<br><br>"
            "yt-dlp is a separate open-source project and is not bundled with "
            "this application; it is downloaded from its official GitHub "
            "releases page.<br><br>"
            "This application is not affiliated with YouTube or Google.",
        )

    def _on_thumbnail_loaded(self, reply: QNetworkReply) -> None:
        if reply.error() == QNetworkReply.NetworkError.NoError:
            pixmap = QPixmap()
            if pixmap.loadFromData(reply.readAll()):
                self._thumb_label.setPixmap(
                    pixmap.scaled(
                        self._thumb_label.size(),
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                )
            else:
                self._thumb_label.setText("No image")
        else:
            self._thumb_label.setText("No image")
        reply.deleteLater()
        self._thumbnail_reply = None

    # ------------------------------------------------------------------
    # Workers
    # ------------------------------------------------------------------
    def _start_worker(self, worker) -> None:
        self._worker = worker
        worker.log.connect(self._append_log)
        worker.failed.connect(self._on_worker_failed)
        worker.cancelled.connect(self._on_worker_cancelled)
        worker.finished.connect(lambda: self._on_worker_finished(worker))

    def _on_worker_failed(self, message: str) -> None:
        self._set_busy(False, "Error")
        self._progress.setVisible(False)
        self._download_running = False
        self._update_state()
        self._append_log(f"Error: {message}")
        QMessageBox.warning(self, "Error", message)

    def _on_worker_cancelled(self) -> None:
        self._append_log("Operation cancelled.")
        self._download_running = False

    def _on_worker_finished(self, worker) -> None:
        if self._worker is worker:
            self._worker = None

    # ------------------------------------------------------------------
    # Drag & drop, close, window state
    # ------------------------------------------------------------------
    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasText() and is_youtube_url(event.mimeData().text()):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        text = event.mimeData().text().strip()
        if text:
            self._url_edit.setText(text)
            event.acceptProposedAction()
            self._append_log("Dropped a URL onto the window.")

    def showEvent(self, event) -> None:
        super().showEvent(event)
        # Deferred, non-blocking update check once per window. Skipped under
        # pytest so GUI smoke tests never trigger a real network request.
        if (
            not self._update_check_queued
            and "pytest" not in sys.modules
            and self._settings.auto_update_engine()
        ):
            self._update_check_queued = True
            self._update_timer.start()

    def closeEvent(self, event) -> None:
        self._update_timer.stop()
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(5000)
        if self._engine_worker is not None and self._engine_worker.isRunning():
            self._engine_worker.cancel()
            self._engine_worker.wait(3000)
        self._settings.set_window_geometry(self.saveGeometry())
        self._settings.set_window_state(self.saveState())
        self._settings.sync()
        super().closeEvent(event)

    def _restore_window_state(self) -> None:
        geometry = self._settings.window_geometry()
        if geometry:
            self.restoreGeometry(geometry)
        state = self._settings.window_state()
        if state:
            self.restoreState(state)


def _ffmpeg_ok() -> bool:
    from ..services.ytdlp_service import ffmpeg_available

    return ffmpeg_available()
