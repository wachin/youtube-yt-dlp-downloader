"""Convenience launcher: ``python run.py``."""

from __future__ import annotations

import sys
from pathlib import Path

# Allow running straight from a checkout without installing the package.
SRC = Path(__file__).resolve().parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from youtube_yt_dlp_downloader.app import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
