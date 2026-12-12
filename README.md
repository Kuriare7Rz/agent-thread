# agent-thread

Client Threads berbasis cookie sesi browser sendiri. Satu file Python,
tanpa dependensi. Polanya meniru agentx (client X/Twitter cookie-based):
hardcode id query + override env, envelope lengkap meniru browser,
verifikasi write dari isi body.

> Pakai akun kamu sendiri. Ini bukan API resmi Meta — endpoint internal
> bisa berubah/rotasi kapan saja, dan otomasi agresif bisa kena flag.
> Baca bagian rate-limit di bawah sebelum jalanin loop apa pun.

## Fitur terbukti jalan (12 Dec 2026)

| Fungsi | Jalur |
|---|---|
| `whoami()` — profil akun sendiri | `GET instagram.com/api/v1/accounts/current_user/` |
| `keyword_search(q)` — saran keyword | GraphQL `useBarcelonaKeywordSearchGraphQLDataSourceQuery` |
| `post_search(q)` + `extract_posts()` — search postingan | GraphQL `BarcelonaSearchResultsWWWQuery` |
| `create_post(text)` — post teks | `POST i.instagram.com/api/v1/media/configure_text_only_post/` |
| `reply(post_id, text, author_uid)` — komen | endpoint sama + `reply_id` di `text_post_app_info` |

## Login: ambil cookie dari browser

1. Login akun Threads kamu di Chrome, buka `threads.com`
2. Tekan F12 → tab **Application** → **Storage → Cookies → https://www.threads.com**
3. Copy nilai cookie ini: `sessionid`, `csrftoken`, `ds_user_id`, `ig_did`
4. Salin `cookies.env.example` jadi `cookies.env`, isi nilainya, kunci file-nya:

```bash
cp cookies.env.example cookies.env
chmod 600 cookies.env
```

`cookies.env` sudah di-gitignore. Jangan pernah commit atau sebar cookie —
itu kredensial sesi penuh akun kamu.

## Contoh pakai

```bash
python3 threads_client.py whoami
python3 threads_client.py keyword "rekomendasi sandal"
python3 threads_client.py search "rekomendasi sandal"
python3 threads_client.py post "halo threads"
python3 threads_client.py reply <post_id> "ikut nyimak kak" <author_uid>
```

Atau sebagai library:

```python
import threads_client as tc
posts = tc.extract_posts(tc.post_search("rekomendasi tas"))
for p in posts:
    print(p["username"], p["reply_count"], p["text"])
```

## Logic kunci (yang bikin ini jalan)

**Dua konteks user-agent, masing-masing tetap.**
Mobile API (whoami/post/reply) pakai UA aplikasi Instagram Android —
UA web ditolak `useragent mismatch`. GraphQL web (search) pakai UA
browser desktop. Jangan ganti-ganti UA per request.

**Search = GraphQL web + envelope lengkap.**
POST ke `threads.com/graphql/query` wajib bawa `fb_dtsg` + `lsd`
(di-harvest dari HTML halaman `/search`), `jazoest` (dihitung dari
fb_dtsg), `x-ig-app-id` Threads, dan header friendly-name. Tanpa
envelope, responsnya HTML shell, bukan data.

**Nama operasi harus persis.**
`fb_api_req_friendly_name` yang salah = error generik
`1357054 "Your Request Couldn't be Processed"`, walau doc_id dan
variables benar. Contoh nyata: doc_id search yang sama jalan sebagai
`BarcelonaSearchResultsWWWQuery` (query initial halaman search) dan
ditolak sebagai `BarcelonaSearchResultsRefetchableQuery`.

**Variables jangan dipangkas.**
Template post-search berisi 89 keys termasuk semua relay pv vars.
Meta menolak variables yang kurang — beda dengan X yang memaafkan
feature flag hilang.

**doc_id rotasi.**
doc_id adalah persisted query id Relay; Meta merotasinya berkala.
Kalau operasi yang tadinya jalan mulai balas 1357054, harvest ulang:
DevTools → Network → filter `graphql` → lakukan search → klik request
`query` yang friendly name-nya mengandung `SearchResults` → tab Payload
→ ambil `doc_id` + `variables` (klik kanan baris variables → Copy value).
Override tanpa edit kode: `AGENT_THREAD_DOCID_POST_SEARCH=<id baru>`.
Alternatif: grep bundle JS Threads, modul `<Op>_threadsRelayOperation`
mengekspor string doc_id-nya.

**Write bukan GraphQL.**
Mutation composer Barcelona ada di chunk lazy yang sulit dijangkau
cookie minimal. Jalur yang terbukti: mobile API
`configure_text_only_post` — cookie sama, UA Android, app-id Threads.
Reply cukup menambah `reply_id`/`is_reply`/`reply_to_author` di
`text_post_app_info` + `replied_to_media_id`.

**Verifikasi write dari body, bukan HTTP 200.**
GraphQL/Meta bisa balas 200 untuk operasi yang ditolak. Cek `media.id`
di body respons, dan baca ulang hasilnya kalau ragu.

## Rate-limit: pelajaran mahal

Terbukti 12 Dec 2026: akun hari pertama (1 post + 1 komen tanpa link)
yang komen berisi link langsung **sesinya dimatikan Meta**
(`login_required`, "You've Been Logged Out"), lalu akun kena spam flag
sementara (`feedback_required`, "Try Again Later").

- Panaskan akun dulu: postingan keseharian + komen kontekstual tanpa
  link, ritme manusiawi, jeda antar aksi.
- Link (apalagi affiliate) hanya setelah akun punya riwayat.
- Kena 429/checkpoint/feedback_required = **berhenti total**, jangan
  retry. Diamkan akun beberapa jam sampai sehari.
- Request read juga dijeda (≥3 detik), jangan burst.

## Yang sudah mati / tidak jalan

- `/api/v1/text_feed/search/` — 404, endpoint pensiun.
- `fbsearch/text_app/*`, `discover/search` — 404.
- Mobile API `users/search`, `feed/text_post_app_timeline` dengan
  cookie web saja — 200 tapi `status: fail` (butuh signing/Bearer).
- Bootloader endpoint untuk chunk lazy — ditolak dengan cookie minimal.

## Struktur

- `threads_client.py` — client-nya, satu file
- `cookies.env.example` — template cookie (isi sendiri, jangan commit hasil isinya)
- `docs/LOGIC.md` — pola agentx yang di-apply ke Threads, dan kenapa

## Disclaimer

Proyek riset/pribadi. Tidak berafiliasi dengan Meta. Gunakan dengan
akun sendiri dan tanggung jawab sendiri; otomasi bisa melanggar ToS
Threads/Instagram dan berujung pembatasan akun.
