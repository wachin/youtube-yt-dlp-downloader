#!/usr/bin/env bash
# Build and package for Linux:
#
#   $DIST/youtube-yt-dlp-downloader-<version>-linux-<arch>.AppImage
#   $DIST/youtube-yt-dlp-downloader-<version>-linux-<arch>.AppImage.zsync
#   $DIST/youtube-yt-dlp-downloader-<version>-linux-<arch>.deb
#   $DIST/youtube-yt-dlp-downloader-<version>-linux-<arch>.rpm
#   $DIST/youtube-yt-dlp-downloader-<version>-linux-<arch>.tar.gz
#
# One FHS tree is staged and then repackaged into every format, exactly as the
# reference pipeline does. The tarball is also the handoff consumed by the
# Arch packaging job, which turns it into a .pkg.tar.zst with makepkg.
#
# Usage: packaging/linux/package.sh [--skip-build] [--formats "appimage deb rpm tar"]
#
# Needs: python3 with PyQt6 and PyInstaller; nfpm for deb/rpm; appimagetool for
# the AppImage (downloaded and checksum-verified if missing). Build on an old
# distro (CI: Ubuntu 22.04) so the binaries run on newer ones.
set -euo pipefail
# shellcheck source=../env.sh
. "$(dirname "${BASH_SOURCE[0]}")/../env.sh"
HERE="$ROOT/packaging/linux"
APP_ID=io.github.wachin.youtube-yt-dlp-downloader

SKIP_BUILD=0
FORMATS="appimage deb rpm tar"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --skip-build) SKIP_BUILD=1; shift ;;
    --formats) FORMATS="$2"; shift 2 ;;
    -h | --help) sed -n '2,16p' "$0"; exit 0 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done

ARCH="$(uname -m)"
case "$ARCH" in
  x86_64) DEB_ARCH=amd64 ;;
  aarch64 | arm64) ARCH=aarch64; DEB_ARCH=arm64 ;;
  *) echo "unsupported architecture $ARCH" >&2; exit 2 ;;
esac
BASENAME="youtube-yt-dlp-downloader-$VERSION-linux-$ARCH"
echo "==> YouTube yt-dlp Downloader $VERSION for Linux $ARCH ($FORMATS)"

# ---- icons -----------------------------------------------------------------------------------
python3 "$ROOT/packaging/icons.py"

# ---- build ----------------------------------------------------------------------------------
WORK="$CARGO_TARGET_DIR/linux-package"
STAGE="$WORK/root"
rm -rf "$WORK"
if [[ "$SKIP_BUILD" = 0 ]]; then
  YTDLD_VERSION="$VERSION" YTDLD_APP_ROOT="$ROOT" \
    python3 -m PyInstaller --noconfirm --clean \
      --distpath "$WORK/dist" --workpath "$WORK/work" \
      "$ROOT/packaging/linux/downloader.spec"
else
  echo "==> skipping build (--skip-build)"
fi

BUNDLE="$WORK/dist/youtube-yt-dlp-downloader"
[[ -d "$BUNDLE" ]] || { echo "error: no bundle at $BUNDLE" >&2; exit 1; }

# Stage an FHS tree: the launcher in /usr/bin and its supporting files in
# /usr/lib, so multiple versions can coexist and the binary name stays clean.
mkdir -p "$STAGE/usr/bin" "$STAGE/usr/lib/youtube-yt-dlp-downloader" \
  "$STAGE/usr/share/applications" "$STAGE/usr/share/metainfo" \
  "$STAGE/usr/share/icons" "$STAGE/usr/share/doc/youtube-yt-dlp-downloader"
cp -R "$BUNDLE"/. "$STAGE/usr/lib/youtube-yt-dlp-downloader/"
cat > "$STAGE/usr/bin/youtube-yt-dlp-downloader" <<'LAUNCHER'
#!/bin/sh
# The PyInstaller onedir bundle lives in /usr/lib; its resources are found
# relative to the actual executable, so exec it directly.
exec /usr/lib/youtube-yt-dlp-downloader/youtube-yt-dlp-downloader "$@"
LAUNCHER
chmod 755 "$STAGE/usr/bin/youtube-yt-dlp-downloader"

install -Dm644 "$HERE/$APP_ID.desktop" "$STAGE/usr/share/applications/$APP_ID.desktop"
sed -e "s/@VERSION@/$VERSION/g" -e "s/@DATE@/${BUILD_DATE:-$(date -u +%F)}/g" \
  "$HERE/$APP_ID.metainfo.xml.in" > "$STAGE/usr/share/metainfo/$APP_ID.metainfo.xml"
cp -R "$ROOT/assets/app-icon/hicolor" "$STAGE/usr/share/icons/"
copy_docs "$STAGE/usr/share/doc/youtube-yt-dlp-downloader"

if command -v desktop-file-validate >/dev/null; then
  desktop-file-validate "$STAGE/usr/share/applications/$APP_ID.desktop"
fi
if command -v appstreamcli >/dev/null; then
  appstreamcli validate --no-net --explain "$STAGE/usr/share/metainfo/$APP_ID.metainfo.xml" || true
fi

has() { case " $FORMATS " in *" $1 "*) return 0 ;; *) return 1 ;; esac; }

# ---- .tar.gz ---------------------------------------------------------------------------------
if has tar; then
  mkdir -p "$WORK/tar"
  cp -R "$STAGE/usr" "$WORK/tar/$BASENAME"
  tar -C "$WORK/tar" -czf "$DIST/$BASENAME.tar.gz" "$BASENAME"
  echo "wrote $DIST/$BASENAME.tar.gz"
fi

# ---- .deb / .rpm -----------------------------------------------------------------------------
if has deb || has rpm; then
  command -v nfpm >/dev/null || { echo "error: nfpm not found (https://nfpm.goreleaser.com/install/)" >&2; exit 1; }
  export VERSION NFPM_ARCH="$DEB_ARCH" NFPM_STAGE="$STAGE"
  # nfpm expands env vars in version/arch but not in contents[].src.
  sed "s|\${STAGE}|$NFPM_STAGE|g" "$HERE/nfpm.yaml" > "$WORK/nfpm.yaml"
  for fmt in deb rpm; do
    if has "$fmt"; then
      (cd "$ROOT" && nfpm package -f "$WORK/nfpm.yaml" -p "$fmt" -t "$DIST/$BASENAME.$fmt")
      echo "wrote $DIST/$BASENAME.$fmt"
    fi
  done
fi

# ---- AppImage -------------------------------------------------------------------------------
if has appimage; then
  APPIMAGETOOL_VERSION=1.9.1
  APPIMAGE_RUNTIME_VERSION=20251108
  case "$ARCH" in
    x86_64)
      APPIMAGETOOL_SHA256=ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0
      APPIMAGE_RUNTIME_SHA256=2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d
      ;;
    aarch64)
      APPIMAGETOOL_SHA256=f0837e7448a0c1e4e650a93bb3e85802546e60654ef287576f46c71c126a9158
      APPIMAGE_RUNTIME_SHA256=00cbdfcf917cc6c0ff6d3347d59e0ca1f7f45a6df1a428a0d6d8a78664d87444
      ;;
    *) echo "no pinned AppImage runtime for $ARCH" >&2; exit 2 ;;
  esac

  APPIMAGETOOL="$WORK/appimagetool-$ARCH"
  if [[ ! -x "$APPIMAGETOOL" ]]; then
    echo "==> downloading appimagetool $APPIMAGETOOL_VERSION"
    curl -fsSL -o "$APPIMAGETOOL" \
      "https://github.com/AppImage/AppImageKit/releases/download/${APPIMAGETOOL_VERSION}/appimagetool-${ARCH}.AppImage"
    echo "$APPIMAGETOOL_SHA256  $APPIMAGETOOL" | sha256sum -c -
    chmod +x "$APPIMAGETOOL"
  fi
  RUNTIME="$WORK/runtime-$ARCH"
  if [[ ! -f "$RUNTIME" ]]; then
    echo "==> downloading pinned type2-runtime $APPIMAGE_RUNTIME_VERSION"
    curl -fsSL -o "$RUNTIME" \
      "https://github.com/AppImage/type2-runtime/releases/download/continuous/runtime-${ARCH}"
    echo "$APPIMAGE_RUNTIME_SHA256  $RUNTIME" | sha256sum -c -
  fi

  APPDIR="$WORK/AppDir"
  cp -R "$STAGE" "$APPDIR"
  ln -s usr/bin/youtube-yt-dlp-downloader "$APPDIR/AppRun"
  cp "$HERE/$APP_ID.desktop" "$APPDIR/$APP_ID.desktop"
  cp "$ROOT/assets/app-icon/hicolor/256x256/apps/$APP_ID.png" "$APPDIR/.DirIcon"

  # APPIMAGE_EXTRACT_AND_RUN embeds the static runtime, so no libfuse2 is
  # needed. With zsyncmake installed appimagetool also writes the .zsync.
  (cd "$DIST" && ARCH="$ARCH" APPIMAGE_EXTRACT_AND_RUN=1 "$APPIMAGETOOL" \
    --no-appstream --runtime-file "$RUNTIME" "$APPDIR" "$DIST/$BASENAME.AppImage")
  echo "wrote $DIST/$BASENAME.AppImage"
  if [[ ! -s "$DIST/$BASENAME.AppImage.zsync" ]]; then
    warn "zsyncmake not found; $BASENAME.AppImage.zsync was not written" 2>/dev/null || \
      echo "note: no .zsync without zsyncmake" >&2
  fi
fi

echo "==> done"
ls -lh "$DIST"
