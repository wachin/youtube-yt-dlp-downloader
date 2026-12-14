"""Per-user filesystem locations for data, the yt-dlp engine and logs.

The application targets Windows, macOS and Linux, so the locations follow each
platform's convention:

============  =========================  ===========================
Platform      Settings (roaming)         Engine, logs (local)
============  =========================  ===========================
Windows       ``%APPDATA%``              ``%LOCALAPPDATA%``
macOS         ``~/Library/Application     ``~/Library/Application
              Support/<app>``            Support/<app>``
Linux         ``$XDG_CONFIG_HOME``       ``$XDG_DATA_HOME``
============  =========================  ===========================

The XDG defaults follow the specification when the variables are unset
(``~/.config`` and ``~/.local/share``), which keeps the application usable in
containers and on minimal systems.

Nothing here writes to the application directory: a packaged install may sit
under ``C:\\Program Files`` or ``/Applications`` and be read-only for a normal
user.

Two layouts exist for the engine:

* **Managed** — a copy in the per-user data directory. The application
  downloads it from the official GitHub releases and can update it in place.
* **Bundled** — a copy shipped inside a packaged build (a PyInstaller bundle or
  an installed MSI/app). It is used read-only: the application never overwrites
  a file inside an installed package, because that directory may be protected.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIR_NAME = "youtube-yt-dlp-downloader"

#: Name of the yt-dlp executable for the current platform. yt-dlp ships a
#: standalone ``yt-dlp.exe`` for Windows and a Python zipapp named
#: ``yt-dlp`` (optionally ``yt-dlp_linux``/``yt-dlp_macos``) elsewhere.
EXECUTABLE_NAMES = {
    "win32": "yt-dlp.exe",
    "darwin": "yt-dlp_macos",
}
DEFAULT_EXECUTABLE_NAME = "yt-dlp"


def is_windows() -> bool:
    """True when running on Windows."""
    return sys.platform == "win32"


def executable_name() -> str:
    """Platform-specific name of the yt-dlp executable."""
    return EXECUTABLE_NAMES.get(sys.platform, DEFAULT_EXECUTABLE_NAME)


def _env_dir(var: str, fallback: Path) -> Path:
    value = os.environ.get(var)
    return Path(value) if value else fallback


def _macos_support() -> Path:
    return Path.home() / "Library" / "Application Support"


def roaming_dir() -> Path:
    """Per-user directory for settings and history."""
    if is_windows():
        base = _env_dir("APPDATA", Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = _macos_support()
    else:
        base = _env_dir("XDG_CONFIG_HOME", Path.home() / ".config")
    return base / APP_DIR_NAME


def local_dir() -> Path:
    """Per-user directory for machine-specific data (engine, logs)."""
    if is_windows():
        base = _env_dir("LOCALAPPDATA", Path.home() / "AppData" / "Local")
    elif sys.platform == "darwin":
        base = _macos_support()
    else:
        base = _env_dir("XDG_DATA_HOME", Path.home() / ".local" / "share")
    return base / APP_DIR_NAME


def data_dir() -> Path:
    """Per-user data directory (history, settings written by us, ...)."""
    return roaming_dir()


def engine_dir() -> Path:
    """Directory that holds the application's own managed yt-dlp copy."""
    return local_dir() / "engine"


def engine_path() -> Path:
    """Expected location of the managed yt-dlp executable."""
    return engine_dir() / executable_name()


def bundled_engine_path() -> Path | None:
    """Location of a yt-dlp copy shipped inside a packaged build.

    Three layouts are checked, in order:

    * a source checkout with the engine staged inside the package's
      ``resources`` tree;
    * a PyInstaller one-folder build, where the data files live in an
      ``_internal`` directory next to the executable, under the package name;
    * a PyInstaller one-file build, where everything is unpacked into
      ``sys._MEIPASS``.

    Returns ``None`` when the application is not running from a package.
    """
    name = executable_name()
    package_relative = (
        Path("youtube_yt_dlp_downloader") / "resources" / "yt-dlp" / name
    )
    plain_relative = Path("resources") / "yt-dlp" / name

    roots: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        roots.append(Path(meipass))
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        roots.append(exe_dir / "_internal")
        roots.append(exe_dir)
    roots.append(Path(__file__).resolve().parent.parent.parent.parent)

    for root in roots:
        for candidate in (root / package_relative, root / plain_relative):
            if candidate.is_file():
                return candidate
    return None


def logs_dir() -> Path:
    """Directory where rotating application logs are stored."""
    return local_dir() / "logs"


def history_file() -> Path:
    """JSON file that stores the optional download history."""
    return data_dir() / "history.json"


def default_download_dir() -> Path:
    """Sensible default output directory for downloaded media."""
    videos = Path.home() / "Videos"
    if videos.is_dir():
        return videos / "YouTube"
    downloads = Path.home() / "Downloads"
    if downloads.is_dir():
        return downloads / "YouTube"
    return Path.home() / "YouTube Downloads"


def ensure_dirs() -> None:
    """Create all directories the application needs."""
    for directory in (data_dir(), local_dir(), engine_dir(), logs_dir()):
        directory.mkdir(parents=True, exist_ok=True)
