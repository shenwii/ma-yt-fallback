# ma-yt-fallback

English | [日本語](README.ja.md) | [简体中文](README.zh-CN.md)

YouTube audio fallback `MusicProvider` for **Music Assistant** (`yt_fallback`).

Designed for two primary use cases:
1. **Fallback music search**: Orchestrated by your MCP / Home Assistant search layer when Apple Music or local libraries return no results.
2. **Long-form non-music audio**: Bedtime stories, audiobooks, ASMR, and white noise from standard YouTube videos (which are often missing from YouTube Music).

## Features

- **Standard `MusicProvider`**: Implements `ProviderFeature.SEARCH`, `search()`, `get_track()`, and `get_stream_details()`.
- **Decoupled Search & Stream Extraction**:
  - **Search**: Uses **YouTube Data API v3** when `api_key` is configured, or falls back to keyless **InnerTube** search when `api_key` is empty.
  - **Stream Extraction**: Uses `yt-dlp` (executed via `asyncio.to_thread`) only when playback starts (`get_stream_details`).
- **Built-in Filtering**:
  - Always filters out live streams and upcoming premieres.
  - Filters out short clips (e.g., YouTube Shorts) shorter than `min_duration` (default `60` seconds).
- **Optional Cookies**: Accepts Netscape-format `cookies.txt` content in provider settings and passes it securely to `yt-dlp` via a temporary file.

## Configuration

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `api_key` | `secure_string` | `""` | Optional YouTube Data API v3 key. Leave empty to use keyless InnerTube search. |
| `cookies` | `secure_string` | `""` | Optional Netscape `cookies.txt` content for `yt-dlp`. |
| `min_duration` | `integer` | `60` | Minimum video duration in seconds (filters out Shorts). |

## Development & Testing

```bash
python3 -m unittest discover -s tests -v
```
