<#
.SYNOPSIS
  Sign Windows binaries with an Authenticode certificate.

.DESCRIPTION
  Signing is optional. When no certificate is configured the script prints a
  warning and returns without touching the files, so an unsigned release can
  still be built. Users of an unsigned installer will see a SmartScreen
  warning; that is expected until a certificate is in place.

  Two certificate sources are supported:

  * A PFX file: set WINDOWS_CERTIFICATE to the path of the .pfx and
    WINDOWS_CERTIFICATE_PASSWORD to its password.
  * Azure Trusted Signing: set AZURE_CERT_PROFILE and the matching Azure
    credentials, and sign.ps1 will call signtool's trusted-signing mode.

  Example:
    $env:WINDOWS_CERTIFICATE = 'C:\certs\release.pfx'
    $env:WINDOWS_CERTIFICATE_PASSWORD = '...'
#>
param(
  [Parameter(Mandatory = $true, ValueFromRemainingArguments = $true)]
  [string[]] $Paths
)
$ErrorActionPreference = 'Stop'

function Get-SignTool {
  $tool = Get-Command signtool.exe -ErrorAction SilentlyContinue
  if ($tool) { return $tool.Source }
  # The Windows SDK installs signtool under its bin directory; look there.
  $sdkRoots = @(
    "${env:ProgramFiles(x86)}\Windows Kits\10\bin",
    "$env:ProgramFiles\Windows Kits\10\bin"
  )
  foreach ($root in $sdkRoots) {
    if (-not (Test-Path $root)) { continue }
    $found = Get-ChildItem -Path $root -Recurse -Filter 'signtool.exe' -ErrorAction SilentlyContinue |
      Where-Object { $_.FullName -match 'x64' } |
      Sort-Object FullName -Descending |
      Select-Object -First 1
    if ($found) { return $found.FullName }
  }
  return $null
}

$existing = $Paths | Where-Object { Test-Path $_ }
if (-not $existing) {
  Write-Output 'sign: nothing to sign'
  return
}

$pfx = $env:WINDOWS_CERTIFICATE
$pfxPassword = $env:WINDOWS_CERTIFICATE_PASSWORD
$azureProfile = $env:AZURE_CERT_PROFILE

if (-not $pfx -and -not $azureProfile) {
  Write-Warning 'sign: no certificate configured (WINDOWS_CERTIFICATE / AZURE_CERT_PROFILE). The files are left unsigned and will trigger a SmartScreen warning.'
  return
}

$signtool = Get-SignTool
if (-not $signtool) {
  throw 'sign: signtool.exe was not found. Install the Windows SDK.'
}

foreach ($path in $existing) {
  if ($pfx) {
    $args = @('sign', '/sha1', $env:WINDOWS_CERTIFICATE_SHA1, '/fd', 'SHA256', '/tr', 'http://timestamp.digicert.com', '/td', 'SHA256', '/f', $pfx)
    if ($pfxPassword) { $args += @('/p', $pfxPassword) }
    $args += $path
    & $signtool @args
  } else {
    & $signtool sign /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 `
      /azure:aig /certificateprofile $azureProfile $path
  }
  if ($LASTEXITCODE -ne 0) { throw "sign: signing failed for $path (exit $LASTEXITCODE)" }
  Write-Output "sign: signed $path"
}
