# ma-yt-fallback

[English](README.md) | 日本語 | [简体中文](README.zh-CN.md)

**Music Assistant** 向けの YouTube 音声フォールバック `MusicProvider` プラグイン（`yt_fallback`）です。

主に以下の 2 つの用途を想定しています：
1. **音楽検索のフォールバック**：Apple Music やローカルライブラリで曲が見つからない場合に、MCP や Home Assistant 側の検索レイヤーからフォールバック先として利用する。
2. **長尺の非音楽コンテンツ再生**：YouTube Music には登録されていない、通常の YouTube 動画上の寝かしつけ用ストーリー、オーディオブック、ASMR、環境音などを再生する。

## 主な機能

- **標準 `MusicProvider` 実装**：`ProviderFeature.SEARCH`、`search()`、`get_track()`、`get_stream_details()` を実装しています。
- **検索とストリーム抽出の分離**：
  - **検索**：`api_key` が設定されている場合は **YouTube Data API v3** を使用し、未設定の場合は API キー不要の **InnerTube** 検索へ自動的にフォールバックします。
  - **ストリーム抽出**：再生開始時（`get_stream_details`）にのみ `asyncio.to_thread` 経由で `yt-dlp` を実行し、音声ストリームを取得します。
- **自動フィルタリング**：
  - ライブ配信および配信予定のプレミア公開を常に除外します。
  - `min_duration`（デフォルト `60` 秒）未満のショート動画（YouTube Shorts など）を除外します。
- **Cookies 対応（任意）**：設定画面から Netscape 形式（`cookies.txt`）の内容を入力でき、一時ファイル経由で安全に `yt-dlp` へ渡します。

## 設定項目

| キー | 型 | デフォルト値 | 説明 |
| --- | --- | --- | --- |
| `api_key` | `secure_string` | `""` | 任意の YouTube Data API v3 キー。空欄の場合はキー不要の InnerTube 検索を使用します。 |
| `cookies` | `secure_string` | `""` | 任意の Netscape 形式 `cookies.txt` の内容（`yt-dlp` 用）。 |
| `min_duration` | `integer` | `60` | 最小動画再生時間（秒）。ショート動画の除外に使用します。 |

## 開発とテスト

```bash
python3 -m unittest discover -s tests -v
```
