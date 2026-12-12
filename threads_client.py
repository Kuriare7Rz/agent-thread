#!/usr/bin/env python3
"""agent-thread — Threads cookie client.

Login = cookie sesi browser kamu sendiri (sessionid, csrftoken, ds_user_id,
ig_did) di cookies.env (lihat cookies.env.example). Cookie tidak pernah
di-print. Lihat README.md untuk cara ambil cookie dan logic-nya.
"""
import json, os, re, sys, time, urllib.parse, urllib.request, urllib.error, uuid

BASE = os.path.dirname(os.path.abspath(__file__))

# Dua konteks UA, masing-masing tetap (jangan ganti-ganti per request):
# - Mobile API (whoami, post, reply): UA aplikasi Instagram Android.
#   UA web ditolak "useragent mismatch" untuk sesi ini.
# - GraphQL web (search): UA browser desktop.
ANDROID_UA = ("Instagram 361.0.0.46.88 Android (34/14; 480dpi; 1080x2400; "
              "samsung; SM-S918B; dm3q; qcom; en_US; 674674117)")
WEB_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

IG_APP_ID = "936619743392459"        # app-id publik client Instagram
THREADS_APP_ID = "238260118697367"   # app-id publik client Threads web

def load_env():
    """Cookie dari environment, atau file cookies.env di folder ini."""
    env = {k: os.environ[k] for k in
           ("SESSIONID", "CSRFTOKEN", "DS_USER_ID", "IG_DID") if k in os.environ}
    path = os.path.join(BASE, "cookies.env")
    if os.path.exists(path):
        with open(path) as f:
            for line in f:
                line = line.strip()
                if line and "=" in line and not line.startswith("#"):
                    k, v = line.split("=", 1)
                    env.setdefault(k.strip(), v.strip())
    missing = [k for k in ("SESSIONID", "CSRFTOKEN", "DS_USER_ID") if not env.get(k)]
    if missing:
        raise SystemExit(f"cookie belum lengkap: {missing} — isi cookies.env "
                         f"(lihat cookies.env.example)")
    return env

ENV = load_env()
COOKIE = (f"sessionid={ENV['SESSIONID']}; csrftoken={ENV['CSRFTOKEN']}; "
          f"ds_user_id={ENV['DS_USER_ID']}; ig_did={ENV.get('IG_DID','')}")

def req(url, app_id=IG_APP_ID, ua=ANDROID_UA, method="GET", data=None, extra=None):
    headers = {"Cookie": COOKIE, "X-IG-App-ID": app_id, "User-Agent": ua,
               "X-CSRFToken": ENV["CSRFTOKEN"], "Accept": "*/*"}
    if extra:
        headers.update(extra)
    r = urllib.request.Request(url, headers=headers, method=method,
                               data=data.encode() if isinstance(data, str) else data)
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:
        return 0, f"{type(e).__name__}: {e}"

def _stop_if_flagged(status, body):
    if status == 429 or "checkpoint" in body.lower() or "challenge_required" in body.lower():
        print("STOP rate/checkpoint:", body[:400])
        return True
    return False

# ---------------------------------------------------------------- read: profil
def whoami():
    """Profil akun sendiri. Terbukti jalan 12 Dec 2026."""
    s, b = req("https://www.instagram.com/api/v1/accounts/current_user/?edit=true")
    if _stop_if_flagged(s, b):
        return None
    try:
        return json.loads(b)["user"]
    except Exception:
        print("whoami status", s, b[:500])
        return None

# ------------------------------------------------------- GraphQL web (search)
def _gql_tokens():
    """Harvest fb_dtsg + lsd dari halaman search (envelope wajib Meta)."""
    s, b = req("https://www.threads.com/search", ua=WEB_UA)
    dtsg = re.search(r'DTSGInitialData",\[\],\{"token":"([^"]+)"', b).group(1)
    lsd = re.search(r'"LSD",\[\],\{"token":"([^"]+)"', b).group(1)
    return dtsg, lsd

def graphql(op, doc_id, variables):
    """POST threads.com/graphql/query dengan envelope lengkap.

    Nama operasi (fb_api_req_friendly_name) HARUS persis nama aslinya.
    Nama salah = error generik 1357054 "Your Request Couldn't be Processed",
    walau doc_id dan variables benar. Tanpa envelope -> HTML shell.
    """
    dtsg, lsd = _gql_tokens()
    uid = ENV["DS_USER_ID"]
    body = {"doc_id": doc_id, "variables": json.dumps(variables),
            "fb_api_req_friendly_name": op, "server_timestamps": "true",
            "fb_dtsg": dtsg, "lsd": lsd,
            "jazoest": "2" + str(sum(ord(c) for c in dtsg)),
            "__a": "1", "av": uid, "__user": uid, "__comet_req": "29"}
    return req("https://www.threads.com/graphql/query", app_id=THREADS_APP_ID,
               ua=WEB_UA, method="POST", data=urllib.parse.urlencode(body),
               extra={"Content-Type": "application/x-www-form-urlencoded",
                      "x-fb-friendly-name": op, "x-fb-lsd": lsd,
                      "Origin": "https://www.threads.com",
                      "Referer": "https://www.threads.com/search"})

# doc_id = persisted query id Relay. Rotasi berkala: kalau operasi yang
# tadinya jalan mulai balas 1357054, harvest ulang dari DevTools Network
# browser (request graphql/query saat search -> doc_id + variables) atau
# grep bundle JS Threads (modul <Op>_threadsRelayOperation).
KEYWORD_SEARCH_DOC_ID = os.environ.get("AGENT_THREAD_DOCID_KEYWORD", "27714610818198822")
POST_SEARCH_DOC_ID = os.environ.get("AGENT_THREAD_DOCID_POST_SEARCH", "29610362351946781")

def keyword_search(q):
    """Saran keyword search Threads. Terbukti jalan 12 Dec 2026."""
    s, b = graphql("useBarcelonaKeywordSearchGraphQLDataSourceQuery",
                   KEYWORD_SEARCH_DOC_ID,
                   {"query": q, "has_communities": True, "has_favicons": True})
    if _stop_if_flagged(s, b):
        return []
    try:
        return json.loads(b)["data"]["xdt_api__v1__text_feed__keyword_search"]["keywords"]
    except Exception:
        print("keyword_search status", s, b[:600])
        return []

# Template variables post-search LENGKAP (89 keys, termasuk semua relay pv
# vars). Meta menolak variables yang kurang — jangan dipangkas.
SEARCH_VARIABLES_TEMPLATE = {
 "__relay_internal__pv__BarcelonaGenAIRepliesEnabledrelayprovider": true,
 "__relay_internal__pv__BarcelonaHasAMAConsumptionrelayprovider": true,
 "__relay_internal__pv__BarcelonaHasAdditionalLikeCountrelayprovider": false,
 "__relay_internal__pv__BarcelonaHasCommunitiesOrLoggedOutrelayprovider": true,
 "__relay_internal__pv__BarcelonaHasCommunitiesrelayprovider": true,
 "__relay_internal__pv__BarcelonaHasCommunityBobbleheadsrelayprovider": true,
 "__relay_internal__pv__BarcelonaHasCommunityChampionCardrelayprovider": true,
 "__relay_internal__pv__BarcelonaHasCommunityCustomizationPermissionrelayprovider": false,
 "__relay_internal__pv__BarcelonaHasCommunityEmojiUpdateCardrelayprovider": true,
 "__relay_internal__pv__BarcelonaHasCommunityEntityCardrelayprovider": true,
 "__relay_internal__pv__BarcelonaHasCommunityFounderCardrelayprovider": true,
 "__relay_internal__pv__BarcelonaHasCommunityIntroCardrelayprovider": false,
 "__relay_internal__pv__BarcelonaHasCommunityTopContributorsrelayprovider": false,
 "__relay_internal__pv__BarcelonaHasCommunityTrendingBadgingrelayprovider": false,
 "__relay_internal__pv__BarcelonaHasCustomLikesConsumptionrelayprovider": true,
 "__relay_internal__pv__BarcelonaHasDearAlgoConsumptionrelayprovider": true,
 "__relay_internal__pv__BarcelonaHasDearAlgoWebProductionrelayprovider": false,
 "__relay_internal__pv__BarcelonaHasEventBadgerelayprovider": false,
 "__relay_internal__pv__BarcelonaHasGameScoreSharerelayprovider": true,
 "__relay_internal__pv__BarcelonaHasGhostPostEmojiActivationrelayprovider": false,
 "__relay_internal__pv__BarcelonaHasGhostPostProductionrelayprovider": true,
 "__relay_internal__pv__BarcelonaHasInlineReplyComposerrelayprovider": false,
 "__relay_internal__pv__BarcelonaHasInsightsMetricShareCardrelayprovider": false,
 "__relay_internal__pv__BarcelonaHasKeyboardShortcutsrelayprovider": false,
 "__relay_internal__pv__BarcelonaHasLiveChatCardRedesignrelayprovider": false,
 "__relay_internal__pv__BarcelonaHasLiveChatHostlessUIrelayprovider": true,
 "__relay_internal__pv__BarcelonaHasLocalPopularInLabelrelayprovider": false,
 "__relay_internal__pv__BarcelonaHasLocalTrendLabelInFeedrelayprovider": false,
 "__relay_internal__pv__BarcelonaHasMWRConsumptionrelayprovider": false,
 "__relay_internal__pv__BarcelonaHasMembersOnlyReplyConsumptionrelayprovider": true,
 "__relay_internal__pv__BarcelonaHasMessagingrelayprovider": true,
 "__relay_internal__pv__BarcelonaHasMetaAiContentAttachmentsrelayprovider": false,
 "__relay_internal__pv__BarcelonaHasMiddlemistConsumptionrelayprovider": false,
 "__relay_internal__pv__BarcelonaHasMiddlemistCreationrelayprovider": false,
 "__relay_internal__pv__BarcelonaHasNativeIGVideosrelayprovider": false,
 "__relay_internal__pv__BarcelonaHasNewsletterLinkPreviewrelayprovider": false,
 "__relay_internal__pv__BarcelonaHasNewspaperLinkStylerelayprovider": false,
 "__relay_internal__pv__BarcelonaHasPodcastTranscriptConsumptionrelayprovider": true,
 "__relay_internal__pv__BarcelonaHasPodcastV2Consumptionrelayprovider": true,
 "__relay_internal__pv__BarcelonaHasPrivateRepliesDeprecationrelayprovider": false,
 "__relay_internal__pv__BarcelonaHasProfileUpdatePostrelayprovider": false,
 "__relay_internal__pv__BarcelonaHasPublicViewCountCardrelayprovider": true,
 "__relay_internal__pv__BarcelonaHasPublicViewCountShareCardrelayprovider": true,
 "__relay_internal__pv__BarcelonaHasRankedListsrelayprovider": false,
 "__relay_internal__pv__BarcelonaHasSERPHeaderrelayprovider": false,
 "__relay_internal__pv__BarcelonaHasScorecardCommunityrelayprovider": true,
 "__relay_internal__pv__BarcelonaHasScorecardReminderrelayprovider": true,
 "__relay_internal__pv__BarcelonaHasSpoilersDwellrelayprovider": false,
 "__relay_internal__pv__BarcelonaHasSportTeamAllegianceCardrelayprovider": true,
 "__relay_internal__pv__BarcelonaHasStitchedAttachmentrelayprovider": false,
 "__relay_internal__pv__BarcelonaHasThreadsFriendsApplicationrelayprovider": true,
 "__relay_internal__pv__BarcelonaHasTopLevelSaveButtonrelayprovider": true,
 "__relay_internal__pv__BarcelonaHasUFINotInterestedrelayprovider": false,
 "__relay_internal__pv__BarcelonaHasUnseenRepliesrelayprovider": false,
 "__relay_internal__pv__BarcelonaHasViewerRepliedrelayprovider": true,
 "__relay_internal__pv__BarcelonaHasWebFaviconsrelayprovider": false,
 "__relay_internal__pv__BarcelonaIsCrawlerrelayprovider": false,
 "__relay_internal__pv__BarcelonaIsDesktoprelayprovider": true,
 "__relay_internal__pv__BarcelonaIsInternalUserrelayprovider": false,
 "__relay_internal__pv__BarcelonaIsLoggedInrelayprovider": true,
 "__relay_internal__pv__BarcelonaIsLoggedOutShareTestEnabledrelayprovider": true,
 "__relay_internal__pv__BarcelonaIsSearchDiscoveryEnabledrelayprovider": false,
 "__relay_internal__pv__BarcelonaMessagesHasLiveChatMessagingrelayprovider": true,
 "__relay_internal__pv__BarcelonaMessagingHasMetaAIBotrelayprovider": true,
 "__relay_internal__pv__BarcelonaOptionalCookiesEnabledrelayprovider": true,
 "__relay_internal__pv__BarcelonaQuotedPostParentCaptionEnabledrelayprovider": true,
 "__relay_internal__pv__BarcelonaShouldFetchPostAuthorFullNamerelayprovider": false,
 "__relay_internal__pv__BarcelonaShouldFulfillLightboxQueryrelayprovider": true,
 "__relay_internal__pv__BarcelonaShouldShowFediverseM075Featuresrelayprovider": true,
 "after": null,
 "before": null,
 "first": 10,
 "has_communities": true,
 "has_community_customization_permission": false,
 "has_emerging_header": true,
 "has_favicons": false,
 "has_live_chats": true,
 "has_serp_header": false,
 "last": null,
 "meta_place_id": null,
 "pinned_ids": null,
 "power_search_info": null,
 "query": "",
 "recent": 0,
 "requested_subtab": null,
 "search_surface": "default",
 "serp_session_id": null,
 "tagID": null,
 "trend_fbid": null
}

def post_search(query, first=10, after=None):
    """Search postingan Threads. Terbukti jalan 12 Dec 2026.

    Operasinya BarcelonaSearchResultsWWWQuery (query initial halaman
    search). Nama RefetchableQuery dengan doc_id yang sama ditolak 1357054.
    """
    variables = dict(SEARCH_VARIABLES_TEMPLATE)
    variables["query"] = query
    variables["first"] = first
    variables["after"] = after
    variables["serp_session_id"] = str(uuid.uuid4())
    s, b = graphql("BarcelonaSearchResultsWWWQuery", POST_SEARCH_DOC_ID, variables)
    if _stop_if_flagged(s, b):
        return None
    try:
        return json.loads(b[9:] if b.startswith("for (;;);") else b)
    except Exception:
        print("post_search status", s, b[:600])
        return None

def extract_posts(data):
    """Ambil postingan dari respons search secara rekursif (skema tidak stabil)."""
    posts, seen = [], set()
    def walk(o):
        if isinstance(o, dict):
            cap, usr = o.get("caption"), o.get("user")
            if isinstance(cap, dict) and isinstance(usr, dict) and usr.get("username"):
                pid = str(o.get("pk") or o.get("id") or "")
                if pid and pid not in seen:
                    seen.add(pid)
                    posts.append({
                        "id": pid, "code": o.get("code"),
                        "username": usr.get("username"),
                        "author_uid": str(usr.get("pk") or usr.get("id") or ""),
                        "text": (cap.get("text") or "")[:200],
                        "like_count": o.get("like_count"),
                        "reply_count": (o.get("text_post_app_info") or {}).get("direct_reply_count"),
                        "taken_at": o.get("taken_at"),
                    })
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(data)
    return posts

# ------------------------------------------------------------------ write
# Jalur write BUKAN GraphQL Barcelona mutation. Yang terbukti jalan:
# mobile API configure_text_only_post (cookie sama, UA Android, app-id
# Threads). Reply = text_post_app_info berisi reply_id + replied_to_media_id.
# Verifikasi write dari isi body (media.id/code), bukan status HTTP.
def _configure_text_only(caption, reply_to=None, reply_author_uid=None):
    info = {"reply_control": 0}
    payload = {
        "publish_mode": "text_post",
        "timezone_offset": "25200",
        "source_type": "4",
        "caption": caption,
        "device_id": "android-" + ENV.get("IG_DID", "").replace("-", "")[:16].lower(),
        "upload_id": str(int(time.time() * 1000)),
        "device": json.dumps({"manufacturer": "samsung", "model": "SM-S918B",
                              "android_version": 34, "android_release": "14"}),
    }
    if reply_to:
        info.update({"reply_id": str(reply_to), "is_reply": True,
                     "reply_to_author": str(reply_author_uid)})
        payload["replied_to_media_id"] = str(reply_to)
    payload["text_post_app_info"] = json.dumps(info)
    s, b = req("https://i.instagram.com/api/v1/media/configure_text_only_post/",
               app_id=THREADS_APP_ID, method="POST",
               data=urllib.parse.urlencode(payload),
               extra={"Content-Type": "application/x-www-form-urlencoded"})
    if _stop_if_flagged(s, b):
        return None
    try:
        j = json.loads(b)
        m = j.get("media") or {}
        print("media id:", m.get("id"), "| code:", m.get("code"),
              "| status:", j.get("status"))
        return j
    except Exception:
        print("configure_text_only status", s, b[:800])
        return None

def create_post(text):
    """Post teks. Returns respons JSON / None."""
    return _configure_text_only(text)

def reply(post_id, text, author_uid=None):
    """Komen/reply ke postingan post_id (pk numerik, bukan code)."""
    return _configure_text_only(text, reply_to=post_id,
                                reply_author_uid=author_uid)

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "whoami"
    if cmd == "whoami":
        u = whoami()
        if u:
            print("username:", u.get("username"), "| full_name:", u.get("full_name"))
    elif cmd == "keyword":
        for k in keyword_search(sys.argv[2]):
            print("-", k["id"], k["name"])
    elif cmd == "search":
        for p in extract_posts(post_search(sys.argv[2])):
            print(f"@{p['username']} ({p['reply_count']} reply) {p['text']}")
    elif cmd == "post":
        create_post(sys.argv[2])
    elif cmd == "reply":
        reply(sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else None)
    else:
        print(__doc__)
        print("usage: threads_client.py [whoami|keyword <q>|search <q>|post <text>|reply <post_id> <text> [author_uid]]")
