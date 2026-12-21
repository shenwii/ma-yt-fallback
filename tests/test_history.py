"""Unit tests for yt_fallback.history."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tests._ma_stubs import install_music_assistant_stubs

install_music_assistant_stubs()

from yt_fallback.history import HistoryStore  # noqa: E402
from yt_fallback.models import YTVideo  # noqa: E402


class TestHistoryStore(unittest.TestCase):
    def test_record_deduplicates_orders_and_persists(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "history.json"
            store = HistoryStore(path, max_items=3)
            store.load()
            self.assertEqual(store.list_items(), [])

            v1 = YTVideo("v1", "First", "Ch1", 100)
            v2 = YTVideo("v2", "Second", "Ch2", 200)
            v3 = YTVideo("v3", "Third", "Ch3", 300)
            v4 = YTVideo("v4", "Fourth", "Ch4", 400)

            store.record(v1)
            store.record(v2)
            store.record(v1)  # replay v1 -> moves to top
            self.assertEqual([v.video_id for v in store.list_items()], ["v1", "v2"])

            store.record(v3)
            store.record(v4)  # exceeds max_items=3 -> drops v2
            self.assertEqual([v.video_id for v in store.list_items()], ["v4", "v3", "v1"])

            # Reload from disk
            reloaded = HistoryStore(path, max_items=3)
            reloaded.load()
            self.assertEqual([v.video_id for v in reloaded.list_items()], ["v4", "v3", "v1"])


if __name__ == "__main__":
    unittest.main()
