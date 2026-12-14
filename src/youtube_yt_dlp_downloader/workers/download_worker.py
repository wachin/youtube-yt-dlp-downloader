"""Worker that downloads one or more URLs with live progress reporting."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import pyqtSignal

from ..models.media import DownloadResult, preset_by_key
from ..services.engine import EngineManager
from ..services.settings_service import SettingsService
from ..services.ytdlp_service import YtDlpError, YtDlpService
from ..utils.formatting import is_complete_line, parse_output_path, parse_progress
from ..utils.logging import get_logger
from .base_worker import BaseWorker

log = get_logger()


class DownloadWorker(BaseWorker):
    """Download the given URLs sequentially, reporting per-file progress.

    Progress is reported as a per-file percentage (what the progress bar
    shows) plus a status line with speed and ETA. When several URLs are
    queued, ``file_started`` tells the GUI which one is running.
    """

    #: (percent 0-100, speed text, eta text)
    progress = pyqtSignal(float, str, str)
    #: (index, total, url)
    file_started = pyqtSignal(int, int, str)
    #: DownloadResult for one finished URL
    file_finished = pyqtSignal(object)
    #: list[DownloadResult] when the whole batch is done
    batch_finished = pyqtSignal(object)

    def __init__(
        self,
        urls: list[str],
        settings: SettingsService,
        options: dict,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._urls = list(urls)
        self._settings = settings
        self._options = options
        self._service: YtDlpService | None = None
        self._current_output = ""

    # -- cancellation ------------------------------------------------------
    def cancel(self) -> None:
        """Stop the child process first so cancellation is immediate."""
        super().cancel()
        if self._service is not None:
            self._service.cancel()

    # -- run ---------------------------------------------------------------
    def run(self) -> None:
        engine = EngineManager(self._settings.engine_path())
        service = YtDlpService(engine, self._settings)
        self._service = service

        outdir = Path(self._options["output_dir"])
        try:
            outdir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            self.failed.emit(f"Cannot create the destination folder: {exc}")
            return

        preset = preset_by_key(self._options["quality"])
        template = str(outdir / self._options["template"])
        extra = list(preset.extra_args)

        if self._options.get("embed_metadata"):
            extra += ["--embed-metadata"]
        if self._options.get("embed_thumbnail"):
            extra += ["--embed-thumbnail"]
        if self._options.get("write_subtitles"):
            extra += ["--write-subs", "--write-auto-subs", "--sub-langs", "en.*,en"]
        if self._options.get("sponsorblock"):
            extra += ["--sponsorblock-remove", "sponsor"]

        results: list[DownloadResult] = []
        total = len(self._urls)

        for index, url in enumerate(self._urls, start=1):
            if self.is_cancelled():
                break
            self._current_output = ""
            self.file_started.emit(index, total, url)
            result = DownloadResult(ok=False, url=url)
            try:
                args = service.download_args(
                    url,
                    output_template=template,
                    format_selector=preset.format_selector,
                    extra_args=extra,
                )
                for line in service.stream_download(args, should_cancel=self.is_cancelled):
                    self._handle_line(line)

                if self.is_cancelled():
                    result.error = "Cancelled by the user."
                else:
                    result.ok = True
                    result.path = self._current_output
                    if result.path:
                        result.title = Path(result.path).stem
                    self._emit_log(f"Completed: {result.path or url}")
            except YtDlpError as exc:
                result.error = str(exc)
                self._emit_log(f"Failed: {result.error}")
                log.warning("Download failed for %s: %s", url, exc)
            except Exception as exc:
                result.error = f"Unexpected error: {exc}"
                self._emit_log(result.error)
                log.exception("Unexpected download failure for %s", url)

            results.append(result)
            self.file_finished.emit(result)
            if self.is_cancelled():
                break

        self.batch_finished.emit(results)

    # -- internals ---------------------------------------------------------
    def _handle_line(self, line: str) -> None:
        """Turn one yt-dlp output line into GUI signals."""
        progress = parse_progress(line)
        if progress:
            self.progress.emit(progress["percent"], progress["speed"], progress["eta"])
            if is_complete_line(line):
                total = progress["total"]
                self._emit_log(f"Downloaded 100% of {total}" if total else "Downloaded 100%")
            return

        path = parse_output_path(line)
        if path:
            # Intermediate files (``.f137.mp4``) are replaced by the merged
            # file later; keep the most recent path, it is the real output.
            self._current_output = path
            return

        self._emit_log(line)
