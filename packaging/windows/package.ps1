<#
.SYNOPSIS
  Build, sign and package the application for Windows.

.DESCRIPTION
  Produces, in $env:DIST (default: dist\release):
    youtube-yt-dlp-downloader-<version>-windows-<arch>.msi          installer
    youtube-yt-dlp-downloader-<version>-windows-<arch>-portable.zip  folder build

  The installer is built with WiX v5. It offers the choice between installing
  for the current user only and installing for everyone on the computer; see
  scope-dialog.wxi for why that is not as simple as setting a property.

  The wizard's artwork is generated here from the application icon, so the MSI
  shows this application instead of WiX's stock bitmaps.

  Signing is delegated to sign.ps1 and is skipped with a warning when no
  signing secrets are configured.

.EXAMPLE
  pwsh packaging/windows/package.ps1 -Arch x64
#>
param(
  [ValidateSet('x64', 'x86', 'arm64')] [string] $Arch = 'x64',
  [switch] $SkipBuild
)
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path

function Invoke-Native([string] $What, [scriptblock] $Block) {
  Write-Output "==> $What"
  & $Block
  if ($LASTEXITCODE -ne 0) { throw "$What failed with exit code $LASTEXITCODE" }
}

# The version lives in one place: pyproject.toml.
$Version = $env:YTDLD_VERSION
if (-not $Version) {
  $inProject = $false
  foreach ($line in Get-Content (Join-Path $Root 'pyproject.toml')) {
    if ($line -match '^\s*\[') { $inProject = ($line.Trim() -eq '[project]'); continue }
    if ($inProject -and $line -match '^\s*version\s*=\s*"([^"]+)"') { $Version = $Matches[1]; break }
  }
}
if (-not $Version) { throw 'could not read the version from pyproject.toml' }
# MSI ProductVersion is numeric (major.minor.build); a pre-release tag is dropped there.
$MsiVersion = ($Version -split '-')[0]

$Dist = if ($env:DIST) { $env:DIST } else { Join-Path $Root 'dist\release' }
$Work = if ($env:BUILD_WORK) { $env:BUILD_WORK } else { Join-Path $Root 'build\windows' }
New-Item -ItemType Directory -Force -Path $Dist | Out-Null
Remove-Item -Recurse -Force $Work -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force -Path $Work | Out-Null

Write-Output "YouTube yt-dlp Downloader $Version for Windows $Arch"

# ---- icons -----------------------------------------------------------------------------------
# The .ico must exist before PyInstaller runs, because it is embedded in the
# executable. It is generated from the master SVG, so it is never stale.
Invoke-Native 'generate icons' { python (Join-Path $Root 'packaging\icons.py') }

# ---- bundle the engine ---------------------------------------------------------------------
# The application ships with yt-dlp so it works offline on first launch. The
# official release asset is downloaded and its checksum verified; nothing else
# is trusted.
$EngineDir = Join-Path $Root 'src\youtube_yt_dlp_downloader\resources\yt-dlp'
New-Item -ItemType Directory -Force -Path $EngineDir | Out-Null
$EngineName = 'yt-dlp.exe'
$EnginePath = Join-Path $EngineDir $EngineName
if (-not (Test-Path $EnginePath) -or $env:YTDLD_FORCE_ENGINE) {
  Write-Output '==> downloading yt-dlp.exe'
  $sums = (Invoke-WebRequest -UseBasicParsing `
      'https://github.com/yt-dlp/yt-dlp/releases/latest/download/SHA2-256SUMS').Content
  $expected = ($sums -split "`n" | Where-Object { $_ -match "\s+yt-dlp\.exe$" } | Select-Object -First 1)
  if (-not $expected) { throw 'SHA2-256SUMS has no entry for yt-dlp.exe' }
  $expectedHash = ($expected -split '\s+')[0].ToLower()
  $tmp = "$EnginePath.download"
  Invoke-WebRequest -UseBasicParsing -OutFile $tmp `
      'https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe'
  $actualHash = (Get-FileHash -Algorithm SHA256 $tmp).Hash.ToLower()
  if ($actualHash -ne $expectedHash) {
    Remove-Item -Force $tmp
    throw 'the downloaded yt-dlp.exe failed its checksum verification and was discarded'
  }
  Move-Item -Force $tmp $EnginePath
  Write-Output "    verified sha256 $actualHash"
} else {
  Write-Output '==> yt-dlp.exe already bundled'
}

# ---- build ----------------------------------------------------------------------------------
if (-not $SkipBuild) {
  $env:YTDLD_VERSION = $Version
  $env:YTDLD_APP_ROOT = $Root
  Invoke-Native 'pyinstaller' {
    python -m PyInstaller --noconfirm --clean `
      --distpath (Join-Path $Work 'dist') `
      --workpath (Join-Path $Work 'work') `
      (Join-Path $Root 'packaging\windows\downloader.spec')
  }
}

$BinDir = Join-Path $Work "dist\youtube-yt-dlp-downloader"
if (-not (Test-Path (Join-Path $BinDir 'youtube-yt-dlp-downloader.exe'))) {
  throw "the build did not produce $BinDir\youtube-yt-dlp-downloader.exe"
}

# ---- documentation ---------------------------------------------------------------------------
$Docs = Join-Path $Work 'docs'
New-Item -ItemType Directory -Force -Path $Docs | Out-Null
foreach ($f in 'README.md', 'LICENSE', 'COPYING') {
  $p = Join-Path $Root $f
  if (Test-Path $p) { Copy-Item $p $Docs }
}

# ---- installer artwork ----------------------------------------------------------------------
# The setup wizard's art, drawn here from the application icon so the MSI shows
# this application rather than WiX's stock bitmaps:
#
#   banner  493x58   across the top of the inner pages. The page title is drawn
#                    over its left side, so that stays white and the icon sits
#                    at the far right.
#   dialog  493x312  the backdrop of the Welcome and Finish pages. Their text
#                    sits on the right; the left 164 px are ours and carry the
#                    panel, the accent stripe and the icon.
#
# Both must be 24-bit BMPs. Windows Installer rejects other formats.
function New-InstallerArt([string] $IconPng, [string] $BannerOut, [string] $DialogOut) {
  Add-Type -AssemblyName System.Drawing
  $paper = [System.Drawing.ColorTranslator]::FromHtml('#efe9dc')
  $accent = [System.Drawing.ColorTranslator]::FromHtml('#e5484d')
  $icon = [System.Drawing.Image]::FromFile($IconPng)
  try {
    foreach ($spec in @(@($BannerOut, 493, 58), @($DialogOut, 493, 312))) {
      $bmp = New-Object System.Drawing.Bitmap $spec[1], $spec[2], ([System.Drawing.Imaging.PixelFormat]::Format24bppRgb)
      $g = [System.Drawing.Graphics]::FromImage($bmp)
      try {
        $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
        $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
        $g.Clear([System.Drawing.Color]::White)
        if ($spec[2] -eq 58) {
          $g.DrawImage($icon, 493 - 46 - 8, 6, 46, 46)
        } else {
          $panel = New-Object System.Drawing.SolidBrush $paper
          $stripe = New-Object System.Drawing.SolidBrush $accent
          $g.FillRectangle($panel, 0, 0, 164, 312)
          $g.FillRectangle($stripe, 160, 0, 4, 312)
          $g.DrawImage($icon, 18, 64, 124, 124)
          $panel.Dispose(); $stripe.Dispose()
        }
      } finally { $g.Dispose() }
      $bmp.Save($spec[0], [System.Drawing.Imaging.ImageFormat]::Bmp)
      $bmp.Dispose()
    }
  } finally { $icon.Dispose() }
}
$Banner = Join-Path $Work 'installer-banner.bmp'
$Dialog = Join-Path $Work 'installer-dialog.bmp'
New-InstallerArt (Join-Path $Root 'assets\app-icon\hicolor\256x256\apps\io.github.wachin.youtube-yt-dlp-downloader.png') $Banner $Dialog

# ---- MSI -------------------------------------------------------------------------------------
$Msi = Join-Path $Dist "youtube-yt-dlp-downloader-$Version-windows-$Arch.msi"
Invoke-Native 'wix build' {
  wix build (Join-Path $PSScriptRoot 'downloader.wxs') -arch $Arch `
    -ext WixToolset.UI.wixext -ext WixToolset.Util.wixext `
    -culture en-US `
    -d "Version=$MsiVersion" -d "DisplayVersion=$Version" `
    -d "BinDir=$BinDir" -d "DocsDir=$Docs" `
    -d "IconPath=$(Join-Path $Root 'assets\app-icon\youtube-yt-dlp-downloader.ico')" `
    -d "BannerBmp=$Banner" -d "DialogBmp=$Dialog" `
    -o $Msi
}
# wix writes its debug symbols (.wixpdb) next to the MSI; keep them out of the release assets.
Remove-Item -Force -ErrorAction SilentlyContinue ([IO.Path]::ChangeExtension($Msi, '.wixpdb'))

& (Join-Path $PSScriptRoot 'sign.ps1') $Msi

# ---- portable zip ------------------------------------------------------------------------------
$Portable = Join-Path $Work "youtube-yt-dlp-downloader-$Version-windows-$Arch-portable"
Remove-Item -Recurse -Force $Portable -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force -Path $Portable | Out-Null
Copy-Item -Recurse (Join-Path $BinDir '*') $Portable
Copy-Item -Recurse (Join-Path $Docs '*') $Portable
$Zip = Join-Path $Dist "youtube-yt-dlp-downloader-$Version-windows-$Arch-portable.zip"
Remove-Item -Force $Zip -ErrorAction SilentlyContinue
Compress-Archive -Path $Portable -DestinationPath $Zip

Get-Item $Msi, $Zip | Format-Table Name, Length
