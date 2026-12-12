#!/usr/bin/env python3
"""Layer 2 — Official Meta Threads API Client (graph.threads.com/v1.0).

Gratis, aman untuk akun utama (mode Dev tanpa App Review):
- Publish post teks 1-step (auto_publish_text=true)
- Publish post organik + reply pertama berisi link affiliate (reply_to_id ke post sendiri)
- Refresh long-lived access token (60 hari)

Setup (sekali, oleh pemilik akun): buat Meta app, OAuth, simpan token di .env.
Scopes yang dibutuhkan: threads_basic, threads_content_publish, dan
threads_manage_replies untuk reply. Keyword search publik ke postingan
orang lain TIDAK bebas: butuh izin threads_keyword_search lolos App Review
+ status Tech Provider; sebelum itu search resmi hanya postingan sendiri.
Token hanya dari environment/.env, tidak pernah di-hardcode.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Optional

from threads_radar import load_env_file

GRAPH_BASE = "https://graph.threads.com/v1.0"


class OfficialThreadsError(Exception):
    """Error dari Official Meta Threads API."""


class OfficialThreadsClient:
    def __init__(self, user_id: str, access_token: str):
        if not user_id or not access_token:
            raise ValueError("OFFICIAL_THREADS_USER_ID dan OFFICIAL_THREADS_ACCESS_TOKEN wajib diisi.")
        self.user_id = user_id
        self.access_token = access_token

    @classmethod
    def from_env(cls, env_path: str = ".env") -> "OfficialThreadsClient":
        file_env = load_env_file(env_path)
        uid = os.environ.get("OFFICIAL_THREADS_USER_ID") or file_env.get("OFFICIAL_THREADS_USER_ID", "")
        tok = os.environ.get("OFFICIAL_THREADS_ACCESS_TOKEN") or file_env.get("OFFICIAL_THREADS_ACCESS_TOKEN", "")
        return cls(uid, tok)

    def _req(self, method: str, path: str, params: dict[str, Any]) -> dict[str, Any]:
        params = {**params, "access_token": self.access_token}
        url = f"{GRAPH_BASE}{path}"
        if method == "GET":
            url = f"{url}?{urllib.parse.urlencode(params)}"
            req = urllib.request.Request(url, method="GET")
        else:
            data = urllib.parse.urlencode(params).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=data,
                method="POST",
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            raise OfficialThreadsError(f"HTTP {e.code}: {body}") from e

    def publish_text(
        self,
        text: str,
        reply_to_id: Optional[str] = None,
        topic_tag: Optional[str] = None,
        reply_control: str = "everyone",
    ) -> str:
        if len(text) > 500:
            raise ValueError(f"Teks melebihi batas 500 karakter ({len(text)} char).")
        params: dict[str, Any] = {
            "media_type": "TEXT",
            "text": text,
            "reply_control": reply_control,
            "auto_publish_text": "true",
        }
        if reply_to_id:
            params["reply_to_id"] = str(reply_to_id)
        if topic_tag:
            params["topic_tag"] = topic_tag

        res = self._req("POST", f"/{self.user_id}/threads", params)
        media_id = res.get("id")
        if not media_id:
            raise OfficialThreadsError(f"Respons tidak berisi media id: {res}")
        return str(media_id)

    def publish_post_with_affiliate_reply(
        self,
        main_text: str,
        affiliate_reply_text: str,
        topic_tag: Optional[str] = None,
        delay_seconds: int = 8,
    ) -> tuple[str, str]:
        root_id = self.publish_text(main_text, topic_tag=topic_tag)
        time.sleep(delay_seconds)
        reply_id = self.publish_text(affiliate_reply_text, reply_to_id=root_id)
        return root_id, reply_id

    def refresh_long_lived_token(self) -> dict[str, Any]:
        return self._req(
            "GET",
            "/refresh_access_token",
            {"grant_type": "th_refresh_token"},
        )
