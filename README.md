<div align="center">

<h1>agent-thread</h1>
<p><b>A cookie-based Threads client in one Python file.</b><br>
Search, post, and reply on Threads with your own browser session — no official API, no dependencies.</p>

<p>
  <img alt="Python" src="https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white">
  <img alt="dependencies" src="https://img.shields.io/badge/dependencies-none-success">
  <img alt="auth" src="https://img.shields.io/badge/auth-browser%20cookies-blue">
</p>

</div>

---

`agent-thread` drives Threads the way the web and mobile apps do:
your own session cookies, the same internal endpoints, traffic shaped
like a real client. It follows the [agentx](https://github.com/DezXBT/AgentX)
pattern — hardcoded persisted-query ids with env overrides, a full
browser envelope, and writes verified from the response body.

> Use your own account. This is not Meta's official API — internal
> endpoints rotate, and aggressive automation gets accounts flagged.
> Read [Rate limits & safety](#-rate-limits--safety) before running any loop.

## 🚀 Quick start

```bash
git clone https://github.com/Kuriare7Rz/agent-thread
cd agent-thread

cp cookies.env.example cookies.env   # fill in your cookies, see Auth below
chmod 600 cookies.env

python3 threads_client.py whoami
python3 threads_client.py search "rekomendasi sandal"
python3 threads_client.py post "hello threads"
```

## 🔑 Auth

Log in to Threads in Chrome, open `threads.com`, then:

1. Press **F12** → **Application** → **Storage → Cookies → https://www.threads.com**
2. Copy these four cookies: `sessionid`, `csrftoken`, `ds_user_id`, `ig_did`
3. Paste them into `cookies.env`

`cookies.env` is gitignored. Never commit or share it — it is a full
session credential for your account.

## 🧩 Features

Verified live, 12 Dec 2026:

| Function | What it does | Route |
| --- | --- | --- |
| `whoami()` | Your own profile | `GET instagram.com/api/v1/accounts/current_user/` |
| `keyword_search(q)` | Search suggestions | GraphQL `useBarcelonaKeywordSearchGraphQLDataSourceQuery` |
| `post_search(q)` + `extract_posts()` | Search posts | GraphQL `BarcelonaSearchResultsWWWQuery` |
| `create_post(text)` | Post text | `POST i.instagram.com/api/v1/media/configure_text_only_post/` |
| `reply(post_id, text, author_uid)` | Comment on a post | Same endpoint + reply fields |

## 💻 Usage

CLI:

```bash
python3 threads_client.py whoami
python3 threads_client.py keyword "rekomendasi sandal"
python3 threads_client.py search "rekomendasi sandal"
python3 threads_client.py post "hello threads"
python3 threads_client.py reply <post_id> "nice one" <author_uid>
```

As a library:

```python
import threads_client as tc

me = tc.whoami()
print(me["username"])

for post in tc.extract_posts(tc.post_search("rekomendasi tas")):
    print(post["username"], post["reply_count"], post["text"])

tc.create_post("hello threads")
tc.reply(post_id, "ikut nyimak kak", author_uid)
```

## 🏛️ How it works

**Two user-agents, kept stable.** Mobile API calls (profile, post,
reply) use the Instagram Android app UA — a web UA is rejected with
`useragent mismatch`. Web GraphQL (search) uses a desktop browser UA.
Don't rotate UAs per request.

**Search is web GraphQL with a full envelope.** Requests to
`threads.com/graphql/query` carry `fb_dtsg` + `lsd` harvested from the
`/search` page HTML, a computed `jazoest`, the Threads `x-ig-app-id`,
and the operation's friendly name. Without the envelope you get an
HTML shell, not data.

**Operation names must be exact.** A wrong `fb_api_req_friendly_name`
returns the generic error `1357054 "Your Request Couldn't be
Processed"` even when the doc_id and variables are correct. The same
search doc_id works as `BarcelonaSearchResultsWWWQuery` (the initial
search-page query) and fails as `BarcelonaSearchResultsRefetchableQuery`.

**Don't trim variables.** The post-search template carries all 89 keys,
including every Relay pv var. Meta rejects missing variables — unlike X,
which forgives missing feature flags.

**doc_ids rotate.** They are Relay persisted-query ids and Meta rotates
them. When a working operation starts returning `1357054`, harvest a
fresh one: DevTools → Network → filter `graphql` → run a search → open
the `query` request whose friendly name contains `SearchResults` →
Payload → copy `doc_id` and `variables`. Override without editing code:

```bash
AGENT_THREAD_DOCID_POST_SEARCH=<new id> python3 threads_client.py search "tas"
```

**Writes are not GraphQL.** The Barcelona composer mutations live in
lazy chunks that minimal cookies can't reach. The proven route is the
mobile API's `configure_text_only_post` — same cookies, Android UA,
Threads app id. A reply just adds `reply_id` / `is_reply` /
`reply_to_author` to `text_post_app_info`, plus `replied_to_media_id`.

**Verify writes from the body, not HTTP 200.** Meta can return 200 for
a rejected operation. Check `media.id` in the response, and read the
result back if in doubt.

Dead ends, so you don't retry them: `/api/v1/text_feed/search/`,
`fbsearch/text_app/*`, and `discover/search` are retired (404); mobile
`users/search` and `feed/text_post_app_timeline` return `status: fail`
with web cookies alone (they need request signing).

More detail: [docs/LOGIC.md](docs/LOGIC.md).

## ⚠️ Rate limits & safety

Proven the hard way, 12 Dec 2026: a day-one account (1 post + 1 plain
comment) that posted a comment containing a link had its **session
killed by Meta** (`login_required`, "You've Been Logged Out"), then
took a temporary spam flag (`feedback_required`, "Try Again Later").

- Warm the account up first: everyday posts and contextual comments
  without links, at a human pace, with gaps between actions.
- Links — especially affiliate links — only after the account has history.
- On 429 / checkpoint / `feedback_required`: **stop completely**, don't
  retry. Let the account rest for hours, ideally a day.
- Pace reads too (≥3 seconds apart). No bursts.

## 📁 Layout

```
threads_client.py     the client, one file, stdlib only
cookies.env.example   cookie template (copy to cookies.env, never commit it)
docs/LOGIC.md         the agentx patterns applied here, and why
```

## 📄 Disclaimer

Research/personal project. Not affiliated with Meta. Use your own
account at your own risk — automation may violate the Threads/Instagram
Terms of Service and can get your account restricted.
