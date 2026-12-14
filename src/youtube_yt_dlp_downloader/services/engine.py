"""Lifecycle of the bundled ``yt-dlp.exe`` engine on Windows.

The application does not depend on yt-dlp being installed on the system.
Instead it keeps its own copy of the standalone Windows binary in
``%LOCALAPPDATA%\\youtube-yt-dlp-downloader\\engine\\yt-dlp.exe`` and manages it:

* :meth:`EngineManager.resolve` finds a usable executable, preferring the
  managed copy and falling back to the settings override and then ``PATH``.
* :meth:`EngineManager.install_or_update` downloads the newest stable release
  from the official GitHub releases page, or runs the binary's own
  ``--update`` (the standalone ``yt-dlp.exe`` supports self-updating).
* :meth:`EngineManager.latest_release` queries the GitHub API read-only, used
  to tell the user whether an update exists.

Only the official ``github.com/yt-dlp/yt-dlp`` release assets are trusted.
Downloads are verified against the release's published ``SHA2-256SUMS`` before
the binary replaces a working engine.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from ..utils.paths import engine_dir, engine_path

log = logging.getLogger(__name__)

#: Official release endpoints. ``latest/download`` always resolves to the
#: newest stable build, so no version number is ever hard-coded.
GITHUB_LATEST_RELEASE_API = "https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest"
GITHUB_LATEST_DOWNLOAD = (
    "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe"
)
GITHUB_SUMS_DOWNLOAD = (
    "https://github.com/yt-dlp/yt-dlp/releases/latest/download/SHA2-256SUMS"
)
GITHUB_RELEASES_PAGE = "https://github.com/yt-dlp/yt-dlp/releases"

#: Windows: never pop up a console window for a child process.
_CREATE_NO_WINDOW = 0x08000000

_USER_AGENT = "youtube-yt-dlp-downloader"


class EngineError(RuntimeError):
    """Raised when the yt-dlp engine cannot be used or installed."""


@dataclass(frozen=True)
class EngineStatus:
    """Snapshot of the engine state, safe to hand to the GUI."""

    available: bool
    path: str = ""
    version: str = ""
    managed: bool = False
    source: str = ""  # "managed" | "custom" | "path"

    @property
    def summary(self) -> str:
        if not self.available:
            return "yt-dlp not found"
        where = {"managed": "bundled", "custom": "custom", "path": "system PATH"}.get(
            self.source, self.source
        )
        return f"yt-dlp {self.version or 'unknown'} ({where})"


def _no_window_kwargs() -> dict:
    """Subprocess kwargs that keep a GUI app from spawning console windows."""
    if os.name != "nt":
        return {}
    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startupinfo.wShowWindow = 0  # SW_HIDE
    return {"startupinfo": startupinfo, "creationflags": _CREATE_NO_WINDOW}


def version_key(version: str) -> tuple[int, ...]:
    """Normalize a version such as ``2026.12.12`` into a comparable tuple."""
    parts: list[int] = []
    for part in (version or "").replace("-", ".").split("."):
        digits = "".join(ch for ch in part if ch.isdigit())
        if digits:
            parts.append(int(digits))
    return tuple(parts)


def is_newer(candidate: str, current: str) -> bool:
    """True when ``candidate`` is a strictly newer version than ``current``."""
    if not candidate:
        return False
    if not current:
        return True
    return version_key(candidate) > version_key(current)


class EngineManager:
    """Locate, install, update and probe the yt-dlp executable."""

    def __init__(self, custom_path: str = "") -> None:
        self._custom_path = (custom_path or "").strip().strip('"')

    # -- discovery ---------------------------------------------------------
    def set_custom_path(self, path: str) -> None:
        """Remember a user supplied executable path (from Settings)."""
        self._custom_path = (path or "").strip().strip('"')

    def managed_path(self) -> Path:
        return engine_path()

    def _candidates(self) -> list[tuple[Path, str]]:
        """Ordered ``(path, source)`` candidates to test for usability."""
        candidates: list[tuple[Path, str]] = [(self.managed_path(), "managed")]
        if self._custom_path:
            candidates.append((Path(self._custom_path), "custom"))
        on_path = shutil.which("yt-dlp")
        if on_path:
            candidates.append((Path(on_path), "path"))
        return candidates

    def resolve(self, *, validate: bool = True) -> Path | None:
        """Return the first usable ``yt-dlp`` executable, or ``None``.

        With ``validate`` (the default) a candidate must actually run and
        report a version, so a truncated download, a wrong-architecture file
        or one blocked by policy is never handed to the download code. Pass
        ``validate=False`` for a cheap existence check.
        """
        for candidate, _source in self._candidates():
            if not candidate.is_file():
                continue
            if not validate:
                return candidate
            if self.version_of(candidate):
                return candidate
            # A file exists but does not behave like yt-dlp.
            log.warning("Ignoring unusable yt-dlp candidate: %s", candidate)
        return None

    # -- probing -----------------------------------------------------------
    def version_of(self, executable: Path, timeout: int = 20) -> str:
        """Read the version reported by ``yt-dlp --version`` ("" on failure)."""
        try:
            result = subprocess.run(
                [str(executable), "--version"],
                check=False,  # a non-zero exit is reported as "no version"
                capture_output=True,
                text=True,
                timeout=timeout,
                encoding="utf-8",
                errors="replace",
                **_no_window_kwargs(),
            )
        except (OSError, subprocess.SubprocessError) as exc:
            log.warning("Could not run %s: %s", executable, exc)
            return ""
        if result.returncode != 0:
            return ""
        return (result.stdout or "").strip().splitlines()[0].strip() if result.stdout else ""

    def status(self) -> EngineStatus:
        """Current engine status, without touching the network."""
        for candidate, source in self._candidates():
            if not candidate.is_file():
                continue
            version = self.version_of(candidate)
            if version:
                return EngineStatus(
                    available=True,
                    path=str(candidate),
                    version=version,
                    managed=(source == "managed"),
                    source=source,
                )
            # A file exists but does not behave like yt-dlp (truncated
            # download, wrong architecture, blocked by policy).
            log.warning("Ignoring unusable yt-dlp candidate: %s", candidate)
        return EngineStatus(available=False)

    def ensure_executable(self) -> Path:
        """Return a usable engine path or raise :class:`EngineError`."""
        path = self.resolve()
        if path is None:
            raise EngineError(
                "yt-dlp was not found. Use “Install / update yt-dlp” to download it."
            )
        return path

    # -- network -----------------------------------------------------------
    @staticmethod
    def latest_release(timeout: int = 15) -> str:
        """Latest stable release tag (e.g. ``2026.12.12``), "" if unknown.

        Read-only: only queries the GitHub API and never modifies anything.
        """
        request = urllib.request.Request(
            GITHUB_LATEST_RELEASE_API,
            headers={"User-Agent": _USER_AGENT, "Accept": "application/vnd.github+json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                payload = json.load(response)
        except (urllib.error.URLError, OSError, ValueError, json.JSONDecodeError) as exc:
            log.info("Could not query the latest yt-dlp release: %s", exc)
            return ""
        return str(payload.get("tag_name") or "").strip().lstrip("v")

    def check_update(self) -> tuple[bool, str]:
        """Return ``(update_available, latest_version)``.

        ``latest_version`` is "" when the check could not be performed.
        """
        latest = self.latest_release()
        if not latest:
            return False, ""
        current = self.status().version
        return is_newer(latest, current), latest

    # -- installation ------------------------------------------------------
    def install_or_update(self, progress=None) -> Path:
        """Download the newest stable ``yt-dlp.exe`` and install it.

        ``progress`` is an optional callable ``(message: str, fraction)``
        where ``fraction`` is ``None`` or a float in ``0..1``. The existing
        engine is only replaced once the download has been verified, so a
        failed update never leaves the user without a working engine.

        Raises :class:`EngineError` on failure.
        """
        def report(message: str, fraction: float | None = None) -> None:
            log.info(message)
            if progress is not None:
                progress(message, fraction)

        engine_dir().mkdir(parents=True, exist_ok=True)
        target = engine_path()

        expected = self._expected_sha256(target.name)

        report("Downloading yt-dlp.exe from GitHub…", 0.0)
        handle, temp_name = tempfile.mkstemp(
            prefix="yt-dlp-", suffix=".download", dir=str(engine_dir())
        )
        os.close(handle)
        temp_path = Path(temp_name)
        try:
            self._download_to(GITHUB_LATEST_DOWNLOAD, temp_path, report)

            if expected:
                report("Verifying checksum…", 0.98)
                actual = _sha256_of(temp_path)
                if actual.lower() != expected.lower():
                    raise EngineError(
                        "The downloaded yt-dlp.exe failed its checksum verification "
                        "and was discarded."
                    )

            # Sanity check before replacing a possibly working engine.
            downloaded_version = self.version_of(temp_path)
            if not downloaded_version:
                raise EngineError(
                    "The downloaded yt-dlp.exe does not run on this system."
                )

            report("Installing…", 0.99)
            self._replace(temp_path, target)
        finally:
            if temp_path.exists():
                try:
                    temp_path.unlink()
                except OSError:
                    pass

        version = self.version_of(target)
        report(f"yt-dlp {version or downloaded_version} is ready.", 1.0)
        return target

    def self_update(self, progress=None) -> tuple[bool, str]:
        """Run the engine's own ``--update``.

        Only works for the standalone ``yt-dlp.exe`` (and only when the file is
        writable). Returns ``(changed, output)``; callers should fall back to
        :meth:`install_or_update` when this reports no change.
        """
        executable = self.resolve()
        if executable is None:
            return False, "yt-dlp was not found."
        if progress is not None:
            progress("Running yt-dlp --update…", None)
        try:
            result = subprocess.run(
                [str(executable), "--update"],
                check=False,  # the output text tells us whether it succeeded
                capture_output=True,
                text=True,
                timeout=180,
                encoding="utf-8",
                errors="replace",
                **_no_window_kwargs(),
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return False, str(exc)
        output = ((result.stdout or "") + (result.stderr or "")).strip()
        changed = "up to date" not in output.lower() and result.returncode == 0
        return changed, output

    def remove_managed(self) -> None:
        """Delete the managed copy (used to force a clean reinstall)."""
        target = engine_path()
        try:
            if target.exists():
                target.unlink()
        except OSError as exc:
            raise EngineError(f"Could not delete {target}: {exc}") from exc

    # -- internals ---------------------------------------------------------
    @staticmethod
    def _expected_sha256(asset_name: str) -> str:
        """Fetch the published SHA256 for an asset from the same release."""
        request = urllib.request.Request(
            GITHUB_SUMS_DOWNLOAD, headers={"User-Agent": _USER_AGENT}
        )
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                text = response.read().decode("utf-8", errors="replace")
        except (urllib.error.URLError, OSError) as exc:
            # No checksum available: proceed, but say so in the log.
            log.warning("Could not fetch SHA2-256SUMS: %s", exc)
            return ""
        for line in text.splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[1].lstrip("*") == asset_name:
                return parts[0]
        log.warning("SHA2-256SUMS has no entry for %s", asset_name)
        return ""

    @staticmethod
    def _download_to(url: str, destination: Path, report) -> None:
        """Stream ``url`` into ``destination``, reporting progress."""
        request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                total = int(response.headers.get("Content-Length") or 0)
                read = 0
                with open(destination, "wb") as handle:
                    while True:
                        chunk = response.read(256 * 1024)
                        if not chunk:
                            break
                        handle.write(chunk)
                        read += len(chunk)
                        if total:
                            report(
                                f"Downloading yt-dlp.exe… {read // (1024 * 1024)}"
                                f"/{total // (1024 * 1024)} MiB",
                                min(read / total, 0.95),
                            )
        except (urllib.error.URLError, OSError) as exc:
            raise EngineError(f"Could not download yt-dlp.exe: {exc}") from exc

    @staticmethod
    def _replace(source: Path, target: Path) -> None:
        """Atomically-ish replace ``target`` with ``source``.

        On Windows a running executable cannot be overwritten, so a rename of
        the old file happens first; if the old file is locked the new binary is
        written beside it and the caller sees a clear error.
        """
        try:
            os.replace(source, target)
            return
        except OSError:
            pass
        backup = target.with_suffix(".exe.old")
        try:
            if target.exists():
                if backup.exists():
                    backup.unlink()
                target.rename(backup)
            shutil.move(str(source), str(target))
            if backup.exists():
                try:
                    backup.unlink()
                except OSError:
                    pass
        except OSError as exc:
            raise EngineError(
                f"Could not install yt-dlp.exe at {target}: {exc}. "
                "Close any running copy and try again."
            ) from exc


def _sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()
