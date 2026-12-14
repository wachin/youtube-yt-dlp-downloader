"""Workers that analyze videos and install/update the yt-dlp engine."""

from __future__ import annotations

from PyQt6.QtCore import pyqtSignal

from ..models.media import VideoInfo
from ..services.engine import EngineError, EngineManager
from ..services.settings_service import SettingsService
from ..services.ytdlp_service import YtDlpError, YtDlpService
from .base_worker import BaseWorker


class VideoInfoWorker(BaseWorker):
    """Fetch video info and its formats in the background."""

    info_ready = pyqtSignal(object)  # VideoInfo

    def __init__(self, url: str, settings: SettingsService, parent=None) -> None:
        super().__init__(parent)
        self._url = url
        self._settings = settings

    def run(self) -> None:
        try:
            if self.is_cancelled():
                return
            self._emit_log("Analyzing URL…")
            engine = EngineManager(self._settings.engine_path())
            service = YtDlpService(engine, self._settings)
            info: VideoInfo = service.analyze(self._url)
            if self.is_cancelled():
                return
            self._emit_log(f"Video found: {info.title}")
            self._emit_log(f"{len(info.formats)} format(s) available.")
            self.info_ready.emit(info)
        except (YtDlpError, EngineError) as exc:
            self.failed.emit(str(exc))
        except Exception as exc:  # noqa: BLE001 - normalized for the UI
            self.failed.emit(f"Unexpected error while analyzing: {exc}")


class EngineUpdateWorker(BaseWorker):
    """Install or update the managed ``yt-dlp.exe`` in the background."""

    progress = pyqtSignal(str, object)  # (message, fraction | None)
    done = pyqtSignal(str)  # installed version

    def __init__(self, settings: SettingsService, parent=None) -> None:
        super().__init__(parent)
        self._settings = settings

    def run(self) -> None:
        engine = EngineManager(self._settings.engine_path())
        try:
            if self.is_cancelled():
                return

            # Prefer the binary's own updater when a managed copy already
            # exists: it downloads only the delta and is far quicker.
            if engine.managed_path().is_file():
                self.progress.emit("Checking the installed yt-dlp…", None)
                changed, output = engine.self_update(
                    progress=lambda m, f: self.progress.emit(m, f)
                )
                if self.is_cancelled():
                    return
                if changed:
                    version = engine.status().version
                    self._emit_log(f"yt-dlp updated to {version}.")
                    self.done.emit(version)
                    return
                for line in (output or "").splitlines():
                    self._emit_log(line)

            if self.is_cancelled():
                return
            path = engine.install_or_update(
                progress=lambda m, f: self.progress.emit(m, f)
            )
            if self.is_cancelled():
                return
            version = engine.version_of(path)
            self.done.emit(version)
        except (EngineError, Exception) as exc:  # noqa: BLE001 - normalized for the UI
            self.failed.emit(str(exc))
