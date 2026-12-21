"""Unit tests for YTFallbackProvider."""

from __future__ import annotations

import tempfile
import unittest
from typing import Any
from unittest.mock import AsyncMock, patch

from tests._ma_stubs import install_music_assistant_stubs

install_music_assistant_stubs()

from music_assistant_models.enums import ContentType, MediaType  # noqa: E402
from music_assistant_models.errors import MediaNotFoundError  # noqa: E402
from yt_fallback import (  # noqa: E402
    CONF_API_KEY,
    CONF_COOKIES,
    CONF_MIN_DURATION,
    YTFallbackProvider,
    _resolve_content_type,
    setup,
)
from yt_fallback.models import YTStreamInfo, YTVideo  # noqa: E402


class _FakeConfig:
    instance_id = "yt_fallback_test"

    def __init__(self, values: dict[str, Any] | None = None) -> None:
        self._values = values or {}

    def get_value(self, key: str) -> Any:
        return self._values.get(key)


class _FakeManifest:
    domain = "yt_fallback"


class _FakeMass:
    http_session = object()

    def __init__(self, storage_path: str | None = None) -> None:
        self.storage_path = storage_path


class TestProvider(unittest.IsolatedAsyncioTestCase):
    async def test_setup_and_config_entries(self) -> None:
        mass = _FakeMass()
        provider = await setup(mass, _FakeManifest(), _FakeConfig())  # type: ignore[arg-type]
        self.assertIsInstance(provider, YTFallbackProvider)

        entries = await provider.get_config_entries()
        keys = [e.key for e in entries]
        self.assertEqual(keys, [CONF_API_KEY, CONF_COOKIES, CONF_MIN_DURATION])

    async def test_search_and_get_track_cache(self) -> None:
        cfg = _FakeConfig({CONF_API_KEY: "key123", CONF_MIN_DURATION: 90})
        provider = YTFallbackProvider(_FakeMass(), _FakeManifest(), cfg, set())
        await provider.handle_async_init()

        fake_video = YTVideo(
            video_id="vid_1",
            title="Bedtime Story",
            channel="Story Channel",
            duration=600,
            thumbnail_url="https://img/vid_1.jpg",
        )
        with patch("yt_fallback.search_videos", new=AsyncMock(return_value=[fake_video])) as mock_search:
            res = await provider.search("bedtime", [MediaType.TRACK], limit=5)
            self.assertEqual(len(res.tracks), 1)
            self.assertEqual(res.tracks[0].item_id, "vid_1")
            mock_search.assert_awaited_once()

            # Non-track search returns empty without calling search_videos
            empty = await provider.search("bedtime", [MediaType.ALBUM], limit=5)
            self.assertEqual(len(empty.tracks), 0)

        # Cached get_track should not call get_video_metadata
        with patch("yt_fallback.get_video_metadata", new=AsyncMock()) as mock_meta:
            track = await provider.get_track("vid_1")
            self.assertEqual(track.name, "Bedtime Story")
            mock_meta.assert_not_called()

    async def test_get_track_not_found_raises(self) -> None:
        provider = YTFallbackProvider(_FakeMass(), _FakeManifest(), _FakeConfig(), set())
        await provider.handle_async_init()

        with patch("yt_fallback.get_video_metadata", new=AsyncMock(return_value=None)):
            with self.assertRaises(MediaNotFoundError):
                await provider.get_track("missing_id")

    async def test_get_stream_details(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg = _FakeConfig({CONF_COOKIES: "cookie-content"})
            provider = YTFallbackProvider(_FakeMass(tmpdir), _FakeManifest(), cfg, set())
            await provider.handle_async_init()

            fake_stream = YTStreamInfo(
                url="https://audio.example/stream.webm",
                ext="webm",
                acodec="opus",
                bit_rate=160,
                duration=600,
            )
            fake_video = YTVideo("vid_1", "Sleep Story", "Storyteller", 600)
            with (
                patch("yt_fallback.extract_stream_info", return_value=fake_stream),
                patch("yt_fallback.get_video_metadata", new=AsyncMock(return_value=fake_video)),
            ):
                details = await provider.get_stream_details("vid_1")
                self.assertEqual(details.path, "https://audio.example/stream.webm")
                self.assertEqual(details.audio_format.content_type, ContentType.OPUS)
                self.assertEqual(details.audio_format.bit_rate, 160)
                self.assertTrue(details.can_seek)

            root_items = await provider.browse("yt_fallback_test://")
            self.assertEqual(len(root_items), 1)
            self.assertEqual(root_items[0].item_id, "history")

            history_items = await provider.browse("yt_fallback_test://history")
            self.assertEqual(len(history_items), 1)
            self.assertEqual(history_items[0].item_id, "vid_1")
            self.assertEqual(history_items[0].name, "Sleep Story")

    def test_resolve_content_type(self) -> None:
        self.assertEqual(_resolve_content_type("webm", "opus"), ContentType.OPUS)
        self.assertEqual(_resolve_content_type("m4a", "mp4a.40.2"), ContentType.AAC)
        self.assertEqual(_resolve_content_type("", None), ContentType.UNKNOWN)


if __name__ == "__main__":
    unittest.main()
