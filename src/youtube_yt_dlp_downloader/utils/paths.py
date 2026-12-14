"""Windows filesystem locations for user data, the yt-dlp engine and logs.

The base project followed the XDG spec because it targeted Linux. On Windows
the equivalent locations are ``%APPDATA%`` (roaming, user settings) and
``%LOCALAPPDATA%`` (local, machine-specific data such as the downloaded
``yt-dlp.exe``). Both are discovered through the environment so the
application never hard-codes a user profile path.

Nothing here writes to the application directory: a packaged install may sit
under ``C:\\Program Files`` and be read-only for a normal user.
"""

from __future__ import annotations

import os
from pathlib import Path

APP_DIR_NAME = "youtube-yt-dlp-downloader"


def _base_dir(env_var: str, fallback: Path) -> Path:
    value = os.environ.get(env_var)
    return Path(value) if value else fallback


def roaming_dir() -> Path:
    """Roaming per-user directory (``%APPDATA%`` on Windows)."""
    return _base_dir("APPDATA", Path.home() / "AppData" / "Roaming") / APP_DIR_NAME


def local_dir() -> Path:
    """Local per-user directory (``%LOCALAPPDATA%`` on Windows)."""
    return _base_dir("LOCALAPPDATA", Path.home() / "AppData" / "Local") / APP_DIR_NAME


def data_dir() -> Path:
    """Per-user data directory (history, settings written by us, ...)."""
    return roaming_dir()


def engine_dir() -> Path:
    """Directory that holds the application's own ``yt-dlp.exe``."""
    return local_dir() / "engine"


def engine_path() -> Path:
    """Expected location of the managed ``yt-dlp.exe``."""
    return engine_dir() / "yt-dlp.exe"


def logs_dir() -> Path:
    """Directory where rotating application logs are stored."""
    return local_dir() / "logs"


def history_file() -> Path:
    """JSON file that stores the optional download history."""
    return data_dir() / "history.json"


def default_download_dir() -> Path:
    """Sensible default output directory (``%USERPROFILE%\\Videos\\YouTube``)."""
    videos = Path.home() / "Videos"
    if videos.is_dir():
        return videos / "YouTube"
    return Path.home() / "YouTube Downloads"


def ensure_dirs() -> None:
    """Create all directories the application needs."""
    for directory in (data_dir(), local_dir(), engine_dir(), logs_dir()):
        directory.mkdir(parents=True, exist_ok=True)
