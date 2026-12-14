"""Shared pytest fixtures.

The GUI tests run on Qt's ``offscreen`` platform so they work on a machine
without a display (CI, a headless agent). QSettings is only functional once
the organisation and application names are set, exactly as
:func:`youtube_yt_dlp_downloader.app.main` does, so the fixture sets them the
same way — otherwise every settings write would be silently discarded.
"""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from youtube_yt_dlp_downloader import (
    __app_name__,
    __org_name__,
    __version__,
)


@pytest.fixture(scope="session")
def qapp():
    """A single QApplication configured like the real application."""
    app = QApplication.instance() or QApplication([])
    app.setApplicationName(__app_name__)
    app.setOrganizationName(__org_name__)
    app.setApplicationVersion(__version__)
    return app
