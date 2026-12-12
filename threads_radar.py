#!/usr/bin/env python3
"""Layer 1 — Radar / Discovery Client (Unofficial Threads Web GraphQL via curl_cffi).

Default satu akun (SESSIONID dst). Akun tumbal opsional via BURNER_* —
keputusan operator. Read-only discovery; jangan pakai untuk write.
"""
from __future__ import annotations

import json
import os
import random
import re
import time
import uuid
from dataclasses import dataclass
from typing import Any, Optional

from curl_cffi import requests as cffi_requests

THREADS_APP_ID = "238260118697367"
DEFAULT_IMPERSONATE = os.environ.get("THREADS_IMPERSONATE", "chrome136")
KEYWORD_SEARCH_DOC_ID = os.environ.get("AGENT_THREAD_DOCID_KEYWORD", "27714610818198822")
POST_SEARCH_DOC_ID = os.environ.get("AGENT_THREAD_DOCID_POST_SEARCH", "29610362351946781")


class ThreadsError(Exception):
    """Base error untuk Threads Radar."""


class FlaggedError(ThreadsError):
    """Hard-stop: 429, checkpoint, challenge_required, feedback_required, atau login_required."""

    def __init__(self, reason: str, status: int = 0, snippet: str = ""):
        super().__init__(f"[{reason}] HTTP {status}: {snippet[:300]}")
        self.reason = reason
        self.status = status
        self.snippet = snippet


class DocIdRotatedError(ThreadsError):
    """Meta merotasi doc_id (error 1357054) — butuh update env AGENT_THREAD_DOCID_*."""


SEARCH_VARIABLES_TEMPLATE: dict[str, Any] = {
    "__relay_internal__pv__BarcelonaGenAIRepliesEnabledrelayprovider": True,
    "__relay_internal__pv__BarcelonaHasAMAConsumptionrelayprovider": True,
    "__relay_internal__pv__BarcelonaHasAdditionalLikeCountrelayprovider": False,
    "__relay_internal__pv__BarcelonaHasCommunitiesOrLoggedOutrelayprovider": True,
    "__relay_internal__pv__BarcelonaHasCommunitiesrelayprovider": True,
    "__relay_internal__pv__BarcelonaHasCommunityBobbleheadsrelayprovider": True,
    "__relay_internal__pv__BarcelonaHasCommunityChampionCardrelayprovider": True,
    "__relay_internal__pv__BarcelonaHasCommunityCustomizationPermissionrelayprovider": False,
    "__relay_internal__pv__BarcelonaHasCommunityEmojiUpdateCardrelayprovider": True,
    "__relay_internal__pv__BarcelonaHasCommunityEntityCardrelayprovider": True,
    "__relay_internal__pv__BarcelonaHasCommunityFounderCardrelayprovider": True,
    "__relay_internal__pv__BarcelonaHasCommunityIntroCardrelayprovider": False,
    "__relay_internal__pv__BarcelonaHasCommunityTopContributorsrelayprovider": False,
    "__relay_internal__pv__BarcelonaHasCommunityTrendingBadgingrelayprovider": False,
    "__relay_internal__pv__BarcelonaHasCustomLikesConsumptionrelayprovider": True,
    "__relay_internal__pv__BarcelonaHasDearAlgoConsumptionrelayprovider": True,
    "__relay_internal__pv__BarcelonaHasDearAlgoWebProductionrelayprovider": False,
    "__relay_internal__pv__BarcelonaHasEventBadgerelayprovider": False,
    "__relay_internal__pv__BarcelonaHasGameScoreSharerelayprovider": True,
    "__relay_internal__pv__BarcelonaHasGhostPostEmojiActivationrelayprovider": False,
    "__relay_internal__pv__BarcelonaHasGhostPostProductionrelayprovider": True,
    "__relay_internal__pv__BarcelonaHasInlineReplyComposerrelayprovider": False,
    "__relay_internal__pv__BarcelonaHasInsightsMetricShareCardrelayprovider": False,
    "__relay_internal__pv__BarcelonaHasKeyboardShortcutsrelayprovider": False,
    "__relay_internal__pv__BarcelonaHasLiveChatCardRedesignrelayprovider": False,
    "__relay_internal__pv__BarcelonaHasLiveChatHostlessUIrelayprovider": True,
    "__relay_internal__pv__BarcelonaHasLocalPopularInLabelrelayprovider": False,
    "__relay_internal__pv__BarcelonaHasLocalTrendLabelInFeedrelayprovider": False,
    "__relay_internal__pv__BarcelonaHasMWRConsumptionrelayprovider": False,
    "__relay_internal__pv__BarcelonaHasMembersOnlyReplyConsumptionrelayprovider": True,
    "__relay_internal__pv__BarcelonaHasMessagingrelayprovider": True,
    "__relay_internal__pv__BarcelonaHasMetaAiContentAttachmentsrelayprovider": False,
    "__relay_internal__pv__BarcelonaHasMiddlemistConsumptionrelayprovider": False,
    "__relay_internal__pv__BarcelonaHasMiddlemistCreationrelayprovider": False,
    "__relay_internal__pv__BarcelonaHasNativeIGVideosrelayprovider": False,
    "__relay_internal__pv__BarcelonaHasNewsletterLinkPreviewrelayprovider": False,
    "__relay_internal__pv__BarcelonaHasNewspaperLinkStylerelayprovider": False,
    "__relay_internal__pv__BarcelonaHasPodcastTranscriptConsumptionrelayprovider": True,
    "__relay_internal__pv__BarcelonaHasPodcastV2Consumptionrelayprovider": True,
    "__relay_internal__pv__BarcelonaHasPrivateRepliesDeprecationrelayprovider": False,
    "__relay_internal__pv__BarcelonaHasProfileUpdatePostrelayprovider": False,
    "__relay_internal__pv__BarcelonaHasPublicViewCountCardrelayprovider": True,
    "__relay_internal__pv__BarcelonaHasPublicViewCountShareCardrelayprovider": True,
    "__relay_internal__pv__BarcelonaHasRankedListsrelayprovider": False,
    "__relay_internal__pv__BarcelonaHasSERPHeaderrelayprovider": False,
    "__relay_internal__pv__BarcelonaHasScorecardCommunityrelayprovider": True,
    "__relay_internal__pv__BarcelonaHasScorecardReminderrelayprovider": True,
    "__relay_internal__pv__BarcelonaHasSpoilersDwellrelayprovider": False,
    "__relay_internal__pv__BarcelonaHasSportTeamAllegianceCardrelayprovider": True,
    "__relay_internal__pv__BarcelonaHasStitchedAttachmentrelayprovider": False,
    "__relay_internal__pv__BarcelonaHasThreadsFriendsApplicationrelayprovider": True,
    "__relay_internal__pv__BarcelonaHasTopLevelSaveButtonrelayprovider": True,
    "__relay_internal__pv__BarcelonaHasUFINotInterestedrelayprovider": False,
    "__relay_internal__pv__BarcelonaHasUnseenRepliesrelayprovider": False,
    "__relay_internal__pv__BarcelonaHasViewerRepliedrelayprovider": True,
    "__relay_internal__pv__BarcelonaHasWebFaviconsrelayprovider": False,
    "__relay_internal__pv__BarcelonaIsCrawlerrelayprovider": False,
    "__relay_internal__pv__BarcelonaIsDesktoprelayprovider": True,
    "__relay_internal__pv__BarcelonaIsInternalUserrelayprovider": False,
    "__relay_internal__pv__BarcelonaIsLoggedInrelayprovider": True,
    "__relay_internal__pv__BarcelonaIsLoggedOutShareTestEnabledrelayprovider": True,
    "__relay_internal__pv__BarcelonaIsSearchDiscoveryEnabledrelayprovider": False,
    "__relay_internal__pv__BarcelonaMessagesHasLiveChatMessagingrelayprovider": True,
    "__relay_internal__pv__BarcelonaMessagingHasMetaAIBotrelayprovider": True,
    "__relay_internal__pv__BarcelonaOptionalCookiesEnabledrelayprovider": True,
    "__relay_internal__pv__BarcelonaQuotedPostParentCaptionEnabledrelayprovider": True,
    "__relay_internal__pv__BarcelonaShouldFetchPostAuthorFullNamerelayprovider": False,
    "__relay_internal__pv__BarcelonaShouldFulfillLightboxQueryrelayprovider": True,
    "__relay_internal__pv__BarcelonaShouldShowFediverseM075Featuresrelayprovider": True,
    "after": None,
    "before": None,
    "first": 10,
    "has_communities": True,
    "has_community_customization_permission": False,
    "has_emerging_header": True,
    "has_favicons": False,
    "has_live_chats": True,
    "has_serp_header": False,
    "last": None,
    "meta_place_id": None,
    "pinned_ids": None,
    "power_search_info": None,
    "query": "",
    "recent": 0,
    "requested_subtab": None,
    "search_surface": "default",
    "serp_session_id": None,
    "tagID": None,
    "trend_fbid": None,
}


@dataclass
class ThreadPost:
    post_id: str
    username: str
    author_uid: str
    text: str
    like_count: int
    reply_count: int
    taken_at: int
    code: str = ""

    @property
    def url(self) -> str:
        if self.code:
            return f"https://www.threads.com/@{self.username}/post/{self.code}"
        return f"https://www.threads.com/@{self.username}"


def load_env_file(path: str) -> dict[str, str]:
    env: dict[str, str] = {}
    if not os.path.exists(path):
        return env
    with open(path, encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            if line.startswith("export "):
                line = line[7:].strip()
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def _strip_json_prefix(body: str) -> str:
    return body[9:] if body.startswith("for (;;);") else body


class ThreadsRadarClient:
    """Client web GraphQL murni (tanpa campur UA Android) untuk discovery."""

    FLAG_KEYWORDS = (
        "checkpoint",
        "challenge_required",
        "feedback_required",
        "login_required",
        "sentry_block",
        "consent_required",
        "you've been logged out",
    )

    def __init__(
        self,
        sessionid: str,
        csrftoken: str,
        ds_user_id: str,
        ig_did: str,
        proxy: Optional[str] = None,
        impersonate: str = DEFAULT_IMPERSONATE,
        min_delay: float = 4.0,
        max_delay: float = 9.0,
        token_ttl_seconds: int = 1800,
    ):
        if not all([sessionid, csrftoken, ds_user_id, ig_did]):
            raise ValueError("SESSIONID, CSRFTOKEN, DS_USER_ID, dan IG_DID wajib diisi semua.")
        self.ds_user_id = ds_user_id
        self.min_delay = min_delay
        self.max_delay = max_delay
        self.token_ttl_seconds = token_ttl_seconds
        self._last_req_ts = 0.0
        self._dtsg: Optional[str] = None
        self._lsd: Optional[str] = None
        self._token_ts = 0.0

        self.session = cffi_requests.Session(impersonate=impersonate)
        if proxy:
            self.session.proxies = {"http": proxy, "https": proxy}

        for k, v in {
            "sessionid": sessionid,
            "csrftoken": csrftoken,
            "ds_user_id": ds_user_id,
            "ig_did": ig_did,
        }.items():
            self.session.cookies.set(k, v, domain=".threads.com")

        self.session.headers.update(
            {
                "Accept": "*/*",
                "Accept-Language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7",
                "Origin": "https://www.threads.com",
                "Referer": "https://www.threads.com/search",
                "Sec-Fetch-Dest": "empty",
                "Sec-Fetch-Mode": "cors",
                "Sec-Fetch-Site": "same-origin",
                "X-IG-App-ID": THREADS_APP_ID,
            }
        )

    @classmethod
    def from_env(cls, env_path: str = ".env") -> "ThreadsRadarClient":
        file_env = load_env_file(env_path)

        def get(key: str, fallback: str = "") -> str:
            return os.environ.get(key) or file_env.get(key, fallback)

        return cls(
            sessionid=get("BURNER_SESSIONID") or get("SESSIONID"),
            csrftoken=get("BURNER_CSRFTOKEN") or get("CSRFTOKEN"),
            ds_user_id=get("BURNER_DS_USER_ID") or get("DS_USER_ID"),
            ig_did=get("BURNER_IG_DID") or get("IG_DID"),
            proxy=get("BURNER_PROXY") or None,
        )

    def _pace(self) -> None:
        elapsed = time.time() - self._last_req_ts
        wait = random.uniform(self.min_delay, self.max_delay) - elapsed
        if wait > 0:
            time.sleep(wait)
        self._last_req_ts = time.time()

    def _check_flagged(self, status: int, body: str) -> None:
        lower = body.lower()
        if status in (401, 403, 429):
            raise FlaggedError(f"http_{status}", status, body)
        for kw in self.FLAG_KEYWORDS:
            if kw in lower:
                raise FlaggedError(kw, status, body)
        if '"code":1357054' in body or '"code": 1357054' in body:
            raise DocIdRotatedError(
                "Error 1357054: doc_id atau friendly_name basi. Harvest ulang dari DevTools Network."
            )
        if '"code":1675004' in body or '"code": 1675004' in body:
            raise FlaggedError("graphql_rate_limit", status, body)

    def _ensure_tokens(self, force: bool = False) -> tuple[str, str]:
        now = time.time()
        if (
            not force
            and self._dtsg
            and self._lsd
            and (now - self._token_ts) < self.token_ttl_seconds
        ):
            return self._dtsg, self._lsd

        self._pace()
        resp = self.session.get(
            "https://www.threads.com/search",
            headers={"Sec-Fetch-Dest": "document", "Sec-Fetch-Mode": "navigate"},
            timeout=30,
        )
        self._check_flagged(resp.status_code, resp.text)

        dtsg_m = re.search(r'DTSGInitialData",\[\],\{"token":"([^"]+)"', resp.text)
        lsd_m = re.search(r'"LSD",\[\],\{"token":"([^"]+)"', resp.text)
        if not dtsg_m or not lsd_m:
            raise FlaggedError("token_harvest_failed_login_wall", resp.status_code, resp.text)

        self._dtsg = dtsg_m.group(1)
        self._lsd = lsd_m.group(1)
        self._token_ts = now
        return self._dtsg, self._lsd

    def graphql(self, op: str, doc_id: str, variables: dict[str, Any]) -> dict[str, Any]:
        dtsg, lsd = self._ensure_tokens()
        csrf = self.session.cookies.get("csrftoken") or ""
        payload = {
            "doc_id": doc_id,
            "variables": json.dumps(variables),
            "fb_api_req_friendly_name": op,
            "server_timestamps": "true",
            "fb_dtsg": dtsg,
            "lsd": lsd,
            "jazoest": "2" + str(sum(ord(c) for c in dtsg)),
            "__a": "1",
            "av": self.ds_user_id,
            "__user": self.ds_user_id,
            "__comet_req": "29",
        }
        self._pace()
        resp = self.session.post(
            "https://www.threads.com/graphql/query",
            data=payload,
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "X-CSRFToken": csrf,
                "x-fb-friendly-name": op,
                "x-fb-lsd": lsd,
            },
            timeout=30,
        )
        self._check_flagged(resp.status_code, resp.text)
        return json.loads(_strip_json_prefix(resp.text))

    def post_search(
        self, query: str, first: int = 10, after: Optional[str] = None, recent: bool = False
    ) -> tuple[list[ThreadPost], Optional[str]]:
        variables = dict(SEARCH_VARIABLES_TEMPLATE)
        variables["query"] = query
        variables["first"] = first
        variables["after"] = after
        variables["recent"] = 1 if recent else 0
        variables["serp_session_id"] = str(uuid.uuid4())

        raw = self.graphql("BarcelonaSearchResultsWWWQuery", POST_SEARCH_DOC_ID, variables)
        return extract_posts(raw), extract_next_cursor(raw)


    def keyword_search(self, query: str) -> list[dict[str, Any]]:
        """Keyword suggestions (restored from v1; proven live 12 Dec 2026)."""
        raw = self.graphql(
            "useBarcelonaKeywordSearchGraphQLDataSourceQuery",
            KEYWORD_SEARCH_DOC_ID,
            {"query": query, "has_communities": True, "has_favicons": True},
        )
        try:
            return raw["data"]["xdt_api__v1__text_feed__keyword_search"]["keywords"]
        except Exception:
            return []


def extract_posts(data: Any) -> list[ThreadPost]:
    posts: list[ThreadPost] = []
    seen: set[str] = set()

    def walk(obj: Any) -> None:
        if isinstance(obj, dict):
            cap, usr = obj.get("caption"), obj.get("user")
            if isinstance(cap, dict) and isinstance(usr, dict) and usr.get("username"):
                pid = str(obj.get("pk") or obj.get("id") or "")
                code = str(obj.get("code") or "")
                if pid and pid not in seen:
                    seen.add(pid)
                    info = obj.get("text_post_app_info") or {}
                    posts.append(
                        ThreadPost(
                            post_id=pid,
                            code=code,
                            username=str(usr.get("username")),
                            author_uid=str(usr.get("pk") or usr.get("id") or ""),
                            text=(cap.get("text") or "").strip(),
                            like_count=int(obj.get("like_count") or 0),
                            reply_count=int(info.get("direct_reply_count") or 0),
                            taken_at=int(obj.get("taken_at") or 0),
                        )
                    )
            for v in obj.values():
                walk(v)
        elif isinstance(obj, list):
            for v in obj:
                walk(v)

    walk(data)
    return posts


def extract_next_cursor(data: Any) -> Optional[str]:
    cursor: Optional[str] = None

    def walk(obj: Any) -> None:
        nonlocal cursor
        if cursor:
            return
        if isinstance(obj, dict):
            pi = obj.get("page_info")
            if isinstance(pi, dict) and pi.get("has_next_page") and pi.get("end_cursor"):
                cursor = str(pi["end_cursor"])
                return
            for v in obj.values():
                walk(v)
        elif isinstance(obj, list):
            for v in obj:
                walk(v)

    walk(data)
    return cursor
