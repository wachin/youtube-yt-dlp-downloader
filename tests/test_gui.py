"""GUI smoke tests, run offscreen so they need no display.

These guard the wiring between the models and the window: the quality list,
the state machine and the settings round-trip.
"""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


from youtube_yt_dlp_downloader.models.media import (
    AUDIO_PRESETS,
    VIDEO_PRESETS,
    FormatOption,
    VideoInfo,
)
from youtube_yt_dlp_downloader.services.settings_service import (
    DEFAULT_OUTPUT_TEMPLATE,
    SettingsService,
)
from youtube_yt_dlp_downloader.ui.main_window import MainWindow


@pytest.fixture()
def window(qapp):
    settings = SettingsService()
    win = MainWindow(settings)
    yield win
    win.close()
    win.deleteLater()


class TestQualityList:
    def test_all_presets_before_analysis(self, window):
        combo = window._quality_combo
        keys = [combo.itemData(i) for i in range(combo.count())]
        real = [k for k in keys if k]
        assert set(real) == {p.key for p in VIDEO_PRESETS} | {p.key for p in AUDIO_PRESETS}

    def test_headers_are_not_selectable(self, window):
        combo = window._quality_combo
        headers = [i for i in range(combo.count()) if combo.itemData(i) is None]
        assert len(headers) == 2  # video header + audio header

    def test_low_resolution_video_hides_high_presets(self, window):
        window._video = VideoInfo(
            video_id="x",
            title="t",
            url="u",
            formats=[
                FormatOption(format_id="1", height=240, vcodec="avc1", acodec="none"),
                FormatOption(format_id="2", height=240, vcodec="avc1", acodec="none"),
            ],
        )
        window._rebuild_quality_combo("best")
        keys = [
            window._quality_combo.itemData(i)
            for i in range(window._quality_combo.count())
        ]
        assert "2160p" not in keys
        assert "1440p" not in keys
        assert "1080p" not in keys
        # Low resolutions and audio remain available.
        assert "360p" in keys
        assert "mp3" in keys

    def test_high_resolution_video_shows_4k(self, window):
        window._video = VideoInfo(
            video_id="x",
            title="t",
            url="u",
            formats=[
                FormatOption(format_id="1", height=2160, vcodec="av01", acodec="none"),
            ],
        )
        window._rebuild_quality_combo("best")
        keys = [
            window._quality_combo.itemData(i)
            for i in range(window._quality_combo.count())
        ]
        assert "2160p" in keys
        assert "1440p" in keys

    def test_selected_preset_survives_rebuild(self, window):
        window._rebuild_quality_combo("1080p")
        assert window._current_preset().key == "1080p"


class TestWindowState:
    def test_analyze_and_download_start_disabled_while_busy(self, window):
        window._set_busy(True, "working")
        assert not window._analyze_btn.isEnabled()
        assert not window._download_btn.isEnabled()
        assert window._cancel_btn.isEnabled()
        window._set_busy(False, "idle")
        assert window._analyze_btn.isEnabled()
        assert not window._cancel_btn.isEnabled()

    def test_empty_url_is_rejected(self, window):
        window._url_edit.clear()
        window._download()
        assert "URL" in window._status_label.text()

    def test_quality_note_for_audio(self, window):
        window._rebuild_quality_combo("mp3")
        assert "ffmpeg" in window._quality_note.text().lower()


class TestSettingsRoundTrip:
    def test_template_and_quality(self):
        settings = SettingsService()
        original_template = settings.output_template()
        original_quality = settings.quality()
        try:
            settings.set_output_template("%(id)s.%(ext)s")
            settings.set_quality("720p")
            assert settings.output_template() == "%(id)s.%(ext)s"
            assert settings.quality() == "720p"
        finally:
            settings.set_output_template(original_template)
            settings.set_quality(original_quality)
            settings.sync()

    def test_invalid_quality_falls_back(self):
        settings = SettingsService()
        original = settings.quality()
        try:
            settings.set_quality("not-a-preset")
            assert settings.quality() == VIDEO_PRESETS[0].key
        finally:
            settings.set_quality(original)
            settings.sync()

    def test_default_template_is_usable(self):
        assert "%(title)s" in DEFAULT_OUTPUT_TEMPLATE
