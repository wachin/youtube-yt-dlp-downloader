#!/usr/bin/env bash
# Build and package for FreeBSD:
#
#   $DIST/youtube-yt-dlp-downloader-<version>-freebsd-<arch>.tar.gz
#
# Install by extracting the tree into /usr/local:
#   tar -xzf youtube-yt-dlp-downloader-*-freebsd-*.tar.gz --strip-components 1 -C /usr/local
#
# The desktop entry, icons and metainfo are the same freedesktop files the
# Linux packages use. FreeBSD's install(1) has no -D, so directories are
# created explicitly.
set -euo pipefail
# shellcheck source=../env.sh
. "$(dirname "${BASH_SOURCE[0]}")/../env.sh"
LINUX="$ROOT/packaging/linux"
APP_ID=io.github.wachin.youtube-yt-dlp-downloader

SKIP_BUILD=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --skip-build) SKIP_BUILD=1; shift ;;
    -h | --help) sed -n '2,12p' "$0"; exit 0 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done

ARCH="$(uname -m)"
case "$ARCH" in
  amd64 | x86_64) ARCH=x86_64 ;;
  arm64 | aarch64) ARCH=aarch64 ;;
  *) echo "unsupported architecture $(uname -m)" >&2; exit 2 ;;
esac
BASENAME="youtube-yt-dlp-downloader-$VERSION-freebsd-$ARCH"
echo "==> YouTube yt-dlp Downloader $VERSION for FreeBSD $ARCH"

python3 "$ROOT/packaging/icons.py"

WORK="$CARGO_TARGET_DIR/freebsd-package"
STAGE="$WORK/$BASENAME"
rm -rf "$WORK"
mkdir -p "$STAGE/bin" "$STAGE/share/applications" "$STAGE/share/metainfo" \
  "$STAGE/share/icons" "$STAGE/share/doc/youtube-yt-dlp-downloader"

if [[ "$SKIP_BUILD" = 0 ]]; then
  YTDLD_VERSION="$VERSION" YTDLD_APP_ROOT="$ROOT" \
    python3 -m PyInstaller --noconfirm --clean \
      --distpath "$WORK/dist" --workpath "$WORK/work" \
      "$ROOT/packaging/freebsd/downloader.spec"
  cp -R "$WORK/dist/youtube-yt-dlp-downloader/." "$STAGE/lib/" 2>/dev/null || true
fi

# A shell launcher keeps the binary name clean and lets the bundle live in
# /usr/local/lib instead of cluttering /usr/local/bin.
cat > "$STAGE/bin/youtube-yt-dlp-downloader" <<'LAUNCHER'
#!/bin/sh
exec /usr/local/lib/youtube-yt-dlp-downloader/youtube-yt-dlp-downloader "$@"
LAUNCHER
chmod 755 "$STAGE/bin/youtube-yt-dlp-downloader"
mkdir -p "$STAGE/lib"
if [[ "$SKIP_BUILD" = 1 ]]; then
  echo "error: --skip-build requires an existing bundle at $WORK/dist" >&2
  exit 1
fi

install -m 644 "$LINUX/$APP_ID.desktop" "$STAGE/share/applications/$APP_ID.desktop"
sed -e "s/@VERSION@/$VERSION/g" -e "s/@DATE@/${BUILD_DATE:-$(date -u +%F)}/g" \
  "$LINUX/$APP_ID.metainfo.xml.in" > "$STAGE/share/metainfo/$APP_ID.metainfo.xml"
cp -R "$ROOT/assets/app-icon/hicolor" "$STAGE/share/icons/"
copy_docs "$STAGE/share/doc/youtube-yt-dlp-downloader"

tar -C "$WORK" -czf "$DIST/$BASENAME.tar.gz" "$BASENAME"
echo "wrote $DIST/$BASENAME.tar.gz"
ls -lh "$DIST"
