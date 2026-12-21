"""YouTube Fallback Music Provider for Music Assistant."""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from music_assistant.models.music_provider import MusicProvider
from music_assistant_models.config_entries import ConfigEntry
from music_assistant_models.enums import (
    ConfigEntryType,
    ContentType,
    ImageType,
    MediaType,
    ProviderFeature,
    StreamType,
)
from music_assistant_models.errors import MediaNotFoundError
from music_assistant_models.media_items import (
    Artist,
    BrowseFolder,
    MediaItemImage,
    MediaItemType,
    ProviderMapping,
    SearchResults,
    Track,
    UniqueList,
)
from music_assistant_models.streamdetails import AudioFormat, StreamDetails

from .history import HistoryStore
from .models import YTVideo
from .search import MIN_DURATION_DEFAULT, get_video_metadata, search_videos
from .stream import LiveStreamNotSupportedError, StreamExtractionError, extract_stream_info

if TYPE_CHECKING:
    from music_assistant.mass import MusicAssistant
    from music_assistant.models import ProviderInstanceType
    from music_assistant_models.config_entries import ProviderConfig
    from music_assistant_models.provider import ProviderManifest

CONF_API_KEY = "api_key"
CONF_COOKIES = "cookies"
CONF_MIN_DURATION = "min_duration"

_CACHE_MAX_SIZE = 500
SUPPORTED_FEATURES = {
    ProviderFeature.SEARCH,
    ProviderFeature.BROWSE,
}


def _build_config_entries() -> tuple[ConfigEntry, ...]:
    """Return ConfigEntry definitions for this provider."""
    return (
        ConfigEntry(
            key=CONF_API_KEY,
            type=ConfigEntryType.SECURE_STRING,
            label="YouTube Data API v3 Key (Optional)",
            description=(
                "If provided, search uses the official YouTube Data API v3. "
                "Leave empty to use keyless InnerTube search."
            ),
            required=False,
        ),
        ConfigEntry(
            key=CONF_COOKIES,
            type=ConfigEntryType.SECURE_STRING,
            label="YouTube Cookies (Optional)",
            description=(
                "Netscape-format cookies.txt content passed to yt-dlp for stream extraction "
                "when bot-protection or age restrictions apply."
            ),
            required=False,
        ),
        ConfigEntry(
            key=CONF_MIN_DURATION,
            type=ConfigEntryType.INTEGER,
            label="Minimum Video Duration (seconds)",
            description=(
                "Videos shorter than this duration (e.g., YouTube Shorts) are filtered out "
                "from search results."
            ),
            default_value=MIN_DURATION_DEFAULT,
            required=False,
        ),
    )


async def get_config_entries(*args: object, **kwargs: object) -> tuple[ConfigEntry, ...]:
    """Return Config entries to setup this provider (module-level fallback)."""
    del args, kwargs
    return _build_config_entries()


async def setup(
    mass: MusicAssistant,
    manifest: ProviderManifest,
    config: ProviderConfig,
) -> ProviderInstanceType:
    """Initialize provider(instance) with given configuration."""
    return YTFallbackProvider(mass, manifest, config, SUPPORTED_FEATURES)


def _resolve_content_type(ext: str, acodec: str | None) -> ContentType:
    """Map yt-dlp ext/acodec to Music Assistant ContentType."""
    codec_hint = (acodec or "").lower()
    ext_hint = ext.lower()
    if "opus" in codec_hint or ext_hint == "webm":
        return ContentType.OPUS
    if "aac" in codec_hint or "mp4a" in codec_hint or ext_hint == "m4a":
        return ContentType.AAC
    if ext_hint:
        return ContentType.try_parse(ext_hint)
    return ContentType.UNKNOWN


class YTFallbackProvider(MusicProvider):
    """YouTube audio fallback provider for Music Assistant."""

    _api_key: str | None = None
    _cookies: str | None = None
    _min_duration: int = MIN_DURATION_DEFAULT
    _video_cache: OrderedDict[str, YTVideo]
    _history: HistoryStore

    def _resolve_history_path(self) -> Path:
        """Determine persistent file path for playback history."""
        storage_path = getattr(self.mass, "storage_path", None)
        if storage_path:
            return Path(str(storage_path)) / f"{self.instance_id}_history.json"
        return Path(__file__).resolve().parent / f"{self.instance_id}_history.json"

    async def get_config_entries(self) -> tuple[ConfigEntry, ...]:
        """Return Config entries to configure this provider."""
        return _build_config_entries()

    async def handle_async_init(self) -> None:
        """Handle async initialization of the provider."""
        raw_key = self.config.get_value(CONF_API_KEY)
        raw_cookies = self.config.get_value(CONF_COOKIES)
        raw_min_duration = self.config.get_value(CONF_MIN_DURATION)

        self._api_key = str(raw_key).strip() if raw_key else None
        self._cookies = str(raw_cookies).strip() if raw_cookies else None
        self._min_duration = (
            int(raw_min_duration)
            if isinstance(raw_min_duration, (int, float, str)) and str(raw_min_duration).isdigit()
            else MIN_DURATION_DEFAULT
        )
        self._video_cache = OrderedDict()
        self._history = HistoryStore(self._resolve_history_path())
        await asyncio.to_thread(self._history.load)

    def _cache_video(self, video: YTVideo) -> None:
        """Store video metadata in a bounded LRU cache."""
        self._video_cache[video.video_id] = video
        self._video_cache.move_to_end(video.video_id)
        while len(self._video_cache) > _CACHE_MAX_SIZE:
            self._video_cache.popitem(last=False)

    def _video_to_track(self, video: YTVideo) -> Track:
        """Convert normalized YTVideo metadata into a Music Assistant Track."""
        artist = Artist(
            item_id=video.channel,
            provider=self.instance_id,
            name=video.channel,
            provider_mappings={
                ProviderMapping(
                    item_id=video.channel,
                    provider_domain=self.domain,
                    provider_instance=self.instance_id,
                )
            },
        )
        track = Track(
            item_id=video.video_id,
            provider=self.instance_id,
            name=video.title,
            duration=video.duration,
            artists=UniqueList([artist]),
            provider_mappings={
                ProviderMapping(
                    item_id=video.video_id,
                    provider_domain=self.domain,
                    provider_instance=self.instance_id,
                    url=f"https://www.youtube.com/watch?v={video.video_id}",
                )
            },
        )
        if video.thumbnail_url:
            track.metadata.images = UniqueList(
                [
                    MediaItemImage(
                        type=ImageType.THUMB,
                        path=video.thumbnail_url,
                        provider=self.instance_id,
                        remotely_accessible=True,
                    )
                ]
            )
        return track

    async def search(
        self,
        search_query: str,
        media_types: list[MediaType],
        limit: int = 20,
    ) -> SearchResults:
        """Perform search on YouTube and return matching Track items."""
        result = SearchResults()
        if MediaType.TRACK not in media_types:
            return result

        videos = await search_videos(
            session=self.mass.http_session,
            query=search_query,
            api_key=self._api_key,
            limit=limit,
            min_duration=self._min_duration,
        )
        tracks: list[Track] = []
        for video in videos:
            self._cache_video(video)
            tracks.append(self._video_to_track(video))
        result.tracks = tracks
        return result

    async def get_track(self, prov_track_id: str) -> Track:
        """Get full track details for a YouTube video ID."""
        cached = self._video_cache.get(prov_track_id)
        if cached is not None:
            return self._video_to_track(cached)

        video = await get_video_metadata(
            session=self.mass.http_session,
            video_id=prov_track_id,
            api_key=self._api_key,
        )
        if video is None or video.is_live:
            raise MediaNotFoundError(f"YouTube video {prov_track_id} not found or is live")

        self._cache_video(video)
        return self._video_to_track(video)

    async def browse(self, path: str) -> Sequence[MediaItemType | BrowseFolder]:
        """Browse provider folders (History)."""
        subpath = path.split("://", 1)[1].strip("/") if "://" in path else path.strip("/")
        if subpath == "history":
            return [self._video_to_track(video) for video in self._history.list_items()]
        return [
            BrowseFolder(
                item_id="history",
                provider=self.instance_id,
                path=f"{self.instance_id}://history",
                name="History",
            )
        ]

    async def _record_history(self, video_id: str, fallback_duration: int | None) -> None:
        """Record a played video in persistent history."""
        video = self._video_cache.get(video_id)
        if video is None:
            try:
                video = await get_video_metadata(
                    session=self.mass.http_session,
                    video_id=video_id,
                    api_key=self._api_key,
                )
            except Exception:  # noqa: BLE001
                video = None
        if video is None:
            video = YTVideo(
                video_id=video_id,
                title=video_id,
                channel="YouTube",
                duration=fallback_duration or 0,
            )
        self._cache_video(video)
        await asyncio.to_thread(self._history.record, video)

    async def get_stream_details(
        self,
        item_id: str,
        media_type: MediaType = MediaType.TRACK,
    ) -> StreamDetails:
        """Extract playable audio stream details for a YouTube video ID."""
        del media_type
        try:
            stream_info = await asyncio.to_thread(
                extract_stream_info,
                item_id,
                self._cookies,
            )
        except (LiveStreamNotSupportedError, StreamExtractionError) as err:
            raise MediaNotFoundError(str(err)) from err

        await self._record_history(item_id, stream_info.duration)

        return StreamDetails(
            provider=self.instance_id,
            item_id=item_id,
            audio_format=AudioFormat(
                content_type=_resolve_content_type(stream_info.ext, stream_info.acodec),
                bit_rate=stream_info.bit_rate,
            ),
            media_type=MediaType.TRACK,
            stream_type=StreamType.HTTP,
            path=stream_info.url,
            duration=stream_info.duration,
            can_seek=True,
            allow_seek=True,
        )
