"""Persistent playback history storage for YouTube Fallback."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict
from pathlib import Path

from .models import YTVideo

LOGGER = logging.getLogger(__name__)
MAX_HISTORY_ITEMS = 100


class HistoryStore:
    """Manages a deduplicated, newest-first list of played YouTube videos on disk."""

    def __init__(self, file_path: Path, max_items: int = MAX_HISTORY_ITEMS) -> None:
        """Initialize the history store backed by file_path."""
        self._file_path = file_path
        self._max_items = max_items
        self._items: list[YTVideo] = []

    def load(self) -> None:
        """Load history items from disk if the file exists."""
        if not self._file_path.exists():
            self._items = []
            return
        try:
            raw = json.loads(self._file_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as err:
            LOGGER.warning("Failed to load history from %s: %s", self._file_path, err)
            self._items = []
            return

        if not isinstance(raw, list):
            self._items = []
            return

        loaded: list[YTVideo] = []
        for entry in raw:
            if not isinstance(entry, dict) or not entry.get("video_id"):
                continue
            loaded.append(
                YTVideo(
                    video_id=str(entry["video_id"]),
                    title=str(entry.get("title", "")),
                    channel=str(entry.get("channel", "YouTube")),
                    duration=int(entry.get("duration") or 0),
                    thumbnail_url=entry.get("thumbnail_url"),
                    is_live=bool(entry.get("is_live", False)),
                )
            )
        self._items = loaded[: self._max_items]

    def save(self) -> None:
        """Persist history items to disk."""
        try:
            self._file_path.parent.mkdir(parents=True, exist_ok=True)
            payload = [asdict(item) for item in self._items]
            self._file_path.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError as err:
            LOGGER.warning("Failed to save history to %s: %s", self._file_path, err)

    def record(self, video: YTVideo) -> None:
        """Add or move a video to the top of the history list and persist."""
        self._items = [item for item in self._items if item.video_id != video.video_id]
        self._items.insert(0, video)
        if len(self._items) > self._max_items:
            self._items = self._items[: self._max_items]
        self.save()

    def list_items(self) -> list[YTVideo]:
        """Return history items in newest-first order."""
        return list(self._items)
