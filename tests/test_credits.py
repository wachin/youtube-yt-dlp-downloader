"""Tests for the program metadata and the About dialog.

These guard the credits (author, email, URL, license, copyright) so they
cannot silently drift away from the values used by the About dialog and the
packaging metadata.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import tomllib

from youtube_yt_dlp_downloader import (
    __app_name__,
    __author__,
    __author_email__,
    __copyright_year__,
    __description__,
    __license__,
    __project_url__,
    __version__,
)
from youtube_yt_dlp_downloader.ui.about_dialog import TECHNOLOGY, AboutDialog

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class TestMetadata:
    def test_author(self):
        assert __author__ == "Washington Indacochea Delgado"

    def test_email(self):
        assert __author_email__ == "linuxfrontier@proton.me"

    def test_project_url(self):
        assert __project_url__ == "https://github.com/wachin/youtube-yt-dlp-downloader"

    def test_license(self):
        assert __license__ == "GPL-3.0-or-later"

    def test_copyright_year(self):
        assert __copyright_year__ == "2027"

    def test_description_is_present(self):
        assert __description__.strip()
        assert "Windows" in __description__
        assert "YouTube" in __description__

    def test_version(self):
        assert re.match(r"^\d+\.\d+\.\d+$", __version__)


class TestPackagingMetadata:
    @pytest.fixture(scope="class")
    @staticmethod
    def pyproject():
        with open(PROJECT_ROOT / "pyproject.toml", "rb") as handle:
            return tomllib.load(handle)

    def test_author_matches(self, pyproject):
        assert pyproject["project"]["authors"][0]["name"] == __author__
        assert pyproject["project"]["authors"][0]["email"] == __author_email__

    def test_license_matches(self, pyproject):
        assert pyproject["project"]["license"]["text"] == __license__

    def test_description_is_not_empty(self, pyproject):
        assert pyproject["project"]["description"].strip()


class TestLicenseFiles:
    def test_gpl_license_file_present(self):
        assert (PROJECT_ROOT / "LICENSE").is_file()

    def test_gpl_text_is_intact(self):
        """The GPL text must stay verbatim."""
        text = (PROJECT_ROOT / "LICENSE").read_text(encoding="utf-8")
        assert "GNU GENERAL PUBLIC LICENSE" in text
        assert "Version 3, 29 June 2007" in text
        assert "END OF TERMS AND CONDITIONS" in text

    def test_copying_carries_the_program_copyright(self):
        text = (PROJECT_ROOT / "COPYING").read_text(encoding="utf-8")
        assert __author__ in text
        assert __copyright_year__ in text
        assert __author_email__ in text
        assert __project_url__ in text


class TestAboutDialog:
    def test_dialog_builds(self, qapp):
        from youtube_yt_dlp_downloader.services.settings_service import SettingsService

        dialog = AboutDialog(SettingsService())
        assert dialog.windowTitle() == f"About {__app_name__}"
        dialog.close()

    def test_icon_is_shown_on_the_left(self, qapp):
        """The application logo must be rendered, not a blank placeholder."""
        from PyQt6.QtWidgets import QLabel

        from youtube_yt_dlp_downloader.services.settings_service import SettingsService

        dialog = AboutDialog(SettingsService())
        pixmaps = [
            label.pixmap()
            for label in dialog.findChildren(QLabel)
            if label.pixmap() is not None and not label.pixmap().isNull()
        ]
        assert pixmaps, "the About dialog does not show the application icon"
        # The icon must be a real image, not a 1x1 placeholder.
        assert pixmaps[0].width() >= 64
        dialog.close()

    def test_credits_are_visible(self, qapp):
        from PyQt6.QtWidgets import QLabel

        from youtube_yt_dlp_downloader.services.settings_service import SettingsService

        dialog = AboutDialog(SettingsService())
        text = " ".join(
            label.text() for label in dialog.findChildren(QLabel) if label.text()
        )
        assert __author__ in text
        assert __author_email__ in text
        assert __project_url__ in text
        assert str(__copyright_year__) in text
        assert "GPL" in text
        dialog.close()

    def test_technology_table_is_populated(self):
        assert len(TECHNOLOGY) >= 5
        names = [name for name, _purpose in TECHNOLOGY]
        assert "Python 3.9+" in names
        assert "PyQt6 (Qt 6)" in names
        assert "yt-dlp" in names
        assert "ffmpeg" in names
