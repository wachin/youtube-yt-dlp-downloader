"""All interaction with the ``yt-dlp`` executable.

Every call into yt-dlp goes through this module so the rest of the project
can adapt to yt-dlp changes by editing one file, mirroring the architecture
of the project this application is based on.

Unlike the Linux original, which imported yt-dlp as a Python library, this
service drives the standalone ``yt-dlp.exe`` as a subprocess. That keeps the
engine independently updatable (``yt-dlp.exe -U``) and means the application
runs on a stock Windows Python with no third-party downloader package.
"""

from __future__ import annotations

import json
import logging
import re
import shutil
import subprocess
from collections.abc import Iterable, Iterator
from pathlib import Path

from ..models.media import FormatOption, VideoInfo
from ..utils.formatting import strip_ansi
from .engine import EngineError, EngineManager, _no_window_kwargs

log = logging.getLogger(__name__)

_YOUTUBE_HINT = re.compile(
    r"youtube\.com|youtu\.be|youtube-nocookie\.com", re.IGNORECASE
)

#: Browsers supported by ``--cookies-from-browser`` on Windows.
BROWSERS: dict[str, str] = {
    "firefox": "firefox",
    "chrome": "chrome",
    "edge": "edge",
    "brave": "brave",
    "opera": "opera",
    "vivaldi": "vivaldi",
    "chromium": "chromium",
}


class YtDlpError(RuntimeError):
    """Raised when yt-dlp fails; ``message`` is already user friendly."""


def is_youtube_url(url: str) -> bool:
    """Permissive local check; yt-dlp remains the definitive validator."""
    return bool(_YOUTUBE_HINT.search(url or ""))


def ffmpeg_path() -> str | None:
    """Locate ffmpeg on PATH (the app does not bundle it)."""
    return shutil.which("ffmpeg")


def ffmpeg_available() -> bool:
    return ffmpeg_path() is not None


def ffmpeg_version() -> str | None:
    """Detect the ffmpeg version without requiring it to be present."""
    path = ffmpeg_path()
    if not path:
        return None
    try:
        output = subprocess.run(
            [path, "-version"],
            check=False,  # a missing ffmpeg is reported as "not available"
            capture_output=True,
            text=True,
            timeout=10,
            encoding="utf-8",
            errors="replace",
            **_no_window_kwargs(),
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    first = output.splitlines()[0] if output else ""
    parts = first.split()
    if len(parts) >= 3 and parts[1] == "version":
        return parts[2]
    return first or None


def friendly_error(message: str) -> str:
    """Translate a raw yt-dlp error into a user friendly sentence."""
    text = strip_ansi(message or "").strip()
    lowered = text.lower()

    if "is not a valid url" in lowered or "unsupported url" in lowered:
        return "The URL does not look like a valid, supported URL."
    if "private video" in lowered:
        return "This video is private and cannot be accessed."
    if "confirm your age" in lowered or "age-restricted" in lowered:
        return "This video is age-restricted. Try enabling cookies from your browser."
    if "sign in" in lowered or "log in" in lowered or "login" in lowered:
        return "YouTube requires you to sign in. Try enabling cookies in Settings."
    if "members-only" in lowered or "join this channel" in lowered:
        return "This video is members-only and requires an account with access."
    if "video unavailable" in lowered or "has been removed" in lowered:
        return "Video unavailable: it may be removed, region-restricted or embed-restricted."
    if "http error 429" in lowered or "too many requests" in lowered:
        return "YouTube is rate limiting requests. Wait a few minutes and try again."
    if "http error 403" in lowered:
        return "YouTube rejected the request (HTTP 403). Try updating yt-dlp or enabling cookies."
    if "requested format is not available" in lowered:
        return "The selected quality is not available for this video. Pick another quality."
    if "ffmpeg" in lowered and ("not found" in lowered or "not installed" in lowered):
        return "ffmpeg is required for this quality but was not found. Install ffmpeg or pick another quality."
    if "no space left" in lowered or "disk full" in lowered:
        return "There is not enough free disk space in the destination folder."
    if "timed out" in lowered or "timeout" in lowered:
        return "The request timed out. Check your internet connection and try again."
    if "unable to download" in lowered or "urlopen error" in lowered:
        return "Network error. Check your internet connection and try again."
    if "unsupported url" in lowered:
        return "This URL is not supported by yt-dlp."

    # Fall back to the last non-empty ERROR line rather than a wall of text.
    for line in reversed(text.splitlines()):
        clean = line.strip()
        if clean.upper().startswith("ERROR:"):
            return clean[6:].strip() or clean
    return text.splitlines()[-1].strip() if text else "Unknown yt-dlp error."


class YtDlpService:
    """High level, GUI-friendly wrapper around the ``yt-dlp`` executable."""

    def __init__(self, engine: EngineManager, settings=None) -> None:
        self._engine = engine
        self._settings = settings
        self._process: subprocess.Popen | None = None

    # -- engine ------------------------------------------------------------
    @property
    def engine(self) -> EngineManager:
        return self._engine

    def is_available(self) -> bool:
        return self._engine.resolve() is not None

    @property
    def installed_version(self) -> str:
        return self._engine.status().version

    def _executable(self) -> str:
        try:
            return str(self._engine.ensure_executable())
        except EngineError as exc:
            raise YtDlpError(str(exc)) from exc

    # -- shared argument building -----------------------------------------
    def _network_args(self) -> list[str]:
        """Cookies and network options taken from the settings."""
        args: list[str] = []
        if self._settings is None:
            return args
        browser = self._settings.cookies_browser()
        if browser and browser in BROWSERS:
            args += ["--cookies-from-browser", BROWSERS[browser]]
        cookie_file = self._settings.cookies_file()
        if cookie_file and Path(cookie_file).is_file():
            args += ["--cookies", cookie_file]
        return args

    def _base_args(self, *, flat: bool = False) -> list[str]:
        args = [
            "--no-colors",
            "--no-warnings",
            "--ignore-config",
            "--socket-timeout",
            "30",
            "--retries",
            "3",
        ]
        if flat:
            args.append("--flat-playlist")
        args += self._network_args()
        return args

    def _run(self, args: list[str], *, timeout: int = 120) -> subprocess.CompletedProcess:
        """Run yt-dlp to completion and return the process result."""
        command = [self._executable(), *args]
        log.info("yt-dlp %s", " ".join(args))
        try:
            return subprocess.run(
                command,
                check=False,  # the return code is inspected by the caller
                capture_output=True,
                text=True,
                timeout=timeout,
                encoding="utf-8",
                errors="replace",
                **_no_window_kwargs(),
            )
        except subprocess.TimeoutExpired as exc:
            raise YtDlpError(
                "yt-dlp took too long to respond. Check your connection and try again."
            ) from exc
        except OSError as exc:
            raise YtDlpError(f"Could not start yt-dlp: {exc}") from exc

    # -- info --------------------------------------------------------------
    def get_raw_info(self, url: str, *, timeout: int = 120) -> dict:
        """Extract structured video info as JSON without downloading."""
        result = self._run(
            [
                *self._base_args(),
                "--dump-single-json",
                "--no-playlist",
                "--skip-download",
                url,
            ],
            timeout=timeout,
        )
        if result.returncode != 0:
            raise YtDlpError(friendly_error(result.stderr or result.stdout))
        payload = (result.stdout or "").strip()
        if not payload:
            raise YtDlpError("yt-dlp returned no information for this URL.")
        try:
            info = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise YtDlpError("Could not read the information returned by yt-dlp.") from exc
        return info or {}

    def build_formats(self, info: dict) -> list[FormatOption]:
        """Convert yt-dlp's ``formats`` list into our model."""
        options: list[FormatOption] = []
        for raw in info.get("formats") or []:
            format_id = str(raw.get("format_id") or "")
            if not format_id:
                continue
            vcodec = str(raw.get("vcodec") or "")
            acodec = str(raw.get("acodec") or "")
            # Skip formats that carry neither stream (storyboards, metadata).
            if vcodec == "none" and acodec == "none":
                continue
            height = raw.get("height")
            options.append(
                FormatOption(
                    format_id=format_id,
                    ext=str(raw.get("ext") or ""),
                    resolution=str(raw.get("resolution") or ""),
                    height=int(height) if isinstance(height, (int, float)) else None,
                    fps=float(raw["fps"]) if isinstance(raw.get("fps"), (int, float)) else None,
                    vcodec=vcodec,
                    acodec=acodec,
                    filesize=raw.get("filesize") or raw.get("filesize_approx"),
                    tbr=float(raw["tbr"]) if isinstance(raw.get("tbr"), (int, float)) else None,
                    note=str(raw.get("format_note") or ""),
                )
            )
        return options

    def to_video_info(self, info: dict, url: str) -> VideoInfo:
        """Convert a raw yt-dlp info dict into our :class:`VideoInfo` model."""
        thumbnail = info.get("thumbnail")
        if not thumbnail:
            thumbnails = info.get("thumbnails") or []
            if thumbnails and isinstance(thumbnails[-1], dict):
                thumbnail = thumbnails[-1].get("url")
        return VideoInfo(
            video_id=str(info.get("id") or ""),
            title=str(info.get("title") or "(untitled)"),
            url=url,
            channel=str(info.get("channel") or info.get("uploader") or ""),
            duration=info.get("duration") if isinstance(info.get("duration"), (int, float)) else None,
            upload_date=str(info["upload_date"]) if info.get("upload_date") else None,
            thumbnail_url=thumbnail,
            view_count=info.get("view_count") if isinstance(info.get("view_count"), int) else None,
            formats=self.build_formats(info),
            is_live=bool(info.get("is_live")),
        )

    def analyze(self, url: str) -> VideoInfo:
        """Fetch and convert the information for ``url`` in one step."""
        return self.to_video_info(self.get_raw_info(url), url)

    # -- download ----------------------------------------------------------
    def download_args(
        self,
        url: str,
        *,
        output_template: str,
        format_selector: str,
        extra_args: Iterable[str] = (),
    ) -> list[str]:
        """Build the argument list for a download (without running it)."""
        args = [
            *self._base_args(),
            "--newline",  # one progress line per update, so it can be parsed
            "--progress",
            "--no-playlist",
            "--format",
            format_selector,
            "--output",
            output_template,
            *extra_args,
        ]
        if ffmpeg_available():
            args += ["--ffmpeg-location", str(Path(ffmpeg_path()).parent)]
        args.append(url)
        return args

    def stream_download(
        self,
        args: list[str],
        *,
        should_cancel: callable | None = None,
    ) -> Iterator[str]:
        """Run yt-dlp and yield its output lines as they arrive.

        ``should_cancel`` is polled after every line; when it returns True the
        child process is terminated so an in-flight download stops promptly
        instead of finishing the file. Raises :class:`YtDlpError` with a
        friendly message when the process exits non-zero and was not
        cancelled. stdout and stderr are merged to keep progress and error
        lines in their original order.
        """
        command = [self._executable(), *args]
        log.info("yt-dlp %s", " ".join(args))
        try:
            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                **_no_window_kwargs(),
            )
        except OSError as exc:
            raise YtDlpError(f"Could not start yt-dlp: {exc}") from exc

        self._process = process
        collected: list[str] = []
        try:
            assert process.stdout is not None
            for raw_line in process.stdout:
                # yt-dlp separates progress updates with '\r' even when piped.
                for part in raw_line.replace("\r", "\n").split("\n"):
                    line = strip_ansi(part).strip()
                    if not line:
                        continue
                    collected.append(line)
                    yield line
                if should_cancel is not None and should_cancel():
                    _terminate(process)
                    break
        finally:
            try:
                process.stdout.close()
            except OSError:
                pass
            try:
                returncode = process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                returncode = process.wait()
            self._process = None

        if should_cancel is not None and should_cancel():
            return
        if returncode != 0:
            raise YtDlpError(friendly_error("\n".join(collected[-40:])))

    def cancel(self) -> None:
        """Terminate the running download, if any (called from the GUI)."""
        process = self._process
        if process is not None and process.poll() is None:
            _terminate(process)


def _terminate(process: subprocess.Popen) -> None:
    """Stop a child yt-dlp process without leaving orphans."""
    try:
        process.terminate()
    except OSError:
        pass
