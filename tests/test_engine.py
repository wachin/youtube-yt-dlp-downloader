"""Tests for the yt-dlp engine lifecycle (resolution, versions, checksums).

The network is never touched here: the GitHub endpoints are monkeypatched so
the tests stay fast and deterministic.
"""

from __future__ import annotations

import hashlib
import json
import pathlib

import pytest

from youtube_yt_dlp_downloader.services import engine as engine_mod
from youtube_yt_dlp_downloader.services.engine import (
    EngineManager,
    is_newer,
    version_key,
)


@pytest.fixture()
def fake_exe(tmp_path: pathlib.Path):
    """A file that looks like yt-dlp.exe and reports a version."""
    path = tmp_path / "yt-dlp.exe"
    path.write_text("fake", encoding="utf-8")
    return path


class TestVersionHelpers:
    def test_version_key_orders_correctly(self):
        assert version_key("2026.12.12") > version_key("2026.12.6")
        assert version_key("2026.12.12") > version_key("2025.12.12")

    def test_is_newer_edge_cases(self):
        assert is_newer("2026.1.1", "2026.1.1") is False
        assert is_newer("", "2026.1.1") is False
        assert is_newer("2026.1.1", "") is True


class TestResolution:
    def test_managed_copy_wins_over_custom_path(self, fake_exe, monkeypatch):
        """The managed engine has priority; a custom path is the fallback."""
        monkeypatch.setattr(
            engine_mod.EngineManager, "version_of", lambda self, p, timeout=20: "2026.12.12"
        )
        monkeypatch.setattr(
            engine_mod.EngineManager,
            "managed_path",
            lambda self: fake_exe,
        )
        manager = EngineManager(r"C:\somewhere\else\yt-dlp.exe")
        assert manager.resolve() == fake_exe
        assert manager.status().source == "managed"

    def test_custom_path_used_when_managed_is_absent(self, fake_exe, monkeypatch):
        monkeypatch.setattr(
            engine_mod.EngineManager, "version_of", lambda self, p, timeout=20: "2026.12.12"
        )
        monkeypatch.setattr(
            engine_mod.EngineManager,
            "managed_path",
            lambda self: fake_exe.with_name("missing-managed.exe"),
        )
        manager = EngineManager(str(fake_exe))
        assert manager.resolve() == fake_exe
        assert manager.status().source == "custom"

    def test_broken_binary_is_rejected(self, tmp_path, monkeypatch):
        """A file that does not run must never be handed to the downloader."""
        broken = tmp_path / "yt-dlp.exe"
        broken.write_text("not an executable", encoding="utf-8")
        monkeypatch.setattr(
            engine_mod.EngineManager, "version_of", lambda self, p, timeout=20: ""
        )
        monkeypatch.setattr(
            engine_mod.EngineManager,
            "managed_path",
            lambda self: tmp_path / "missing-managed.exe",
        )
        manager = EngineManager(str(broken))
        assert manager.resolve() is None
        with pytest.raises(engine_mod.EngineError):
            manager.ensure_executable()

    def test_existence_only_check(self, fake_exe, monkeypatch):
        monkeypatch.setattr(
            engine_mod.EngineManager, "version_of", lambda self, p, timeout=20: ""
        )
        monkeypatch.setattr(
            engine_mod.EngineManager,
            "managed_path",
            lambda self: fake_exe.with_name("missing-managed.exe"),
        )
        manager = EngineManager(str(fake_exe))
        assert manager.resolve(validate=False) == fake_exe

    def test_missing_engine_raises(self, monkeypatch):
        monkeypatch.setattr(
            engine_mod.EngineManager, "_candidates", lambda self: []
        )
        manager = EngineManager()
        assert manager.resolve() is None
        with pytest.raises(engine_mod.EngineError):
            manager.ensure_executable()


class TestLatestRelease:
    def test_parses_tag(self, monkeypatch):
        payload = json.dumps({"tag_name": "v2026.12.12"}).encode()

        class FakeResponse:
            def read(self):
                return payload

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        monkeypatch.setattr(
            engine_mod.urllib.request,
            "urlopen",
            lambda *a, **k: FakeResponse(),
        )
        assert EngineManager.latest_release() == "2026.12.12"

    def test_network_failure_returns_empty(self, monkeypatch):
        def boom(*args, **kwargs):
            raise OSError("no network")

        monkeypatch.setattr(engine_mod.urllib.request, "urlopen", boom)
        assert EngineManager.latest_release() == ""

    def test_check_update_reports_newer(self, monkeypatch):
        monkeypatch.setattr(
            engine_mod.EngineManager, "latest_release", staticmethod(lambda timeout=15: "2026.12.12")
        )
        monkeypatch.setattr(
            engine_mod.EngineManager,
            "status",
            lambda self: engine_mod.EngineStatus(True, "p", "2026.12.06"),
        )
        available, latest = EngineManager().check_update()
        assert available is True
        assert latest == "2026.12.12"


class TestChecksumVerification:
    def test_expected_sha_is_found(self, monkeypatch):
        sums = "abc123  yt-dlp.exe\ndef456  yt-dlp_x86.exe\n"

        class FakeResponse:
            def read(self):
                return sums.encode()

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        monkeypatch.setattr(
            engine_mod.urllib.request, "urlopen", lambda *a, **k: FakeResponse()
        )
        assert EngineManager._expected_sha256("yt-dlp.exe") == "abc123"
        assert EngineManager._expected_sha256("yt-dlp_x86.exe") == "def456"
        assert EngineManager._expected_sha256("missing.exe") == ""

    def test_sha256_helper(self, tmp_path):
        target = tmp_path / "f.bin"
        target.write_bytes(b"hello")
        digest = hashlib.sha256(b"hello").hexdigest()
        assert engine_mod._sha256_of(target) == digest
