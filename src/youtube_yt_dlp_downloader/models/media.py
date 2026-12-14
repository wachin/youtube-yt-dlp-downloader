"""Data models for videos, formats and download results.

These are deliberately plain dataclasses with no Qt and no yt-dlp imports so
they can be unit tested and reused by a future CLI.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class MediaKind(str, Enum):
    """What the user wants to end up with."""

    VIDEO = "video"
    AUDIO = "audio"


@dataclass(frozen=True)
class QualityPreset:
    """A selectable quality, translated into a yt-dlp ``-f`` expression.

    ``format_selector`` is passed verbatim to ``--format``. The expressions
    follow yt-dlp's documented fallback syntax: the first branch that exists
    wins, so a preset never fails just because a video tops out below the
    requested resolution.

    ``postprocessors`` lists extra yt-dlp flags needed to reach the target
    (for example audio extraction). Keeping them as data rather than code
    makes the presets easy to inspect and unit test.
    """

    key: str
    label: str
    kind: MediaKind
    format_selector: str
    #: Extra yt-dlp arguments (``--extract-audio``, ``--audio-format``, ...).
    extra_args: tuple[str, ...] = ()
    #: Human note shown in the UI (for example "needs ffmpeg").
    note: str = ""


#: Video presets, best first. ``bv*``/``ba`` are yt-dlp's "best video/best
#: audio" aliases; ``+`` merges them, which is why ffmpeg is required.
VIDEO_PRESETS: tuple[QualityPreset, ...] = (
    QualityPreset(
        key="best",
        label="Best available",
        kind=MediaKind.VIDEO,
        format_selector="bv*+ba/b",
        note="Highest quality; merges separate video and audio streams (needs ffmpeg).",
    ),
    QualityPreset(
        key="2160p",
        label="2160p (4K)",
        kind=MediaKind.VIDEO,
        format_selector="bv*[height<=2160]+ba/b[height<=2160]/bv*+ba/b",
        note="Falls back to the next best quality when 4K is not offered.",
    ),
    QualityPreset(
        key="1440p",
        label="1440p (2K)",
        kind=MediaKind.VIDEO,
        format_selector="bv*[height<=1440]+ba/b[height<=1440]/bv*+ba/b",
    ),
    QualityPreset(
        key="1080p",
        label="1080p (Full HD)",
        kind=MediaKind.VIDEO,
        format_selector="bv*[height<=1080]+ba/b[height<=1080]/bv*+ba/b",
    ),
    QualityPreset(
        key="720p",
        label="720p (HD)",
        kind=MediaKind.VIDEO,
        format_selector="bv*[height<=720]+ba/b[height<=720]/bv*+ba/b",
    ),
    QualityPreset(
        key="480p",
        label="480p",
        kind=MediaKind.VIDEO,
        format_selector="bv*[height<=480]+ba/b[height<=480]/bv*+ba/b",
    ),
    QualityPreset(
        key="360p",
        label="360p (small file)",
        kind=MediaKind.VIDEO,
        format_selector="bv*[height<=360]+ba/b[height<=360]/bv*+ba/b",
    ),
    QualityPreset(
        key="mp4",
        label="Best MP4 (most compatible)",
        kind=MediaKind.VIDEO,
        format_selector=(
            "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b"
        ),
        note="Prefers MP4/M4A so the result plays everywhere without re-encoding.",
    ),
)

#: Audio presets. Extraction requires ffmpeg.
AUDIO_PRESETS: tuple[QualityPreset, ...] = (
    QualityPreset(
        key="audio-best",
        label="Audio — best (original container)",
        kind=MediaKind.AUDIO,
        format_selector="ba/b",
        extra_args=("--extract-audio",),
        note="Keeps the original audio codec; needs ffmpeg.",
    ),
    QualityPreset(
        key="mp3",
        label="Audio — MP3 192 kbps",
        kind=MediaKind.AUDIO,
        format_selector="ba/b",
        extra_args=(
            "--extract-audio",
            "--audio-format",
            "mp3",
            "--audio-quality",
            "192K",
        ),
        note="Converted to MP3; needs ffmpeg.",
    ),
    QualityPreset(
        key="m4a",
        label="Audio — M4A (AAC)",
        kind=MediaKind.AUDIO,
        format_selector="ba[ext=m4a]/ba/b",
        extra_args=("--extract-audio", "--audio-format", "m4a"),
        note="Converted to M4A/AAC; needs ffmpeg.",
    ),
    QualityPreset(
        key="opus",
        label="Audio — Opus",
        kind=MediaKind.AUDIO,
        format_selector="ba[ext=webm]/ba/b",
        extra_args=("--extract-audio", "--audio-format", "opus"),
        note="Converted to Opus; needs ffmpeg.",
    ),
    QualityPreset(
        key="wav",
        label="Audio — WAV (lossless, large)",
        kind=MediaKind.AUDIO,
        format_selector="ba/b",
        extra_args=("--extract-audio", "--audio-format", "wav"),
        note="Uncompressed WAV; needs ffmpeg and a lot of disk space.",
    ),
)

ALL_PRESETS: tuple[QualityPreset, ...] = VIDEO_PRESETS + AUDIO_PRESETS

_PRESETS_BY_KEY = {preset.key: preset for preset in ALL_PRESETS}


def preset_by_key(key: str) -> QualityPreset:
    """Look up a preset by key, falling back to "best available"."""
    return _PRESETS_BY_KEY.get(key) or VIDEO_PRESETS[0]


@dataclass
class FormatOption:
    """One downloadable format as reported by yt-dlp for a given video."""

    format_id: str
    ext: str = ""
    resolution: str = ""
    height: int | None = None
    fps: float | None = None
    vcodec: str = ""
    acodec: str = ""
    filesize: int | None = None
    tbr: float | None = None
    note: str = ""

    @property
    def has_video(self) -> bool:
        return bool(self.vcodec) and self.vcodec != "none"

    @property
    def has_audio(self) -> bool:
        return bool(self.acodec) and self.acodec != "none"

    @property
    def is_progressive(self) -> bool:
        """True when video and audio live in the same stream (no merge)."""
        return self.has_video and self.has_audio

    @property
    def display(self) -> str:
        """Short one-line description used in the GUI."""
        parts: list[str] = []
        if self.resolution and self.resolution != "audio only":
            parts.append(self.resolution)
        if self.fps:
            parts.append(f"{self.fps:g}fps")
        if self.ext:
            parts.append(self.ext)
        if self.is_progressive:
            parts.append("video+audio")
        elif self.has_video:
            parts.append("video only")
        elif self.has_audio:
            parts.append("audio only")
        if self.filesize:
            from ..utils.formatting import human_size

            size = human_size(self.filesize)
            if size:
                parts.append(size)
        return " · ".join(parts) if parts else self.format_id


@dataclass
class VideoInfo:
    """Metadata of a single video plus the formats yt-dlp reported."""

    video_id: str
    title: str
    url: str
    channel: str = ""
    duration: int | None = None  # seconds
    upload_date: str | None = None  # YYYYMMDD
    thumbnail_url: str | None = None
    view_count: int | None = None
    formats: list[FormatOption] = field(default_factory=list)
    is_live: bool = False

    @property
    def formatted_duration(self) -> str:
        from ..utils.formatting import human_duration

        return human_duration(self.duration)

    @property
    def formatted_upload_date(self) -> str:
        """Upload date as ``YYYY-MM-DD`` when available."""
        if not self.upload_date or len(self.upload_date) != 8:
            return ""
        return (
            f"{self.upload_date[0:4]}-{self.upload_date[4:6]}-{self.upload_date[6:8]}"
        )

    @property
    def max_height(self) -> int | None:
        """Tallest video stream offered, used to trim the quality list."""
        heights = [f.height for f in self.formats if f.height]
        return max(heights) if heights else None

    @property
    def has_audio_stream(self) -> bool:
        return any(f.has_audio for f in self.formats)


@dataclass
class DownloadResult:
    """Outcome of downloading one URL."""

    ok: bool
    url: str = ""
    title: str = ""
    path: str = ""
    error: str = ""
    skipped: bool = False

    @property
    def status_text(self) -> str:
        """Short status shown in logs and the completion dialog."""
        if self.skipped:
            return "Skipped"
        if self.ok:
            return "Completed"
        return "Failed"
