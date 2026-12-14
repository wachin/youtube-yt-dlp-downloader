"""Human-readable formatting for sizes, speeds, durations and progress lines.

``yt-dlp`` writes progress with ANSI colour and ``\\r`` carriage returns when
attached to a terminal. Because the application reads the process output
through a pipe we always pass ``--no-colors``, but the parsing helpers here
still tolerate escape sequences so a future option change cannot corrupt the
displayed numbers.
"""

from __future__ import annotations

import re

_ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")

#: ``[download]  45.3% of  123.45MiB at    2.10MiB/s ETA 00:42``
_PROGRESS_RE = re.compile(
    r"\[download\]\s+(?P<percent>\d+(?:\.\d+)?)%"
    r"(?:\s+of\s+~?\s*(?P<total>\d+(?:\.\d+)?\s*\w+))?"
    r"(?:\s+at\s+(?P<speed>\S+))?"
    r"(?:\s+ETA\s+(?P<eta>[\d:]+))?"
)

#: ``[download] Destination: C:\\...\\file.f137.mp4``
_DESTINATION_RE = re.compile(r"\[download\]\s+Destination:\s*(?P<path>.+?)\s*$")

#: ``[Merger] Merging formats into "C:\\...\\file.mp4"``
_MERGE_RE = re.compile(r"\[Merger\]\s+Merging formats into\s+\"(?P<path>.+?)\"")

#: ``[ExtractAudio] Destination: C:\\...\\file.mp3``
_EXTRACT_RE = re.compile(r"\[ExtractAudio\]\s+Destination:\s*(?P<path>.+?)\s*$")

#: ``[download] 100% of 12.34MiB in 00:00:03 at 3.45MiB/s``
_FINAL_RE = re.compile(r"\[download\]\s+100%")

_UNITS = {"B": 1, "KIB": 1024, "MIB": 1024**2, "GIB": 1024**3, "TIB": 1024**4}


def strip_ansi(text: str) -> str:
    """Remove ANSI colour sequences from a log line."""
    return _ANSI_ESCAPE.sub("", text)


def human_size(num_bytes: float | None) -> str:
    """Format a byte count as ``1.23 GiB``."""
    if not num_bytes or num_bytes < 0:
        return ""
    value = float(num_bytes)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            if unit == "B":
                return f"{int(value)} B"
            return f"{value:.2f} {unit}"
        value /= 1024
    return ""


def human_duration(seconds: float | None) -> str:
    """Format a duration as ``H:MM:SS`` (or ``M:SS``)."""
    if seconds is None or seconds < 0:
        return ""
    total = int(seconds)
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def parse_progress(line: str) -> dict | None:
    """Parse a ``[download]`` progress line.

    Returns ``{"percent": float, "total": str, "speed": str, "eta": str}`` or
    ``None`` when the line is not a progress line. ``percent`` is always
    present; the other keys fall back to an empty string.
    """
    match = _PROGRESS_RE.search(strip_ansi(line))
    if not match:
        return None
    return {
        "percent": float(match.group("percent")),
        "total": (match.group("total") or "").strip(),
        "speed": (match.group("speed") or "").strip(),
        "eta": (match.group("eta") or "").strip(),
    }


def parse_output_path(line: str) -> str | None:
    """Return the destination file path announced by a yt-dlp log line."""
    clean = strip_ansi(line)
    for pattern in (_MERGE_RE, _EXTRACT_RE, _DESTINATION_RE):
        match = pattern.search(clean)
        if match:
            return match.group("path").strip()
    return None


def is_complete_line(line: str) -> bool:
    """True for the final ``[download] 100%`` line of a file."""
    return bool(_FINAL_RE.search(strip_ansi(line)))
