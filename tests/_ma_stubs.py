"""Lightweight stubs for music_assistant packages when running tests standalone."""

from __future__ import annotations

import sys
import types
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


def install_music_assistant_stubs() -> None:
    """Install minimal stubs if music_assistant packages are not installed."""
    if "music_assistant" in sys.modules and "music_assistant_models" in sys.modules:
        return

    ma_models = types.ModuleType("music_assistant_models")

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
        BROWSE = "browse"

    class StreamType(Enum):
        HTTP = "http"

    enums_mod.ConfigEntryType = ConfigEntryType  # type: ignore[attr-defined]
    enums_mod.ContentType = ContentType  # type: ignore[attr-defined]
    enums_mod.ImageType = ImageType  # type: ignore[attr-defined]
    enums_mod.MediaType = MediaType  # type: ignore[attr-defined]
    enums_mod.ProviderFeature = ProviderFeature  # type: ignore[attr-defined]
    enums_mod.StreamType = StreamType  # type: ignore[attr-defined]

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

    err_mod = types.ModuleType("music_assistant_models.errors")

    class MediaNotFoundError(Exception):
        pass

    err_mod.MediaNotFoundError = MediaNotFoundError  # type: ignore[attr-defined]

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
    class BrowseFolder:
        item_id: str
        provider: str
        path: str
        name: str

    @dataclass
    class SearchResults:
        tracks: list[Track] = field(default_factory=list)

    media_mod.Artist = Artist  # type: ignore[attr-defined]
    media_mod.BrowseFolder = BrowseFolder  # type: ignore[attr-defined]
    media_mod.MediaItemImage = MediaItemImage  # type: ignore[attr-defined]
    media_mod.MediaItemType = Track  # type: ignore[attr-defined]
    media_mod.ProviderMapping = ProviderMapping  # type: ignore[attr-defined]
    media_mod.SearchResults = SearchResults  # type: ignore[attr-defined]
    media_mod.Track = Track  # type: ignore[attr-defined]
    media_mod.UniqueList = UniqueList  # type: ignore[attr-defined]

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
