# Packaging

Every platform follows the same two-step pattern: generate the icons from the
master SVG, then run that platform's `package.sh` (or `package.ps1`). Each
script stages its own tree and writes the finished artifacts to `dist/release/`.

The master artwork is
`src/youtube_yt_dlp_downloader/resources/icons/youtube-yt-dlp-downloader.svg`.
`packaging/icons.py` renders it with PyQt6 into every size the platforms need:

| Artifact | Used by |
|---|---|
| `assets/app-icon/*.ico` | Windows executable and MSI (9 frames, 16–256 px) |
| `packaging/*.icns` | macOS app bundle (16–1024 px) |
| `assets/app-icon/hicolor/` | Linux and FreeBSD desktop icons (16–512 px) |
| `*-1024.png` | documentation and store listings |

To regenerate and verify:

```bash
python packaging/icons.py
python packaging/icons.py --check   # CI: fails if committed icons are stale
```

## The bundled yt-dlp engine

Packaged builds include the platform's official yt-dlp binary so the app works
offline on first launch. The packaging scripts download it from the official
GitHub release into `src/youtube_yt_dlp_downloader/resources/yt-dlp/` and
verify it against `SHA2-256SUMS` before building. That directory is ignored by
git. The application finds it through `utils/paths.py::bundled_engine_path()`.

## Windows

Needs Python 3.11+, PyInstaller and WiX v5 with the UI and Util extensions:

```powershell
dotnet tool install --global wix --version 5.0.2
wix extension add -g WixToolset.UI.wixext/5.0.2 WixToolset.Util.wixext/5.0.2
./packaging/windows/package.ps1 -Arch x64
```

Produces an `.msi` and a `-portable.zip`. The installer offers a choice between
"Only for me" and "Everyone on this computer"; the mechanics are documented in
`packaging/windows/scope-dialog.wxi`. The wizard's banner and left-hand panel
are drawn at build time by `New-InstallerArt()` in `package.ps1` from the app's
256 px icon, and saved as 24-bit BMPs as Windows Installer requires.

## Linux

Needs nfpm, appimagetool (downloaded automatically), `zsyncmake` for delta
updates, and optionally `desktop-file-validate` / `appstreamcli`:

```bash
bash packaging/linux/package.sh
```

Produces `.AppImage`, `.deb`, `.rpm` and `.tar.gz`. All four come from one
staged FHS tree. The `.tar.gz` is also the input to the Arch job.

To build an Arch package from that tarball:

```bash
bash packaging/linux/arch-package.sh \
  dist/release/youtube-yt-dlp-downloader-0.1.0-linux-x86_64.tar.gz x86_64
```

## macOS

```bash
bash packaging/macos/package.sh --arch universal
```

Produces a `.dmg`. Without `MACOS_SIGN_IDENTITY` the app is signed ad-hoc and
Gatekeeper will warn users. For a signed and notarized build, set
`MACOS_SIGN_IDENTITY` plus `APPLE_ID`, `APPLE_PASSWORD` and `APPLE_TEAM_ID`.

## FreeBSD

```bash
bash packaging/freebsd/package.sh
```

Produces a `/usr/local`-style `.tar.gz` that can be extracted into `/usr/local`.
CI runs this inside a FreeBSD QEMU VM, since GitHub has no FreeBSD runner.

## Releases

`.github/workflows/release.yml` runs on a `v*` tag. It builds every platform in
parallel, collects all artifacts, writes `SHA256SUMS.txt`, and creates a draft
GitHub Release. Signing hooks are present but no certificates are configured,
so current builds are unsigned — Windows SmartScreen and macOS Gatekeeper will
warn users until certificates are supplied.
