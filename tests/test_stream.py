"""Unit tests for yt_fallback.stream."""

from __future__ import annotations

import os
import sys
import types
import unittest
from typing import Any

from yt_fallback.stream import (
    LiveStreamNotSupportedError,
    StreamExtractionError,
    extract_stream_info,
)


class _FakeYoutubeDL:
    last_opts: dict[str, Any] = {}
    last_cookie_exists_during_extract: bool = False
    last_cookie_content: str = ""
    next_info: dict[str, Any] | None = None
    next_error: Exception | None = None

    def __init__(self, opts: dict[str, Any]) -> None:
        type(self).last_opts = opts

    def __enter__(self) -> _FakeYoutubeDL:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def extract_info(self, url: str, download: bool = False) -> dict[str, Any] | None:
        del url, download
        cookiefile = type(self).last_opts.get("cookiefile")
        if cookiefile:
            type(self).last_cookie_exists_during_extract = os.path.exists(cookiefile)
            with open(cookiefile, encoding="utf-8") as f:
                type(self).last_cookie_content = f.read()
        if type(self).next_error:
            raise type(self).next_error
        return type(self).next_info


class TestStreamExtraction(unittest.TestCase):
    def setUp(self) -> None:
        self._orig_yt_dlp = sys.modules.get("yt_dlp")
        fake_mod = types.ModuleType("yt_dlp")
        fake_mod.YoutubeDL = _FakeYoutubeDL  # type: ignore[attr-defined]
        sys.modules["yt_dlp"] = fake_mod
        _FakeYoutubeDL.last_opts = {}
        _FakeYoutubeDL.last_cookie_exists_during_extract = False
        _FakeYoutubeDL.last_cookie_content = ""
        _FakeYoutubeDL.next_info = None
        _FakeYoutubeDL.next_error = None

    def tearDown(self) -> None:
        if self._orig_yt_dlp is not None:
            sys.modules["yt_dlp"] = self._orig_yt_dlp
        else:
            sys.modules.pop("yt_dlp", None)

    def test_extract_stream_info_with_cookies_and_cleanup(self) -> None:
        _FakeYoutubeDL.next_info = {
            "url": "https://cdn.example.com/audio.m4a",
            "ext": "m4a",
            "acodec": "mp4a.40.2",
            "abr": 128.4,
            "duration": 320,
            "is_live": False,
        }
        info = extract_stream_info("vid123", cookies_text="# Netscape HTTP Cookie File\nfoo\tbar")
        self.assertEqual(info.url, "https://cdn.example.com/audio.m4a")
        self.assertEqual(info.ext, "m4a")
        self.assertEqual(info.bit_rate, 128)
        self.assertEqual(info.duration, 320)
        self.assertTrue(_FakeYoutubeDL.last_cookie_exists_during_extract)
        self.assertIn("foo\tbar", _FakeYoutubeDL.last_cookie_content)
        cookie_path = _FakeYoutubeDL.last_opts["cookiefile"]
        self.assertFalse(os.path.exists(cookie_path))

    def test_extract_stream_info_rejects_live(self) -> None:
        _FakeYoutubeDL.next_info = {
            "url": "https://cdn.example.com/live.m3u8",
            "ext": "mp4",
            "is_live": True,
        }
        with self.assertRaises(LiveStreamNotSupportedError):
            extract_stream_info("live123")

    def test_extract_stream_info_raises_on_missing_url(self) -> None:
        _FakeYoutubeDL.next_info = {"ext": "m4a", "is_live": False}
        with self.assertRaises(StreamExtractionError):
            extract_stream_info("broken123")


if __name__ == "__main__":
    unittest.main()
