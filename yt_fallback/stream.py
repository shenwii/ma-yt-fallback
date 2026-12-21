"""Audio stream extraction via yt-dlp."""

from __future__ import annotations

import os
import tempfile
from typing import Any

from .models import YTStreamInfo


class LiveStreamNotSupportedError(ValueError):
    """Raised when attempting to extract a live stream."""


class StreamExtractionError(RuntimeError):
    """Raised when yt-dlp cannot extract a playable audio stream."""


def extract_stream_info(
    video_id: str,
    cookies_text: str | None = None,
) -> YTStreamInfo:
    """Extract the best audio stream URL and metadata for a YouTube video using yt-dlp.

    This function is synchronous and should be executed via asyncio.to_thread().
    """
    import yt_dlp  # noqa: PLC0415

    cookie_path: str | None = None
    cleaned_cookies = (cookies_text or "").strip()
    if cleaned_cookies:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            suffix=".txt",
            delete=False,
        ) as tmp:
            tmp.write(cleaned_cookies)
            tmp.write("\n")
            cookie_path = tmp.name

    ydl_opts: dict[str, Any] = {
        "format": "bestaudio[ext=m4a]/bestaudio[ext=webm]/bestaudio/best",
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "extract_flat": False,
    }
    if cookie_path:
        ydl_opts["cookiefile"] = cookie_path

    url = f"https://www.youtube.com/watch?v={video_id}"
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as err:
        raise StreamExtractionError(f"yt-dlp failed for {video_id}: {err}") from err
    finally:
        if cookie_path and os.path.exists(cookie_path):
            os.unlink(cookie_path)

    if not isinstance(info, dict):
        raise StreamExtractionError(f"yt-dlp returned no metadata for {video_id}")

    if info.get("is_live"):
        raise LiveStreamNotSupportedError(f"Live stream {video_id} is not supported")

    stream_url = info.get("url")
    if not isinstance(stream_url, str) or not stream_url:
        raise StreamExtractionError(f"No stream URL found for {video_id}")

    abr = info.get("abr")
    bit_rate = int(abr) if isinstance(abr, (int, float)) and abr > 0 else None
    raw_duration = info.get("duration")
    duration = int(raw_duration) if isinstance(raw_duration, (int, float)) else None

    return YTStreamInfo(
        url=stream_url,
        ext=str(info.get("ext") or ""),
        acodec=str(info["acodec"]) if info.get("acodec") else None,
        bit_rate=bit_rate,
        duration=duration,
    )
