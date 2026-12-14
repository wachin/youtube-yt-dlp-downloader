"""Double-click launcher for Windows (no console window, no install needed).

Rename to ``YouTube Downloader.pyw`` or create a shortcut to this file to
start the application by double-clicking. The ``.pyw`` extension tells Windows
to run it with ``pythonw.exe`` so no console window appears.
"""

from __future__ import annotations

import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from youtube_yt_dlp_downloader.app import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
