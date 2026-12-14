"""Persistent application settings (QSettings) and the optional history.

QSettings stores the values in the Windows registry under the organisation and
application names set in :mod:`youtube_yt_dlp_downloader.app`, so nothing is
written next to the executable.
"""

from __future__ import annotations

import json
from typing import Any

from PyQt6.QtCore import QSettings

from ..models.media import VIDEO_PRESETS, preset_by_key
from ..utils.paths import default_download_dir, ensure_dirs, history_file

HISTORY_LIMIT = 100

#: Default yt-dlp output template. yt-dlp itself fills the ``%(...)s`` fields.
DEFAULT_OUTPUT_TEMPLATE = "%(title)s [%(id)s].%(ext)s"

PRESET_TEMPLATES: dict[str, str] = {
    "Title [ID]": "%(title)s [%(id)s].%(ext)s",
    "Title only": "%(title)s.%(ext)s",
    "Channel - Title": "%(uploader)s - %(title)s.%(ext)s",
    "Title [ID] in folder": "%(title)s [%(id)s]/%(title)s.%(ext)s",
}


class SettingsService:
    """Thin wrapper around ``QSettings`` plus the JSON history store."""

    def __init__(self) -> None:
        self._settings = QSettings()
        self._settings.setFallbacksEnabled(False)
        ensure_dirs()

    # -- generic -----------------------------------------------------------
    def value(self, key: str, default: Any = None, type=None) -> Any:
        if type is None:
            return self._settings.value(key, default)
        return self._settings.value(key, default, type)

    def set_value(self, key: str, value: Any) -> None:
        self._settings.setValue(key, value)

    def sync(self) -> None:
        self._settings.sync()

    # -- output ------------------------------------------------------------
    def output_dir(self) -> str:
        return str(self.value("output/dir", str(default_download_dir())))

    def set_output_dir(self, path: str) -> None:
        self.set_value("output/dir", path)

    def quality(self) -> str:
        """Selected quality preset key (defaults to best available)."""
        key = str(self.value("output/quality", VIDEO_PRESETS[0].key))
        return preset_by_key(key).key

    def set_quality(self, key: str) -> None:
        self.set_value("output/quality", key)

    def output_template(self) -> str:
        return str(self.value("output/template", DEFAULT_OUTPUT_TEMPLATE))

    def set_output_template(self, template: str) -> None:
        self.set_value("output/template", template)

    def embed_metadata(self) -> bool:
        return bool(self.value("output/embed_metadata", False, type=bool))

    def set_embed_metadata(self, enabled: bool) -> None:
        self.set_value("output/embed_metadata", enabled)

    def embed_thumbnail(self) -> bool:
        return bool(self.value("output/embed_thumbnail", False, type=bool))

    def set_embed_thumbnail(self, enabled: bool) -> None:
        self.set_value("output/embed_thumbnail", enabled)

    def write_subtitles(self) -> bool:
        return bool(self.value("output/write_subtitles", False, type=bool))

    def set_write_subtitles(self, enabled: bool) -> None:
        self.set_value("output/write_subtitles", enabled)

    def use_sponsorblock(self) -> bool:
        return bool(self.value("output/sponsorblock", False, type=bool))

    def set_use_sponsorblock(self, enabled: bool) -> None:
        self.set_value("output/sponsorblock", enabled)

    # -- engine ------------------------------------------------------------
    def engine_path(self) -> str:
        """User supplied yt-dlp.exe path; "" means "use the bundled copy"."""
        return str(self.value("engine/custom_path", ""))

    def set_engine_path(self, path: str) -> None:
        self.set_value("engine/custom_path", path)

    def auto_update_engine(self) -> bool:
        return bool(self.value("engine/auto_update", True, type=bool))

    def set_auto_update_engine(self, enabled: bool) -> None:
        self.set_value("engine/auto_update", enabled)

    # -- YouTube / cookies -------------------------------------------------
    def cookies_browser(self) -> str:
        return str(self.value("youtube/cookies_browser", ""))

    def set_cookies_browser(self, browser: str) -> None:
        self.set_value("youtube/cookies_browser", browser)

    def cookies_file(self) -> str:
        return str(self.value("youtube/cookies_file", ""))

    def set_cookies_file(self, path: str) -> None:
        self.set_value("youtube/cookies_file", path)

    # -- general -----------------------------------------------------------
    def auto_analyze_after_paste(self) -> bool:
        return bool(self.value("general/auto_analyze_after_paste", False, type=bool))

    def set_auto_analyze_after_paste(self, enabled: bool) -> None:
        self.set_value("general/auto_analyze_after_paste", enabled)

    def notify_on_finish(self) -> bool:
        return bool(self.value("general/notify_on_finish", True, type=bool))

    def set_notify_on_finish(self, enabled: bool) -> None:
        self.set_value("general/notify_on_finish", enabled)

    def open_folder_when_done(self) -> bool:
        return bool(self.value("general/open_folder_when_done", False, type=bool))

    def set_open_folder_when_done(self, enabled: bool) -> None:
        self.set_value("general/open_folder_when_done", enabled)

    # -- privacy -----------------------------------------------------------
    def history_enabled(self) -> bool:
        return bool(self.value("privacy/history_enabled", True, type=bool))

    def set_history_enabled(self, enabled: bool) -> None:
        self.set_value("privacy/history_enabled", enabled)

    # -- window ------------------------------------------------------------
    def window_geometry(self) -> Any:
        return self.value("window/geometry")

    def window_state(self) -> Any:
        return self.value("window/state")

    def set_window_geometry(self, value: Any) -> None:
        self.set_value("window/geometry", value)

    def set_window_state(self, value: Any) -> None:
        self.set_value("window/state", value)

    # -- history -----------------------------------------------------------
    def _history_items(self) -> list[dict]:
        path = history_file()
        if not path.exists():
            return []
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except (json.JSONDecodeError, OSError):
            return []

    def _save_history_items(self, items: list[dict]) -> None:
        try:
            history_file().write_text(
                json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8"
            )
        except OSError:
            # History is a convenience; never break a download over it.
            pass

    def history(self) -> list[dict]:
        return self._history_items()

    def add_history(self, entry: dict) -> None:
        """Prepend an entry and cap the history size."""
        items = self._history_items()
        items.insert(0, entry)
        self._save_history_items(items[:HISTORY_LIMIT])

    def remove_history(self, index: int) -> None:
        items = self._history_items()
        if 0 <= index < len(items):
            items.pop(index)
            self._save_history_items(items)

    def clear_history(self) -> None:
        self._save_history_items([])
