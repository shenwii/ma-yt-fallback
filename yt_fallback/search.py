"""YouTube search and metadata client (Data API v3 + keyless InnerTube fallback)."""

from __future__ import annotations

import logging
import re
from typing import Any

from .models import YTVideo

LOGGER = logging.getLogger(__name__)

YOUTUBE_DATA_API_BASE = "https://www.googleapis.com/youtube/v3"
INNERTUBE_API_BASE = "https://www.youtube.com/youtubei/v1"
INNERTUBE_CLIENT_CONTEXT: dict[str, Any] = {
    "client": {
        "clientName": "WEB",
        "clientVersion": "2.20241201.00.00",
        "hl": "en",
        "gl": "US",
    }
}

MIN_DURATION_DEFAULT = 60
_ISO_DURATION_RE = re.compile(
    r"^PT(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?$"
)


def parse_iso8601_duration(duration_str: str) -> int:
    """Parse an ISO-8601 duration string (e.g. 'PT1H2M30S') into seconds."""
    if not duration_str:
        return 0
    match = _ISO_DURATION_RE.match(duration_str.strip())
    if not match:
        return 0
    hours = int(match.group("hours") or 0)
    minutes = int(match.group("minutes") or 0)
    seconds = int(match.group("seconds") or 0)
    return hours * 3600 + minutes * 60 + seconds


def parse_text_duration(duration_str: str) -> int:
    """Parse a colon-separated duration string (e.g. '3:45' or '1:02:30') into seconds."""
    if not duration_str:
        return 0
    parts = duration_str.strip().split(":")
    if not all(part.isdigit() for part in parts):
        return 0
    total = 0
    for part in parts:
        total = total * 60 + int(part)
    return total


def filter_videos(
    videos: list[YTVideo],
    min_duration: int = MIN_DURATION_DEFAULT,
    limit: int | None = None,
) -> list[YTVideo]:
    """Filter out live streams and videos shorter than min_duration."""
    filtered = [
        video
        for video in videos
        if not video.is_live and video.duration > 0 and video.duration >= min_duration
    ]
    if limit is not None and limit >= 0:
        return filtered[:limit]
    return filtered


def _pick_best_thumbnail(thumbnails: dict[str, Any] | list[dict[str, Any]] | None) -> str | None:
    """Pick the highest-resolution thumbnail URL from Data API dict or InnerTube list."""
    if not thumbnails:
        return None
    if isinstance(thumbnails, dict):
        for key in ("maxres", "standard", "high", "medium", "default"):
            entry = thumbnails.get(key)
            if isinstance(entry, dict) and entry.get("url"):
                return str(entry["url"])
        return None
    best = max(
        (t for t in thumbnails if isinstance(t, dict) and t.get("url")),
        key=lambda t: int(t.get("width", 0)) * int(t.get("height", 0)),
        default=None,
    )
    return str(best["url"]) if best else None


def _runs_to_text(obj: dict[str, Any] | None) -> str:
    """Extract plain text from an InnerTube text object ('simpleText' or 'runs')."""
    if not isinstance(obj, dict):
        return ""
    if "simpleText" in obj:
        return str(obj["simpleText"])
    runs = obj.get("runs")
    if isinstance(runs, list):
        return "".join(str(r.get("text", "")) for r in runs if isinstance(r, dict))
    return ""


def _is_innertube_live(renderer: dict[str, Any]) -> bool:
    """Return True if an InnerTube videoRenderer represents a live or upcoming stream."""
    for badge in renderer.get("badges") or []:
        badge_renderer = badge.get("metadataBadgeRenderer", {})
        style = badge_renderer.get("style", "")
        label = str(badge_renderer.get("label", "")).upper()
        if style == "BADGE_STYLE_TYPE_LIVE_NOW" or "LIVE" in label:
            return True

    for overlay in renderer.get("thumbnailOverlays") or []:
        status = overlay.get("thumbnailOverlayTimeStatusRenderer", {})
        if status.get("style") == "LIVE":
            return True

    if "upcomingEventData" in renderer:
        return True

    # Normal VOD videos always include lengthText; live streams do not.
    return "lengthText" not in renderer


def _parse_api_video_item(item: dict[str, Any]) -> YTVideo | None:
    """Parse a YouTube Data API v3 'videos' resource item into YTVideo."""
    video_id = item.get("id")
    if not isinstance(video_id, str) or not video_id:
        return None

    snippet = item.get("snippet") or {}
    content_details = item.get("contentDetails") or {}
    live_details = item.get("liveStreamingDetails") or {}

    live_status = snippet.get("liveBroadcastContent", "none")
    is_active_live = bool(
        live_status in ("live", "upcoming")
        or (live_details.get("actualStartTime") and not live_details.get("actualEndTime"))
    )

    duration = parse_iso8601_duration(str(content_details.get("duration", "")))
    return YTVideo(
        video_id=video_id,
        title=str(snippet.get("title", "")),
        channel=str(snippet.get("channelTitle", "")),
        duration=duration,
        thumbnail_url=_pick_best_thumbnail(snippet.get("thumbnails")),
        is_live=is_active_live,
    )


async def search_youtube_api(
    session: Any,
    query: str,
    api_key: str,
    limit: int = 20,
    min_duration: int = MIN_DURATION_DEFAULT,
) -> list[YTVideo]:
    """Search YouTube using the official YouTube Data API v3."""
    max_results = min(max(limit * 2, 10), 50)
    search_params = {
        "part": "snippet",
        "type": "video",
        "q": query,
        "maxResults": max_results,
        "key": api_key,
    }
    async with session.get(f"{YOUTUBE_DATA_API_BASE}/search", params=search_params) as resp:
        resp.raise_for_status()
        search_data = await resp.json()

    video_ids: list[str] = []
    for item in search_data.get("items") or []:
        snippet = item.get("snippet") or {}
        if snippet.get("liveBroadcastContent", "none") in ("live", "upcoming"):
            continue
        vid = (item.get("id") or {}).get("videoId")
        if isinstance(vid, str) and vid:
            video_ids.append(vid)

    if not video_ids:
        return []

    videos_params = {
        "part": "snippet,contentDetails,liveStreamingDetails",
        "id": ",".join(video_ids),
        "key": api_key,
    }
    async with session.get(f"{YOUTUBE_DATA_API_BASE}/videos", params=videos_params) as resp:
        resp.raise_for_status()
        videos_data = await resp.json()

    parsed: list[YTVideo] = []
    for item in videos_data.get("items") or []:
        video = _parse_api_video_item(item)
        if video is not None:
            parsed.append(video)

    return filter_videos(parsed, min_duration=min_duration, limit=limit)


def _extract_innertube_renderers(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract videoRenderer dicts from an InnerTube /search response."""
    renderers: list[dict[str, Any]] = []
    sections = (
        data.get("contents", {})
        .get("twoColumnSearchResultsRenderer", {})
        .get("primaryContents", {})
        .get("sectionListRenderer", {})
        .get("contents", [])
    )
    for section in sections:
        item_section = section.get("itemSectionRenderer")
        if not isinstance(item_section, dict):
            continue
        for item in item_section.get("contents") or []:
            renderer = item.get("videoRenderer")
            if isinstance(renderer, dict):
                renderers.append(renderer)
    return renderers


async def search_innertube(
    session: Any,
    query: str,
    limit: int = 20,
    min_duration: int = MIN_DURATION_DEFAULT,
) -> list[YTVideo]:
    """Search YouTube using the keyless InnerTube WEB search endpoint."""
    payload = {
        "context": INNERTUBE_CLIENT_CONTEXT,
        "query": query,
    }
    headers = {
        "Content-Type": "application/json",
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
    }
    async with session.post(
        f"{INNERTUBE_API_BASE}/search",
        params={"prettyPrint": "false"},
        json=payload,
        headers=headers,
    ) as resp:
        resp.raise_for_status()
        data = await resp.json()

    parsed: list[YTVideo] = []
    for renderer in _extract_innertube_renderers(data):
        video_id = renderer.get("videoId")
        if not isinstance(video_id, str) or not video_id:
            continue

        is_live = _is_innertube_live(renderer)
        duration = parse_text_duration(_runs_to_text(renderer.get("lengthText")))
        title = _runs_to_text(renderer.get("title"))
        channel = _runs_to_text(renderer.get("ownerText")) or _runs_to_text(
            renderer.get("longBylineText")
        )
        thumbnails = (renderer.get("thumbnail") or {}).get("thumbnails")

        parsed.append(
            YTVideo(
                video_id=video_id,
                title=title,
                channel=channel or "YouTube",
                duration=duration,
                thumbnail_url=_pick_best_thumbnail(thumbnails),
                is_live=is_live,
            )
        )

    return filter_videos(parsed, min_duration=min_duration, limit=limit)


async def search_videos(
    session: Any,
    query: str,
    api_key: str | None = None,
    limit: int = 20,
    min_duration: int = MIN_DURATION_DEFAULT,
) -> list[YTVideo]:
    """Search YouTube videos using Data API v3 if api_key is set, else InnerTube."""
    cleaned_key = (api_key or "").strip()
    if cleaned_key:
        LOGGER.debug("Searching YouTube via Data API v3 for query=%r", query)
        return await search_youtube_api(
            session=session,
            query=query,
            api_key=cleaned_key,
            limit=limit,
            min_duration=min_duration,
        )

    LOGGER.debug("Searching YouTube via InnerTube fallback for query=%r", query)
    return await search_innertube(
        session=session,
        query=query,
        limit=limit,
        min_duration=min_duration,
    )


async def get_video_metadata(
    session: Any,
    video_id: str,
    api_key: str | None = None,
) -> YTVideo | None:
    """Fetch single video metadata via Data API v3 or InnerTube /player."""
    cleaned_key = (api_key or "").strip()
    if cleaned_key:
        params = {
            "part": "snippet,contentDetails,liveStreamingDetails",
            "id": video_id,
            "key": cleaned_key,
        }
        async with session.get(f"{YOUTUBE_DATA_API_BASE}/videos", params=params) as resp:
            resp.raise_for_status()
            data = await resp.json()
        items = data.get("items") or []
        return _parse_api_video_item(items[0]) if items else None

    payload = {
        "context": INNERTUBE_CLIENT_CONTEXT,
        "videoId": video_id,
    }
    async with session.post(
        f"{INNERTUBE_API_BASE}/player",
        params={"prettyPrint": "false"},
        json=payload,
    ) as resp:
        resp.raise_for_status()
        data = await resp.json()

    details = data.get("videoDetails")
    if not isinstance(details, dict) or not details.get("videoId"):
        return None

    return YTVideo(
        video_id=str(details["videoId"]),
        title=str(details.get("title", "")),
        channel=str(details.get("author", "YouTube")),
        duration=int(details.get("lengthSeconds") or 0),
        thumbnail_url=_pick_best_thumbnail((details.get("thumbnail") or {}).get("thumbnails")),
        is_live=bool(details.get("isLiveContent") and details.get("isLive")),
    )
