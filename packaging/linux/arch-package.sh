#!/usr/bin/env bash
# Build an Arch Linux package (.pkg.tar.zst) from the Linux release tarball.
#
# This is the handoff job in the release workflow: the Linux job produces the
# plain tarball, and this script turns that same tree into a native Arch
# package with real makepkg. No PKGBUILD is kept in the application repo — it
# is generated here from the staged files, so the two formats never disagree.
#
# Usage: packaging/linux/arch-package.sh <tarball> [<arch>] [<output dir>]
#   writes <output dir>/youtube-yt-dlp-downloader-<version>-linux-<arch>.pkg.tar.zst
#
# Env: ARCH_LICENSE  SPDX expression (default GPL-3.0-or-later)
#      PKGREL        package release number (default 1)
set -euo pipefail

tarball="${1:?usage: arch-package.sh <tarball> [<arch>] [<output dir>]}"
target_arch="${2:-x86_64}"
out_dir="${3:-dist/release}"
license="${ARCH_LICENSE:-GPL-3.0-or-later}"
pkgrel="${PKGREL:-1}"

die() { echo "error: $*" >&2; exit 1; }
[[ -f "$tarball" ]] || die "$tarball not found"
for tool in makepkg bsdtar zstd tar; do
  command -v "$tool" >/dev/null || die "$tool not found"
done

case "$target_arch" in
  x86_64) arch=x86_64 ;;
  aarch64 | arm64) arch=aarch64 ;;
  *) die "unsupported architecture: '$target_arch'" ;;
esac

work="$(mktemp -d /tmp/arch-build.XXXXXX)"
trap 'rm -rf "$work"' EXIT
stage="$work/stage"
mkdir -p "$stage"
tar -xzf "$tarball" -C "$stage"

# The Linux tarball wraps everything in a single root directory. Flatten it,
# but refuse a symlinked root so an archive cannot redirect the move outside
# the staging area.
shopt -s nullglob
subdirs=("$stage"/*)
shopt -u nullglob
if [[ "${#subdirs[@]}" -eq 1 && -L "${subdirs[0]}" ]]; then
  die "refusing to flatten: wrapper entry is a symlink"
fi
if [[ "${#subdirs[@]}" -eq 1 && ! -L "${subdirs[0]}" && -d "${subdirs[0]}" ]]; then
  root="${subdirs[0]}"
  stage_real="$(realpath -- "$stage")"
  root_real="$(realpath -- "$root")"
  case "$root_real" in "$stage_real"/*) ;; *) die "refusing to flatten: wrapper resolves outside staging" ;; esac
  if [[ -d "$root/bin" || -d "$root/share" ]]; then
    shopt -s dotglob
    mv "$root"/* "$stage/"
    shopt -u dotglob
    rmdir "$root"
  fi
fi

# Derive the package name and version from the archive name. The pattern
# matches our BASENAME layout exactly.
tar_basename="$(basename "$tarball" .tar.gz)"
if [[ "$tar_basename" =~ ^(youtube-yt-dlp-downloader)-([0-9]+\.[0-9]+\.[0-9]+[^_]*)-linux-[a-zA-Z0-9_]+$ ]]; then
  app="${BASH_REMATCH[1]}"
  raw_version="${BASH_REMATCH[2]}"
else
  die "unexpected tarball name: $tar_basename"
fi

# Arch pkgver cannot contain hyphens. A semver prerelease 1.2.3-rc.1 becomes
# 1.2.3rc.1, which still sorts before 1.2.3 in pacman.
pkgver="${raw_version//\~/}"
pkgver="${pkgver//-/}"
[[ "$pkgver" =~ ^[A-Za-z0-9._+]+$ ]] || die "invalid pkgver: '$pkgver'"
[[ "$pkgrel" =~ ^[1-9][0-9]*$ ]] || die "invalid PKGREL: '$pkgrel'"

# The package id comes from the .desktop file when one is present, which
# keeps it consistent with the freedesktop launcher.
pkg_id="$app"
shopt -s nullglob
desktops=("$stage"/share/applications/*.desktop)
shopt -u nullglob
if [[ "${#desktops[@]}" -eq 1 ]]; then
  while IFS= read -r line; do
    case "$line" in
      Icon=*) pkg_id="${line#Icon=}" ;;
    esac
  done < "${desktops[0]}"
fi
[[ "$pkg_id" =~ ^[a-zA-Z0-9][a-zA-Z0-9_+.-]*$ ]] || die "invalid package id: '$pkg_id'"

license_str="$(printf '%q' "$license")"
cat > "$work/PKGBUILD" <<EOF
# Maintainer: Washington Indacochea Delgado <linuxfrontier@proton.me>
pkgname=$(printf '%q' "$pkg_id")
pkgver=$(printf '%q' "$pkgver")
pkgrel=$(printf '%q' "$pkgrel")
pkgdesc='Desktop application for downloading video and audio from YouTube with yt-dlp'
arch=($(printf '%q' "$arch"))
url='https://github.com/wachin/youtube-yt-dlp-downloader'
license=($license_str)
depends=('glibc' 'hicolor-icon-theme')
optdepends=('ffmpeg: merging separate streams and audio extraction')
provides=('youtube-yt-dlp-downloader')
conflicts=('youtube-yt-dlp-downloader')
options=('!strip' '!debug')

package() {
  mkdir -p "\$pkgdir/usr"
  if [ -d "$stage/bin" ]; then
    cp -dr --no-preserve=ownership "$stage/bin" "\$pkgdir/usr/"
  fi
  if [ -d "$stage/lib" ]; then
    cp -dr --no-preserve=ownership "$stage/lib" "\$pkgdir/usr/"
  fi
  if [ -d "$stage/share" ]; then
    cp -dr --no-preserve=ownership "$stage/share" "\$pkgdir/usr/"
  fi

  find "\$pkgdir/usr" -type d -exec chmod 0755 {} +
  find "\$pkgdir/usr" -type f -perm /111 -exec chmod 0755 {} +
  find "\$pkgdir/usr" -type f ! -perm /111 -exec chmod 0644 {} +

  local lic_dir="\$pkgdir/usr/share/licenses/\$pkgname"
  mkdir -p "\$lic_dir"
  if [ -d "$stage/share/doc/youtube-yt-dlp-downloader" ]; then
    find "$stage/share/doc/youtube-yt-dlp-downloader" -maxdepth 1 -type f \
      \( -iname '*license*' -o -iname '*copying*' \) \
      -exec cp --remove-destination -P -t "\$lic_dir" {} + 2>/dev/null || true
  fi
}
EOF

echo "==> Building Arch package $pkg_id-$pkgver-$pkgrel for $arch"
(cd "$work" && makepkg --config /dev/null --nodeps --clean --force)

shopt -s nullglob
built_pkgs=("$work"/*.pkg.tar.zst)
shopt -u nullglob
[[ "${#built_pkgs[@]}" -eq 1 ]] || die "expected 1 built package, found ${#built_pkgs[@]}"

mkdir -p "$out_dir"
target="$out_dir/$app-$raw_version-linux-$arch.pkg.tar.zst"
cp -f "${built_pkgs[0]}" "$target"
echo "==> Wrote $target"
