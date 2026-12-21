# ma-yt-fallback

[English](README.md) | [日本語](README.ja.md) | 简体中文

适用于 **Music Assistant** 的 YouTube 音频兜底 `MusicProvider` 插件（`yt_fallback`）。

主要面向以下两个场景：
1. **音乐搜索兜底**：当 Apple Music 或本地曲库中搜不到内容时，由 MCP 或 Home Assistant 搜索层调用本插件作为兜底音源。
2. **长音频与非音乐内容**：播放普通 YouTube 视频中的睡前故事、儿童故事、有声书、ASMR、白噪音等内容（这些内容通常不在 YouTube Music 曲库中）。

## 功能特性

- **标准 `MusicProvider` 接口**：完整实现 `ProviderFeature.SEARCH`、`search()`、`get_track()` 与 `get_stream_details()`。
- **搜索与流提取解耦**：
  - **搜索阶段**：配置了 `api_key` 时使用 **YouTube Data API v3**；留空时自动降级为免密钥的 **InnerTube** 搜索。
  - **流提取阶段**：仅在实际播放时（`get_stream_details`）通过 `asyncio.to_thread` 调用 `yt-dlp` 提取最优音频流，不阻塞事件循环。
- **视频自动过滤**：
  - 默认直接过滤所有直播流及未开播的预告视频。
  - 过滤时长小于 `min_duration`（默认 `60` 秒）的短视频（如 YouTube Shorts）。
- **可选 Cookies 支持**：支持在插件配置中填入 Netscape 格式的 `cookies.txt` 内容，提取时通过临时文件安全传递给 `yt-dlp`。

## 配置说明

| 配置项 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `api_key` | `secure_string` | `""` | 可选的 YouTube Data API v3 密钥；留空则使用免密钥 InnerTube 搜索。 |
| `cookies` | `secure_string` | `""` | 可选的 Netscape 格式 `cookies.txt` 内容，供 `yt-dlp` 使用。 |
| `min_duration` | `integer` | `60` | 最短视频时长（秒），用于过滤短视频。 |

## 开发与测试

```bash
python3 -m unittest discover -s tests -v
```
