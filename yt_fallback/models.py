"""Normalized internal models for the YouTube Fallback provider."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True, frozen=True)
class YTVideo:
    """Normalized metadata for a YouTube video."""

    video_id: str
    title: str
    channel: str
    duration: int
    thumbnail_url: str | None = None
    is_live: bool = False


@dataclass(slots=True, frozen=True)
class YTStreamInfo:
    """Extracted audio stream metadata from yt-dlp."""

    url: str
    ext: str
    acodec: str | None
    bit_rate: int | None
    duration: int | None
