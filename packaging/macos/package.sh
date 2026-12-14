#!/usr/bin/env bash
# Build and package for macOS:
#
#   $DIST/youtube-yt-dlp-downloader-<version>-macos-<arch>.dmg
#
# Usage: packaging/macos/package.sh [--arch universal|aarch64|x86_64] [--skip-build]
#
# Signing (env):
#   MACOS_SIGN_IDENTITY  codesign identity. Default "-" is ad-hoc (local
#                        testing only; Gatekeeper rejects it on other Macs).
#   MACOS_KEYCHAIN       keychain holding the identity (optional)
# Notarization (all three needed, plus a real identity):
#   APPLE_ID, APPLE_PASSWORD, APPLE_TEAM_ID
set -euo pipefail
# shellcheck source=../env.sh
. "$(dirname "${BASH_SOURCE[0]}")/../env.sh"
HERE="$ROOT/packaging/macos"

ARCH=universal
SKIP_BUILD=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --arch) ARCH="$2"; shift 2 ;;
    --skip-build) SKIP_BUILD=1; shift ;;
    -h | --help) sed -n '2,14p' "$0"; exit 0 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done
case "$ARCH" in
  universal) TARGETS=(aarch64-apple-darwin x86_64-apple-darwin) ;;
  aarch64) TARGETS=(aarch64-apple-darwin) ;;
  x86_64) TARGETS=(x86_64-apple-darwin) ;;
  *) echo "unknown --arch $ARCH" >&2; exit 2 ;;
esac

IDENTITY="${MACOS_SIGN_IDENTITY:--}"
DMG="$DIST/youtube-yt-dlp-downloader-$VERSION-macos-$ARCH.dmg"

NOTARIZE=0
if [[ "$IDENTITY" = "-" ]]; then
  warn "macOS: ad-hoc signing; the result will be rejected by Gatekeeper on other Macs" 2>/dev/null || \
    echo "note: ad-hoc signing (no MACOS_SIGN_IDENTITY)" >&2
elif [[ -n "${APPLE_ID:-}" && -n "${APPLE_PASSWORD:-}" && -n "${APPLE_TEAM_ID:-}" ]]; then
  NOTARIZE=1
else
  warn "macOS: APPLE_ID / APPLE_PASSWORD / APPLE_TEAM_ID incomplete; signed but not notarized" 2>/dev/null || \
    echo "note: signed but not notarized" >&2
fi

echo "==> YouTube yt-dlp Downloader $VERSION for macOS $ARCH (identity: $IDENTITY)"

python3 "$ROOT/packaging/icons.py"

WORK="$CARGO_TARGET_DIR/macos-package"
APP="$WORK/YouTube yt-dlp Downloader.app"
rm -rf "$WORK"
mkdir -p "$WORK"

if [[ "$SKIP_BUILD" = 0 ]]; then
  # Each architecture is built on its own runner in CI; a universal build here
  # combines both with lipo.
  for target in "${TARGETS[@]}"; do
    echo "==> building $target"
    YTDLD_VERSION="$VERSION" YTDLD_APP_ROOT="$ROOT" \
      python3 -m PyInstaller --noconfirm --clean \
        --distpath "$WORK/dist-$target" --workpath "$WORK/work-$target" \
        --target-architecture "${target%%-*}" \
        "$ROOT/packaging/macos/downloader.spec"
  done
fi

# The app bundle name in the spec is fixed, so locate the built bundle.
SRC_APP="$WORK/dist/youtube-yt-dlp-downloader/youtube-yt-dlp-downloader.app"
[[ -d "$SRC_APP" ]] || SRC_APP=$(find "$WORK" -maxdepth 3 -name 'youtube-yt-dlp-downloader.app' -print -quit)
[[ -d "$SRC_APP" ]] || { echo "error: no .app bundle was built" >&2; exit 1; }
cp -R "$SRC_APP" "$APP"

# The icon and bundle identifier must match the .icns and the Linux app id.
cp "$ROOT/assets/app-icon/youtube-yt-dlp-downloader.icns" "$APP/Contents/Resources/"
PLIST="$APP/Contents/Info.plist"
python3 - "$PLIST" "$VERSION" <<'PY'
import plistlib, sys
path, version = sys.argv[1], sys.argv[2]
with open(path, "rb") as handle:
    info = plistlib.load(handle)
info["CFBundleIdentifier"] = "io.github.wachin.youtube-yt-dlp-downloader"
info["CFBundleName"] = "YouTube yt-dlp Downloader"
info["CFBundleDisplayName"] = "YouTube yt-dlp Downloader"
info["CFBundleVersion"] = version
info["CFBundleShortVersionString"] = version
info["CFBundleIconFile"] = "youtube-yt-dlp-downloader.icns"
info["LSMinimumSystemVersion"] = "11.0"
info["NSHighResolutionCapable"] = True
with open(path, "wb") as handle:
    plistlib.dump(info, handle)
PY

# ---- sign -----------------------------------------------------------------------------------
if [[ "$IDENTITY" != "-" ]]; then
  codesign_args=(--force --deep --sign "$IDENTITY" --options runtime --timestamp)
  if [[ -n "${MACOS_KEYCHAIN:-}" ]]; then
    codesign_args+=(--keychain "$MACOS_KEYCHAIN")
  fi
  echo "==> codesign"
  codesign "${codesign_args[@]}" "$APP"
  if [[ "$NOTARIZE" = 1 ]]; then
    echo "==> notarize"
    ditto -c -k --keepParent "$APP" "$WORK/notarize.zip"
    xcrun notarytool submit "$WORK/notarize.zip" \
      --apple-id "$APPLE_ID" --password "$APPLE_PASSWORD" --team-id "$APPLE_TEAM_ID" \
      --wait
    xcrun stapler staple "$APP"
  fi
else
  echo "==> ad-hoc codesign"
  codesign --force --deep --sign - "$APP"
fi

# ---- dmg ------------------------------------------------------------------------------------
mkdir -p "$WORK/dmg-root"
cp -R "$APP" "$WORK/dmg-root/"
ln -s /Applications "$WORK/dmg-root/Applications"
hdiutil create -volname "YouTube yt-dlp Downloader" \
  -srcfolder "$WORK/dmg-root" -ov -format UDZO "$DMG"
echo "wrote $DMG"
ls -lh "$DIST"
