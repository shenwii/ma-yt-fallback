"""Unit tests for YTFallbackProvider."""

from __future__ import annotations

import sys
import types
import unittest
from dataclasses import dataclass, field
from enum import Enum
from typing import Any
from unittest.mock import AsyncMock, patch


def _install_music_assistant_stubs() -> None:
    """Install minimal stubs if music_assistant packages are not installed."""
    if "music_assistant" in sys.modules and "music_assistant_models" in sys.modules:
        return

    ma_models = types.ModuleType("music_assistant_models")

    # enums
    enums_mod = types.ModuleType("music_assistant_models.enums")

    class ConfigEntryType(Enum):
        STRING = "string"
        SECURE_STRING = "secure_string"
        INTEGER = "integer"

    class ContentType(Enum):
        AAC = "aac"
        OPUS = "opus"
        M4A = "m4a"
        UNKNOWN = "unknown"

        @classmethod
        def try_parse(cls, val: str) -> ContentType:
            for item in cls:
                if item.value == val.lower():
                    return item
            return cls.UNKNOWN

    class ImageType(Enum):
        THUMB = "thumb"

    class MediaType(Enum):
        TRACK = "track"
        ALBUM = "album"

    class ProviderFeature(Enum):
        SEARCH = "search"

    class StreamType(Enum):
        HTTP = "http"

    enums_mod.ConfigEntryType = ConfigEntryType  # type: ignore[attr-defined]
    enums_mod.ContentType = ContentType  # type: ignore[attr-defined]
    enums_mod.ImageType = ImageType  # type: ignore[attr-defined]
    enums_mod.MediaType = MediaType  # type: ignore[attr-defined]
    enums_mod.ProviderFeature = ProviderFeature  # type: ignore[attr-defined]
    enums_mod.StreamType = StreamType  # type: ignore[attr-defined]

    # config_entries
    cfg_mod = types.ModuleType("music_assistant_models.config_entries")

    @dataclass
    class ConfigEntry:
        key: str
        type: ConfigEntryType
        label: str = ""
        description: str = ""
        default_value: Any = None
        required: bool = True

    cfg_mod.ConfigEntry = ConfigEntry  # type: ignore[attr-defined]

    # errors
    err_mod = types.ModuleType("music_assistant_models.errors")

    class MediaNotFoundError(Exception):
        pass

    err_mod.MediaNotFoundError = MediaNotFoundError  # type: ignore[attr-defined]

    # media_items
    media_mod = types.ModuleType("music_assistant_models.media_items")

    class UniqueList(list):  # type: ignore[type-arg]
        pass

    @dataclass
    class MediaItemMetadata:
        images: Any = None

    @dataclass
    class MediaItemImage:
        type: ImageType
        path: str
        provider: str
        remotely_accessible: bool = True

    @dataclass
    class ProviderMapping:
        item_id: str
        provider_domain: str
        provider_instance: str
        url: str | None = None

        def __hash__(self) -> int:
            return hash((self.item_id, self.provider_domain, self.provider_instance))

    @dataclass
    class Artist:
        item_id: str
        provider: str
        name: str
        provider_mappings: set[ProviderMapping] = field(default_factory=set)

    @dataclass
    class Track:
        item_id: str
        provider: str
        name: str
        duration: int = 0
        artists: Any = field(default_factory=UniqueList)
        provider_mappings: set[ProviderMapping] = field(default_factory=set)
        metadata: MediaItemMetadata = field(default_factory=MediaItemMetadata)

    @dataclass
    class SearchResults:
        tracks: list[Track] = field(default_factory=list)

    media_mod.Artist = Artist  # type: ignore[attr-defined]
    media_mod.MediaItemImage = MediaItemImage  # type: ignore[attr-defined]
    media_mod.ProviderMapping = ProviderMapping  # type: ignore[attr-defined]
    media_mod.SearchResults = SearchResults  # type: ignore[attr-defined]
    media_mod.Track = Track  # type: ignore[attr-defined]
    media_mod.UniqueList = UniqueList  # type: ignore[attr-defined]

    # streamdetails
    stream_mod = types.ModuleType("music_assistant_models.streamdetails")

    @dataclass
    class AudioFormat:
        content_type: ContentType
        bit_rate: int | None = None

    @dataclass
    class StreamDetails:
        provider: str
        item_id: str
        audio_format: AudioFormat
        media_type: MediaType
        stream_type: StreamType
        path: str
        duration: int | None = None
        can_seek: bool = True
        allow_seek: bool = True

    stream_mod.AudioFormat = AudioFormat  # type: ignore[attr-defined]
    stream_mod.StreamDetails = StreamDetails  # type: ignore[attr-defined]

    # music_assistant.models.music_provider
    ma_pkg = types.ModuleType("music_assistant")
    ma_models_pkg = types.ModuleType("music_assistant.models")
    ma_mp_mod = types.ModuleType("music_assistant.models.music_provider")

    class MusicProvider:
        def __init__(
            self,
            mass: Any,
            manifest: Any,
            config: Any,
            supported_features: set[Any],
        ) -> None:
            self.mass = mass
            self.manifest = manifest
            self.config = config
            self.supported_features = supported_features
            self.instance_id = getattr(config, "instance_id", "yt_fallback_1")
            self.domain = getattr(manifest, "domain", "yt_fallback")

    ma_mp_mod.MusicProvider = MusicProvider  # type: ignore[attr-defined]

    sys.modules["music_assistant_models"] = ma_models
    sys.modules["music_assistant_models.enums"] = enums_mod
    sys.modules["music_assistant_models.config_entries"] = cfg_mod
    sys.modules["music_assistant_models.errors"] = err_mod
    sys.modules["music_assistant_models.media_items"] = media_mod
    sys.modules["music_assistant_models.streamdetails"] = stream_mod
    sys.modules["music_assistant"] = ma_pkg
    sys.modules["music_assistant.models"] = ma_models_pkg
    sys.modules["music_assistant.models.music_provider"] = ma_mp_mod


_install_music_assistant_stubs()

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
        cfg = _FakeConfig({CONF_COOKIES: "cookie-content"})
        provider = YTFallbackProvider(_FakeMass(), _FakeManifest(), cfg, set())
        await provider.handle_async_init()

        fake_stream = YTStreamInfo(
            url="https://audio.example/stream.webm",
            ext="webm",
            acodec="opus",
            bit_rate=160,
            duration=600,
        )
        with patch("yt_fallback.extract_stream_info", return_value=fake_stream):
            details = await provider.get_stream_details("vid_1")
            self.assertEqual(details.path, "https://audio.example/stream.webm")
            self.assertEqual(details.audio_format.content_type, ContentType.OPUS)
            self.assertEqual(details.audio_format.bit_rate, 160)
            self.assertTrue(details.can_seek)

    def test_resolve_content_type(self) -> None:
        self.assertEqual(_resolve_content_type("webm", "opus"), ContentType.OPUS)
        self.assertEqual(_resolve_content_type("m4a", "mp4a.40.2"), ContentType.AAC)
        self.assertEqual(_resolve_content_type("", None), ContentType.UNKNOWN)


if __name__ == "__main__":
    unittest.main()
