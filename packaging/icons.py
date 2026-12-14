"""Regenerate every application icon from the master SVG.

The master artwork lives in ``src/youtube_yt_dlp_downloader/resources/icons/
youtube-yt-dlp-downloader.svg`` and is a plain 256-viewBox vector, so it can be
rasterised at any size without redrawing anything. This script produces, under
``assets/app-icon/``:

  youtube-yt-dlp-downloader-1024.png        store listings, documentation
  youtube-yt-dlp-downloader.ico             Windows: 16, 20, 24, 32, 40, 48,
                                            64, 128, 256 px, one PNG per size
  youtube-yt-dlp-downloader.icns            macOS: 16..1024 px
  hicolor/<size>x<size>/apps/<app-id>.png   Linux theme icons, 16..512 px
  hicolor/scalable/apps/<app-id>.svg        Linux scalable icon

Why Qt rather than resvg: PyQt6 is already a hard dependency of the application
and its ``QSvgRenderer`` rasterises the same file the window uses, so the icons
cannot drift from what the UI shows. No external binary is needed on any OS.

The container writers below are hand-rolled on purpose. Pillow can write a
``.ico``, but it silently drops to a single frame when a size exceeds what its
encoder handles, and it cannot write ``.icns`` at all. Writing both formats
directly keeps the frame list explicit and testable.

Usage:
    python packaging/icons.py [--check]

``--check`` renders every frame and reports whether the committed files are
current, without writing anything (used by CI).
"""

from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SVG = ROOT / "src" / "youtube_yt_dlp_downloader" / "resources" / "icons" / "youtube-yt-dlp-downloader.svg"
OUT = ROOT / "assets" / "app-icon"

#: Reverse-DNS identifier, shared with the Linux .desktop entry and metainfo.
APP_ID = "io.github.wachin.youtube-yt-dlp-downloader"

#: Windows .ico frames. 20 and 40 are included because Windows uses them at
#: 125% and 250% display scaling; without them Explorer resamples a neighbouring
#: frame and the result looks soft.
ICO_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)

#: Linux hicolor theme sizes.
HICOLOR_SIZES = (16, 24, 32, 48, 64, 128, 256, 512)

#: macOS .icns frames: (icns type code, pixel size). Apple's grid wants a
#: transparent margin around the tile, handled by ``render_macos``.
ICNS_FRAMES = (
    (b"icp4", 16),
    (b"icp5", 32),
    (b"icp6", 64),
    (b"ic07", 128),
    (b"ic08", 256),
    (b"ic09", 512),
    (b"ic10", 1024),
    (b"ic11", 32),  # 16@2x
    (b"ic12", 64),  # 32@2x
    (b"ic13", 256),  # 128@2x
    (b"ic14", 512),  # 256@2x
)

#: macOS icons follow Apple's grid: the tile occupies 824 of 1024 units, leaving
#: a transparent margin. The master viewBox is 256 wide, so scale by 256/512 and
#: expand the viewBox to 636.272 units centred on the tile.
MACOS_MARGIN = 62.136


def _qt_app():
    """A QGuiApplication is required before any QPixmap/QPainter work."""
    from PyQt6.QtGui import QGuiApplication

    app = QGuiApplication.instance()
    if app is None:
        app = QGuiApplication(sys.argv[:1])
    return app


def render(size: int, *, macos: bool = False):
    """Rasterise the master SVG into a square ``QImage`` of ``size`` pixels.

    With ``macos`` the tile is drawn at 824/1024 of the canvas and centred, so
    the result sits on Apple's icon grid with the transparent margin the platform
    expects. Windows and Linux want the tile edge to edge, which is the default.
    """
    from PyQt6.QtCore import QRectF, Qt
    from PyQt6.QtGui import QImage, QPainter
    from PyQt6.QtSvg import QSvgRenderer

    _qt_app()
    renderer = QSvgRenderer(str(SVG))
    if not renderer.isValid():
        raise SystemExit(f"error: {SVG} did not parse as SVG")

    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    try:
        if macos:
            inset = size * (MACOS_MARGIN / (256 + 2 * MACOS_MARGIN))
            target = QRectF(inset, inset, size - 2 * inset, size - 2 * inset)
        else:
            target = QRectF(0, 0, size, size)
        renderer.render(painter, target)
    finally:
        painter.end()
    return image


def png_bytes(image) -> bytes:
    """Encode a ``QImage`` as PNG without going through a temporary file."""
    from PyQt6.QtCore import QBuffer, QByteArray, QIODevice

    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    try:
        image.save(buffer, "PNG")
    finally:
        buffer.close()
    return bytes(data)


def pack_ico(frames: list[bytes]) -> bytes:
    """Pack PNG payloads into a Windows ``.ico``.

    Every frame is stored as PNG. Windows Vista and later read PNG-compressed
    frames at every size, and it keeps the file small. Sizes are taken from each
    PNG's own IHDR, so the header can never disagree with the image.
    """
    count = len(frames)
    if count > 255:
        raise ValueError("an .ico holds at most 255 frames")
    header = struct.pack("<HHH", 0, 1, count)
    directory = b""
    offset = 6 + 16 * count
    for png in frames:
        width, height = _png_size(png)
        if width > 256 or height > 256:
            raise ValueError(f"{width}x{height} exceeds the 256 px .ico limit")
        directory += struct.pack(
            "<BBBBHHII",
            width % 256,  # 256 is encoded as 0
            height % 256,
            0,  # palette entries
            0,  # reserved
            1,  # colour planes
            32,  # bits per pixel
            len(png),
            offset,
        )
        offset += len(png)
    return header + directory + b"".join(frames)


def pack_icns(frames: list[tuple[bytes, bytes]]) -> bytes:
    """Pack ``(type, png)`` pairs into an Apple ``.icns``.

    The format is a magic, a total length, then length-prefixed chunks. Every
    chunk here is ``icXX``-style PNG data, which macOS 10.7+ accepts.
    """
    body = b""
    for type_code, png in frames:
        if len(type_code) != 4:
            raise ValueError(f"icns type must be 4 bytes, got {type_code!r}")
        body += type_code + struct.pack(">I", len(png) + 8) + png
    return b"icns" + struct.pack(">I", len(body) + 8) + body


def _png_size(png: bytes) -> tuple[int, int]:
    """Width and height from a PNG's IHDR chunk."""
    if len(png) < 24 or png[:8] != b"\x89PNG\r\n\x1a\n" or png[12:16] != b"IHDR":
        raise ValueError("not a PNG")
    return struct.unpack(">II", png[16:24])


def build() -> dict[Path, bytes]:
    """Render every artefact into a ``path -> bytes`` map."""
    out: dict[Path, bytes] = {}

    out[OUT / "youtube-yt-dlp-downloader-1024.png"] = png_bytes(render(1024))

    ico_frames = [png_bytes(render(size)) for size in ICO_SIZES]
    out[OUT / "youtube-yt-dlp-downloader.ico"] = pack_ico(ico_frames)

    icns_frames = [(code, png_bytes(render(size, macos=True))) for code, size in ICNS_FRAMES]
    out[OUT / "youtube-yt-dlp-downloader.icns"] = pack_icns(icns_frames)

    for size in HICOLOR_SIZES:
        out[OUT / "hicolor" / f"{size}x{size}" / "apps" / f"{APP_ID}.png"] = png_bytes(render(size))

    out[OUT / "hicolor" / "scalable" / "apps" / f"{APP_ID}.svg"] = SVG.read_bytes()
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Regenerate the application icons.")
    parser.add_argument(
        "--check",
        action="store_true",
        help="report stale or missing files without writing them",
    )
    args = parser.parse_args(argv)

    artefacts = build()
    stale = []
    for path, payload in sorted(artefacts.items()):
        existing = path.read_bytes() if path.exists() else None
        if existing == payload:
            continue
        stale.append(path)
        if not args.check:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(payload)

    if args.check:
        if stale:
            print("icons are out of date; run: python packaging/icons.py", file=sys.stderr)
            for path in stale:
                print(f"  stale: {path.relative_to(ROOT)}", file=sys.stderr)
            return 1
        print(f"icons are current ({len(artefacts)} files)")
        return 0

    print(f"wrote {len(artefacts)} files to {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
