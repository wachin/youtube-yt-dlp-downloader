"""YouTube yt-dlp Downloader.

A desktop application written in Python 3 + PyQt6 that downloads videos and
audio from YouTube on Windows, using a bundled ``yt-dlp.exe`` engine.

The engine is never installed into the system: the application keeps its own
copy of ``yt-dlp.exe`` inside its per-user data directory, downloads it from
the official GitHub releases page on first run and can update it in place.
"""

__version__ = "0.1.0"
__app_name__ = "YouTube yt-dlp Downloader"
__org_name__ = "youtube-yt-dlp-downloader"

#: Program credits, shown in the About dialog and the README.
__author__ = "Washington Indacochea Delgado"
__author_email__ = "linuxfrontier@proton.me"
__project_url__ = "https://github.com/wachin/youtube-yt-dlp-downloader"

__license__ = "GPL-3.0-or-later"
__copyright_year__ = "2027"

#: One-line description used by the About dialog and packaging metadata.
__description__ = (
    "A desktop application for Windows that downloads video and audio "
    "from YouTube."
)
