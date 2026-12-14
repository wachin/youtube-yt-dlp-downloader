# YouTube yt-dlp Downloader

A desktop application for **Windows** that downloads video and audio from
YouTube using [**yt-dlp**](https://github.com/yt-dlp/yt-dlp).

Paste a URL, pick a quality, choose a folder, and download. No command line
required.

The application is based on the architecture of
[youtube-subtitle-downloader](https://github.com/wachin/youtube-subtitle-downloader),
rewritten for Windows and for downloading media instead of subtitles.

## Credits

| | |
|---|---|
| **Author** | Washington Indacochea Delgado |
| **Email** | [linuxfrontier@proton.me](mailto:linuxfrontier@proton.me) |
| **Project** | https://github.com/wachin/youtube-yt-dlp-downloader |
| **License** | GPL-3.0-or-later |
| **Copyright** | © 2027 Washington Indacochea Delgado |

## Technology used

| Technology | Purpose |
|---|---|
| **Python 3.9+** | Programming language |
| **PyQt6 (Qt 6)** | Graphical user interface |
| **yt-dlp** | Download engine, driven as a subprocess |
| **ffmpeg** | Optional; merging streams and audio extraction |
| **GitHub Releases API** | Engine download, verification and updates |
| **SHA-256** | Verification of the downloaded engine |

## Features

- **Managed yt-dlp engine.** The application keeps its own `yt-dlp.exe` and
  downloads it from the official GitHub releases page — nothing is installed
  system-wide and the engine can be updated from the *Tools* menu.
- **Checksum verification.** A downloaded engine is verified against the
  release's published `SHA2-256SUMS` before it replaces a working copy.
- **Quality presets** from 360p to 2160p (4K), a "Best MP4" option for maximum
  compatibility, and audio-only formats (MP3, M4A, Opus, WAV).
- **The list adapts to the video.** A 240p video does not offer a 4K preset.
- **Live progress** with percentage, speed and ETA.
- **Cancellation** that stops the running `yt-dlp.exe` immediately.
- **Cookies support** — from a browser or from a `cookies.txt` file — for
  private, age-restricted and members-only videos, and to get past YouTube's
  "confirm you're not a bot" check.
- **Filename templates** using yt-dlp placeholders (`%(title)s`, `%(id)s`,
  `%(ext)s`, `%(uploader)s`, …).
- **Optional extras:** embed metadata, embed the cover thumbnail, download
  subtitles too, remove SponsorBlock segments.
- Optional local download history, no telemetry.

## Requirements

- **Windows 10 or later** (64-bit)
- **Python 3.9+** (tested on 3.13)
- **ffmpeg** — optional, but required for the best quality (merging separate
  video and audio streams) and for audio extraction (MP3/M4A/Opus/WAV).
  Your machine already has it at `C:\FFmpeg\bin`; if not, it must be on
  `PATH`.

`yt-dlp` itself is **not** a requirement: the application downloads and
manages it for you.

## Installation

```bash
git clone https://github.com/wachin/youtube-yt-dlp-downloader.git
cd youtube-yt-dlp-downloader
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Running

```bash
python run.py
```

For a launcher without a console window, create a shortcut to `launch.pyw`
(Windows runs `.pyw` files with `pythonw.exe`, so no console appears).

## Usage

1. Paste a YouTube URL (or drag & drop it onto the window).
2. Press **Analyze** — the title, channel, duration and available formats
   appear.
3. Choose a **quality** (video or audio only) and the destination **folder**.
4. Press **Download**.

Shortcuts: `Ctrl+L` URL · `Ctrl+D` download · `Ctrl+,` settings · `Ctrl+Q` quit.

## Where yt-dlp comes from

This is the part that matters most on Windows, because **yt-dlp changes
constantly** and an outdated copy eventually stops working.

The application uses only the official source:

| Asset | Purpose |
|---|---|
| [`yt-dlp.exe`](https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe) | Standalone 64-bit Windows binary (about 24 MB). This is what the app downloads. |
| [`SHA2-256SUMS`](https://github.com/yt-dlp/yt-dlp/releases/latest/download/SHA2-256SUMS) | Checksums used to verify the download. |

The URL uses `releases/latest/download`, so it always resolves to the newest
stable release without hard-coding a version.

**Where it is stored on your machine:**

```
%LOCALAPPDATA%\youtube-yt-dlp-downloader\engine\yt-dlp.exe
```

**Updating:** *Tools → Install / update yt-dlp*. The application first tries
the binary's own updater (`yt-dlp.exe -U`), which downloads only the
difference, and falls back to a full verified download.

**Using a different build:** *Settings → yt-dlp engine* accepts a path to any
`yt-dlp.exe` (for example a `winget`/`scoop` install). Leave it empty to use
the managed copy.

> Avoid third-party mirrors of `yt-dlp.exe`. They repackage the binary
> without any guarantee that it was not modified. If you install it by hand,
> take it from the GitHub releases page and check it against `SHA2-256SUMS`.

## ffmpeg

ffmpeg is **not** bundled — it is found on `PATH`.

- **Not installed:** single-stream downloads still work (for example
  "Best MP4" when a progressive format exists). The best quality and audio
  extraction will not.
- **Installed:** everything works, including merging separate video and audio
  streams for 1080p/4K.

The application shows the detected ffmpeg version in *Settings → General*.

## Development

```bash
pip install -e ".[dev]"
python -m pytest
```

The test suite runs headless (Qt's `offscreen` platform). One test performs a
real download and is opt-in:

```bash
YTDLP_E2E=1 python -m pytest tests/test_e2e_download.py
```

Project layout:

```
src/youtube_yt_dlp_downloader/
├── models/media.py         VideoInfo, FormatOption, quality presets, results
├── services/
│   ├── engine.py           yt-dlp.exe lifecycle: locate, download, verify, update
│   ├── ytdlp_service.py    all yt-dlp invocations and error translation
│   └── settings_service.py QSettings + history
├── ui/                     main window and settings dialog
├── utils/                  paths (Windows), logging, progress parsing
└── workers/                background threads for analysis and downloading
```

## Troubleshooting

- **"yt-dlp was not found"** — use *Tools → Install / update yt-dlp*, or set a
  path in *Settings → yt-dlp engine*.
- **"Sign in to confirm you're not a bot"** — enable cookies from your
  browser in *Settings → YouTube*. Close the browser first: Chrome and Edge
  lock their cookie database while running.
- **"Requested format is not available"** — pick a different quality; the
  video does not offer that resolution.
- **Audio download fails** — ffmpeg is missing. See above.
- **The download is very slow** — try a lower quality; a 4K download is a
  large file.

Logs are written to
`%LOCALAPPDATA%\youtube-yt-dlp-downloader\logs\app.log`.

## License

**GPL-3.0-or-later** — see [LICENSE](LICENSE).

Copyright © 2027 Washington Indacochea Delgado.

This application uses **yt-dlp** to communicate with YouTube. It is not
affiliated with YouTube or Google.
