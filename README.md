# agent-thread

Cookie-auth Threads automation in three layers: read-only discovery,
official-API publishing, and low-volume browser replies — with anti-flag
guardrails built in.

No scraping farm required. One account works; a separate discovery
account and proxies are optional operator choices.

## Architecture

| Layer | File | What it does |
| --- | --- | --- |
| 1. Radar | `threads_radar.py` | Keyword + post search via Threads web GraphQL, `curl_cffi` Chrome TLS/HTTP2 impersonation, cached `fb_dtsg`/`lsd`, persistent cookie jar |
| 2. Official | `threads_official.py` | Publish posts and first-reply links via the official Meta Threads API (`graph.threads.com/v1.0`) |
| 3. Browser | `threads_browser_reply.py` | Reply to other people's posts from a persistent, manually logged-in Chrome profile (Playwright/Patchright), with send verification |
| — | `bot_runner.py` | Orchestrator: SQLite dedup, circuit breaker, active hours, random gaps, link ratio |

`threads_client.py` is a compatibility shim. The v1 single-file client
(and its mobile-API write path) is retired — see its docstring.

## Quick start

```bash
pip install -r requirements.txt
playwright install chrome   # only if you use Layer 3

cp .env.example .env        # fill in your own cookies / token
cp campaigns.json.example campaigns.json

python3 bot_runner.py run --config campaigns.json --dry-run   # no network
python3 bot_runner.py login                                  # Layer 3, once
python3 bot_runner.py run --config campaigns.json
python3 bot_runner.py official-post --config campaigns.json
```

### Layer 1 cookies

Log in at threads.com in Chrome, open DevTools → Application → Cookies →
`https://www.threads.com`, copy `sessionid`, `csrftoken`, `ds_user_id`,
`ig_did` into `.env` (`SESSIONID`, `CSRFTOKEN`, `DS_USER_ID`, `IG_DID`).
Optional `BURNER_*` values override them if you run discovery on a
separate account. Cookies are never printed.

### Layer 2 token

Create a Meta app and complete OAuth once. Required scopes:
`threads_basic`, `threads_content_publish`, `threads_manage_replies`.
Put `OFFICIAL_THREADS_USER_ID` and `OFFICIAL_THREADS_ACCESS_TOKEN` in
`.env`. Note: public keyword search over other people's posts needs the
`threads_keyword_search` permission to pass App Review — before that,
official search only covers your own posts. That is what Layer 1 is for.

## How it works

- **Search** posts to `threads.com/graphql/query` with the full Meta
  envelope (`fb_dtsg`, `lsd`, `jazoest`), cached for 30 minutes.
  Operation name must be exact: `BarcelonaSearchResultsWWWQuery`.
  A wrong name returns generic error `1357054` even with a correct
  `doc_id`. Variables are the full 89-key template — Meta rejects
  trimmed payloads. Default `recent=0` (proven live).
- **`doc_id` rotates.** On `1357054`, harvest a fresh one from DevTools
  Network (the `graphql/query` request while searching) and set
  `AGENT_THREAD_DOCID_POST_SEARCH` / `AGENT_THREAD_DOCID_KEYWORD`.
- **Flag detection is a hard stop.** `feedback_required`,
  `login_required`, checkpoint/challenge, HTTP 401/403/429 raise
  `FlaggedError`; the runner trips a 36-hour SQLite circuit breaker.
- **Guardrails:** dedup by post and username (7-day cooldown), active
  hours only, random 7–18 minute gaps (enforced across runs too),
  max 8 replies/day, max 2 link replies/day, at least 3 normal replies
  before 1 link reply.

## Anti-flag rules

- Warm up new accounts 7–14 days with normal activity before any link.
  Set `max_link_replies_per_day: 0` during warm-up. A link comment on a
  day-one account killed a session in live testing — that is why these
  defaults exist.
- Do not paste raw affiliate shortlinks repeatedly. Link from your own
  domain/bridge page, or put the link in the first reply of your own
  post via Layer 2.
- Vary text (spintax), keep human hours and random gaps, never reply to
  the same user twice within 7 days.
- When the breaker trips, wait it out. Do not retry around it.
- Templates must not claim personal use you have not done. Use real
  product data (price, sold count, rating) instead.

## Layout

```
threads_radar.py          Layer 1 discovery/search
threads_official.py       Layer 2 official API publish
threads_browser_reply.py  Layer 3 browser reply
bot_runner.py             orchestrator + guardrails
env_utils.py              .env loader (stdlib, no curl_cffi needed for Layer 2)
threads_client.py         v1 compatibility shim
campaigns.json.example    campaigns, limits, templates
.env.example              cookies, token, optional burner/proxy
docs/LOGIC.md             design notes
```

## Disclaimer

Unofficial layers use internal endpoints that can change or break at any
time, and automation can get accounts restricted. Use your own account,
low volume, and the official API wherever it covers the job.
