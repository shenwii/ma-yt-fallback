"""Unit tests for yt_fallback.search."""

from __future__ import annotations

import unittest
from typing import Any

from yt_fallback.models import YTVideo
from yt_fallback.search import (
    filter_videos,
    get_video_metadata,
    parse_iso8601_duration,
    parse_text_duration,
    search_innertube,
    search_videos,
    search_youtube_api,
)


class _FakeResponse:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._payload = payload

    def raise_for_status(self) -> None:
        return None

    async def json(self) -> dict[str, Any]:
        return self._payload

    async def __aenter__(self) -> _FakeResponse:
        return self

    async def __aexit__(self, *args: object) -> None:
        return None


class _FakeSession:
    def __init__(self, responses: list[dict[str, Any]]) -> None:
        self._responses = list(responses)
        self.calls: list[tuple[str, str, dict[str, Any]]] = []

    def get(self, url: str, **kwargs: Any) -> _FakeResponse:
        self.calls.append(("GET", url, kwargs))
        return _FakeResponse(self._responses.pop(0))

    def post(self, url: str, **kwargs: Any) -> _FakeResponse:
        self.calls.append(("POST", url, kwargs))
        return _FakeResponse(self._responses.pop(0))


class TestDurationAndFiltering(unittest.TestCase):
    def test_parse_iso8601_duration(self) -> None:
        self.assertEqual(parse_iso8601_duration("PT45S"), 45)
        self.assertEqual(parse_iso8601_duration("PT3M5S"), 185)
        self.assertEqual(parse_iso8601_duration("PT1H2M30S"), 3750)
        self.assertEqual(parse_iso8601_duration("PT2H"), 7200)
        self.assertEqual(parse_iso8601_duration("invalid"), 0)
        self.assertEqual(parse_iso8601_duration(""), 0)

    def test_parse_text_duration(self) -> None:
        self.assertEqual(parse_text_duration("0:45"), 45)
        self.assertEqual(parse_text_duration("3:45"), 225)
        self.assertEqual(parse_text_duration("1:02:30"), 3750)
        self.assertEqual(parse_text_duration("LIVE"), 0)
        self.assertEqual(parse_text_duration(""), 0)

    def test_filter_videos_removes_live_and_short(self) -> None:
        videos = [
            YTVideo("v1", "Short clip", "ch", duration=59, is_live=False),
            YTVideo("v2", "Live stream", "ch", duration=600, is_live=True),
            YTVideo("v3", "Zero duration", "ch", duration=0, is_live=False),
            YTVideo("v4", "Bedtime story", "ch", duration=900, is_live=False),
            YTVideo("v5", "Exact 60s", "ch", duration=60, is_live=False),
        ]
        filtered = filter_videos(videos, min_duration=60, limit=10)
        self.assertEqual([v.video_id for v in filtered], ["v4", "v5"])

        limited = filter_videos(videos, min_duration=60, limit=1)
        self.assertEqual([v.video_id for v in limited], ["v4"])


class TestSearchClients(unittest.IsolatedAsyncioTestCase):
    async def test_search_youtube_api_filters_live_and_shorts(self) -> None:
        search_resp = {
            "items": [
                {"id": {"videoId": "live1"}, "snippet": {"liveBroadcastContent": "live"}},
                {"id": {"videoId": "short1"}, "snippet": {"liveBroadcastContent": "none"}},
                {"id": {"videoId": "story1"}, "snippet": {"liveBroadcastContent": "none"}},
            ]
        }
        videos_resp = {
            "items": [
                {
                    "id": "short1",
                    "snippet": {"title": "Short", "channelTitle": "Ch1", "thumbnails": {}},
                    "contentDetails": {"duration": "PT30S"},
                },
                {
                    "id": "story1",
                    "snippet": {
                        "title": "Sleep Story",
                        "channelTitle": "StoryChannel",
                        "thumbnails": {"high": {"url": "https://img/story1.jpg"}},
                    },
                    "contentDetails": {"duration": "PT15M20S"},
                },
            ]
        }
        session = _FakeSession([search_resp, videos_resp])
        results = await search_youtube_api(session, "sleep story", api_key="test-key", limit=10)

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].video_id, "story1")
        self.assertEqual(results[0].duration, 920)
        self.assertEqual(results[0].thumbnail_url, "https://img/story1.jpg")
        self.assertEqual(len(session.calls), 2)

    async def test_search_innertube_filters_live_and_shorts(self) -> None:
        innertube_resp = {
            "contents": {
                "twoColumnSearchResultsRenderer": {
                    "primaryContents": {
                        "sectionListRenderer": {
                            "contents": [
                                {
                                    "itemSectionRenderer": {
                                        "contents": [
                                            {
                                                "videoRenderer": {
                                                    "videoId": "live_yt",
                                                    "title": {"runs": [{"text": "24/7 Lofi Live"}]},
                                                    "ownerText": {"runs": [{"text": "Lofi"}]},
                                                    "badges": [
                                                        {
                                                            "metadataBadgeRenderer": {
                                                                "style": "BADGE_STYLE_TYPE_LIVE_NOW"
                                                            }
                                                        }
                                                    ],
                                                }
                                            },
                                            {
                                                "videoRenderer": {
                                                    "videoId": "short_yt",
                                                    "title": {"runs": [{"text": "Quick Clip"}]},
                                                    "ownerText": {"runs": [{"text": "Clips"}]},
                                                    "lengthText": {"simpleText": "0:45"},
                                                }
                                            },
                                            {
                                                "videoRenderer": {
                                                    "videoId": "vod_yt",
                                                    "title": {"runs": [{"text": "Bedtime Story"}]},
                                                    "ownerText": {"runs": [{"text": "Storyteller"}]},
                                                    "lengthText": {"simpleText": "12:34"},
                                                    "thumbnail": {
                                                        "thumbnails": [
                                                            {
                                                                "url": "https://img/low.jpg",
                                                                "width": 120,
                                                                "height": 90,
                                                            },
                                                            {
                                                                "url": "https://img/high.jpg",
                                                                "width": 480,
                                                                "height": 360,
                                                            },
                                                        ]
                                                    },
                                                }
                                            },
                                        ]
                                    }
                                }
                            ]
                        }
                    }
                }
            }
        }
        session = _FakeSession([innertube_resp])
        results = await search_innertube(session, "bedtime story", limit=10)

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].video_id, "vod_yt")
        self.assertEqual(results[0].title, "Bedtime Story")
        self.assertEqual(results[0].channel, "Storyteller")
        self.assertEqual(results[0].duration, 754)
        self.assertEqual(results[0].thumbnail_url, "https://img/high.jpg")

    async def test_search_videos_routes_by_api_key(self) -> None:
        session_no_key = _FakeSession([{"contents": {}}])
        await search_videos(session_no_key, "q", api_key="")
        self.assertEqual(session_no_key.calls[0][0], "POST")

        session_with_key = _FakeSession([{"items": []}])
        await search_videos(session_with_key, "q", api_key="my-api-key")
        self.assertEqual(session_with_key.calls[0][0], "GET")

    async def test_get_video_metadata_innertube(self) -> None:
        player_resp = {
            "videoDetails": {
                "videoId": "abc123",
                "title": "Rain Sounds",
                "author": "Sleep Channel",
                "lengthSeconds": "3600",
                "isLiveContent": False,
                "isLive": False,
                "thumbnail": {"thumbnails": [{"url": "https://img/abc.jpg", "width": 320, "height": 180}]},
            }
        }
        session = _FakeSession([player_resp])
        video = await get_video_metadata(session, "abc123", api_key=None)
        assert video is not None
        self.assertEqual(video.video_id, "abc123")
        self.assertEqual(video.duration, 3600)
        self.assertFalse(video.is_live)


if __name__ == "__main__":
    unittest.main()
