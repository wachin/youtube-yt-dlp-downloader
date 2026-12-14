"""Tests for progress parsing, version comparison and format presets.

Run with ``python -m pytest`` from the repository root.
"""

from __future__ import annotations

from youtube_yt_dlp_downloader.models.media import (
    AUDIO_PRESETS,
    VIDEO_PRESETS,
    FormatOption,
    MediaKind,
    preset_by_key,
)
from youtube_yt_dlp_downloader.services.engine import is_newer, version_key
from youtube_yt_dlp_downloader.services.ytdlp_service import (
    friendly_error,
    is_youtube_url,
)
from youtube_yt_dlp_downloader.utils.formatting import (
    human_duration,
    human_size,
    parse_output_path,
    parse_progress,
)


class TestProgressParsing:
    def test_mid_download_line(self):
        line = "[download]  45.3% of  123.45MiB at    2.10MiB/s ETA 00:42"
        parsed = parse_progress(line)
        assert parsed is not None
        assert parsed["percent"] == 45.3
        assert parsed["total"] == "123.45MiB"
        assert parsed["speed"] == "2.10MiB/s"
        assert parsed["eta"] == "00:42"

    def test_final_line(self):
        parsed = parse_progress("[download] 100% of 12.34MiB in 00:00:03 at 3.45MiB/s")
        assert parsed is not None
        assert parsed["percent"] == 100.0

    def test_unknown_size(self):
        # yt-dlp omits the total size when it cannot know it ahead of time.
        parsed = parse_progress("[download]   7.1% of ~  1.02GiB at  900.00KiB/s ETA 01:02")
        assert parsed is not None
        assert parsed["percent"] == 7.1

    def test_ansi_sequences_are_stripped(self):
        line = "\x1b[0;94m[download]\x1b[0m  12.5% of 10.00MiB"
        parsed = parse_progress(line)
        assert parsed is not None
        assert parsed["percent"] == 12.5

    def test_non_progress_line(self):
        assert parse_progress("[youtube] Extracting URL: abc") is None

    def test_destination_path(self):
        assert (
            parse_output_path(r"[download] Destination: C:\v\clip.f137.mp4")
            == r"C:\v\clip.f137.mp4"
        )

    def test_merged_path(self):
        assert (
            parse_output_path(r'[Merger] Merging formats into "C:\v\clip.mp4"')
            == r"C:\v\clip.mp4"
        )


class TestHumanFormatting:
    def test_sizes(self):
        assert human_size(512) == "512 B"
        assert human_size(1536) == "1.50 KiB"
        assert human_size(5 * 1024**3) == "5.00 GiB"
        assert human_size(None) == ""

    def test_durations(self):
        assert human_duration(42) == "0:42"
        assert human_duration(754) == "12:34"
        assert human_duration(3725) == "1:02:05"
        assert human_duration(None) == ""


class TestVersionComparison:
    def test_version_key(self):
        assert version_key("2026.12.12") == (2026, 12, 12)

    def test_newer(self):
        assert is_newer("2026.12.12", "2026.12.06")
        assert not is_newer("2026.12.06", "2026.12.12")
        assert not is_newer("2026.12.12", "2026.12.12")

    def test_unknown_current(self):
        assert is_newer("2026.12.12", "")

    def test_empty_candidate(self):
        assert not is_newer("", "2026.12.12")


class TestPresets:
    def test_all_selectors_are_non_empty(self):
        for preset in VIDEO_PRESETS + AUDIO_PRESETS:
            assert preset.format_selector.strip()

    def test_audio_presets_extract_audio(self):
        for preset in AUDIO_PRESETS:
            assert "--extract-audio" in preset.extra_args
            assert preset.kind is MediaKind.AUDIO

    def test_unknown_key_falls_back(self):
        assert preset_by_key("does-not-exist").key == VIDEO_PRESETS[0].key

    def test_format_option_display(self):
        option = FormatOption(
            format_id="137",
            ext="mp4",
            resolution="1920x1080",
            height=1080,
            vcodec="avc1",
            acodec="none",
            filesize=50 * 1024**2,
        )
        assert "1920x1080" in option.display
        assert "video only" in option.display
        assert option.is_progressive is False


class TestUrlAndErrors:
    def test_youtube_urls(self):
        assert is_youtube_url("https://www.youtube.com/watch?v=abc")
        assert is_youtube_url("https://youtu.be/abc")
        assert not is_youtube_url("https://example.com/video")

    def test_friendly_errors(self):
        assert "private" in friendly_error("ERROR: Private video. Sign in").lower()
        assert "sign in" in friendly_error("ERROR: Sign in to confirm you're not a bot").lower()
        assert "rate limiting" in friendly_error("ERROR: HTTP Error 429: Too Many Requests").lower()
        assert "quality" in friendly_error(
            "ERROR: Requested format is not available"
        ).lower()

    def test_unknown_error_keeps_last_line(self):
        assert friendly_error("some noise\nmore noise") == "more noise"
