#!/usr/bin/env python3
"""Compatibility shim — v1 single-file client is retired.

v2 splits the work into three layers:
  threads_radar.py          Layer 1: read-only discovery/search (curl_cffi)
  threads_official.py       Layer 2: official Meta Threads API (write)
  threads_browser_reply.py  Layer 3: persistent Chrome reply (low volume)
  bot_runner.py             orchestrator + SQLite dedup + circuit breaker

The v1 mobile-API write path (configure_text_only_post with a web cookie
under an Android UA) was removed on purpose: it worked, but mixing cookie
surfaces is exactly what gets sessions killed. Write through Layer 2
(official API) or Layer 3 (real browser) instead.
"""
from threads_radar import (  # noqa: F401
    SEARCH_VARIABLES_TEMPLATE,
    DocIdRotatedError,
    FlaggedError,
    ThreadPost,
    ThreadsError,
    ThreadsRadarClient,
    extract_next_cursor,
    extract_posts,
    load_env_file,
)

__all__ = [
    "SEARCH_VARIABLES_TEMPLATE",
    "DocIdRotatedError",
    "FlaggedError",
    "ThreadPost",
    "ThreadsError",
    "ThreadsRadarClient",
    "extract_next_cursor",
    "extract_posts",
    "load_env_file",
]

if __name__ == "__main__":
    print(__doc__)
