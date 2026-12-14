"""End-to-end check of the DownloadWorker against the real yt-dlp engine.

This performs a real network download, so it is opt-in:

    YTDLP_E2E=1 python -m pytest tests/test_e2e_download.py -v

The video used is the first video ever uploaded to YouTube ("Me at the zoo",
19 seconds, only 240p) so the test stays small and fast.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("YTDLP_E2E") != "1",
    reason="set YTDLP_E2E=1 to run the real download test",
)

TEST_URL = "https://www.youtube.com/watch?v=jNQXAC9IVRw"


@pytest.fixture()
def settings(qapp):
    from youtube_yt_dlp_downloader.services.settings_service import SettingsService

    return SettingsService()


def test_worker_downloads_and_reports_progress(qapp, settings):
    from PyQt6.QtCore import QEventLoop, QTimer

    from youtube_yt_dlp_downloader.workers.download_worker import DownloadWorker

    outdir = Path(tempfile.mkdtemp(prefix="ytdlp-e2e-"))
    options = {
        "quality": "360p",
        "template": "%(title)s [%(id)s].%(ext)s",
        "output_dir": str(outdir),
        "embed_metadata": False,
        "embed_thumbnail": False,
        "write_subtitles": False,
        "sponsorblock": False,
    }

    seen_percent: list[float] = []
    results: list = []
    failures: list[str] = []

    worker = DownloadWorker([TEST_URL], settings, options)
    worker.progress.connect(lambda pct, speed, eta: seen_percent.append(pct))
    worker.batch_finished.connect(results.extend)
    worker.failed.connect(failures.append)

    # Worker signals are queued to the GUI thread, so the thread must run an
    # event loop while the download happens; wait() alone would never deliver
    # them. The timer is a safety net so a hang cannot stall the test suite.
    loop = QEventLoop()
    worker.batch_finished.connect(lambda _r: loop.quit())
    worker.failed.connect(lambda _m: loop.quit())
    QTimer.singleShot(240_000, loop.quit)
    worker.start()
    loop.exec()
    worker.wait(10_000)

    assert not failures, f"worker failed: {failures}"
    files = [p for p in outdir.iterdir() if p.is_file()]
    assert results, "batch_finished was never emitted"
    assert results[0].ok, f"download failed: {results[0].error}"
    assert files, "no output file was written"
    assert seen_percent, "no progress was reported"
    assert max(seen_percent) >= 99.0, f"progress never completed: {max(seen_percent)}"
    # The reported output path must be a real file.
    assert Path(results[0].path).exists()
