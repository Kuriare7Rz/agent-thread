# Logic agentx yang di-apply ke Threads

agent-thread dibangun dengan mempelajari agentx (client X/Twitter
cookie-based) lalu menerapkan polanya ke Threads, bukan menebak dari nol.
Ini ringkasan pola yang terbukti relevan.

## Pola agentx

**QueryId hardcode + override manual.**
agentx tidak meng-harvest queryId X secara otomatis. Sekitar 60 operasi
di-hardcode, bisa di-override via env tanpa recompile, dan asal-usul tiap
id dicatat. Id baru didapat developer dengan grep bundle JS: resolve
manifest dari HTML app → download chunk relevan → grep nama operasi.
Basi ketahuan dari error khas (404 / GraphQL error), lalu manusia refresh.

**Signing per-request di-harvest, bukan ditebak.**
Yang dia otomatiskan adalah `x-client-transaction-id`: bahannya diambil
dari halaman login + chunk JS, di-cache beberapa jam, fallback ke token
basi daripada gagal. Read boleh jalan unsigned; write gagal keras tanpa
signing.

**Request meniru browser utuh.**
Satu fungsi header untuk semua fitur: full cookie string browser
verbatim, CSRF dari cookie, satu UA tetap per akun, header browser
lengkap (Sec-Fetch-*, Accept-Language), Referer per konteks (read dari
halaman utama, write dari halaman compose).

**Satu pola per fitur.**
Pilih operasi → susun variables → satu GET/POST → parse defensif
(navigasi JSON rekursif, karena skema respons tidak stabil). Search,
thread, post/reply semua GraphQL; follow/DM pakai REST legacy yang
masih hidup.

**Error dipetakan, retry hanya yang transient.**
Auth/404 tidak di-retry. 429/5xx retry maks 3x backoff+jitter.
Challenge tidak dilawan di client — dicegah lewat fingerprint rapi,
diserahkan ke manusia kalau muncul.

**Verifikasi write dari isi body.**
Server bisa balas 200 untuk sukses dan gagal. Pembedanya isi respons.

## Pemetaan ke Threads

| Pola agentx | Di agent-thread |
|---|---|
| QueryId hardcode + env override | doc_id hardcode + `AGENT_THREAD_DOCID_*` |
| Harvest id dari bundle JS | Grep modul `<Op>_threadsRelayOperation`, atau capture DevTools |
| Signing di-harvest dari halaman | Envelope `fb_dtsg`/`lsd` di-harvest dari HTML `/search`, `jazoest` dihitung |
| Full cookie, UA tetap per akun | Cookie sesi browser; UA Android untuk mobile API, UA web untuk GraphQL, masing-masing tetap |
| REST legacy untuk fitur non-GraphQL | Write lewat mobile API `configure_text_only_post`, bukan mutation Barcelona |
| Parse defensif rekursif | `extract_posts()` walk JSON cari caption+user |
| Verifikasi write dari body | Cek `media.id`/`code` di body, bukan status HTTP |
| Error khas = sinyal rotasi | 1357054 pada operasi yang tadinya jalan = doc_id/nama operasi basi, harvest ulang, jangan retry membabi buta |
| Challenge tidak dilawan | 429/checkpoint/feedback_required = berhenti total, diamkan akun |

## Yang tidak bisa ditiru

- **Variables dipangkas.** Di X, feature flag yang hilang dimaafkan.
  Di Meta, relay pv vars yang kurang bisa bikin request ditolak
  1357054. Variables Threads harus lengkap.
- **Harvest id otomatis.** agentx saja manual; doc_id Threads juga
  prosedur manual (DevTools/bundle), didokumentasikan di README.
- **Menebak field wajib.** Cara agentx bukan menebak potongan body,
  tapi meniru browser utuh lalu membuktikan. Pelajaran nyatanya di
  sini: post-search gagal berhari-hari bukan karena variables/cookie,
  tapi nama operasi yang salah (`RefetchableQuery` vs `WWWQuery`) —
  error generik yang sama untuk semua penyebab.

## v2 — Hybrid 3-Lapis (12 Dec 2026)

Audit eksternal atas v1 menemukan finishing yang bolong: template variables
JSON literal (`true/false/null` -> NameError di repo publik), deteksi flag
tidak mencakup `feedback_required`/`login_required`, token GraphQL tanpa
cache, teks dipotong 200 char, tanpa pagination/dedup/pacing di kode.

Perbaikan v2, enam poin:
1. Template Python valid (`True/False/None`), dites import dari clone segar.
2. Transport dipisah per konteks: Layer 1 web murni `curl_cffi` impersonate
   Chrome (TLS/HTTP2), Layer 2 official API untuk write akun utama,
   Layer 3 browser Chrome persisten untuk reply low-volume. Jalur write
   mobile-API v1 (cookie web + UA Android) dipensiunkan.
3. `fb_dtsg`/`lsd` di-cache 30 menit; cookie jar persisten mengikuti
   rotasi `Set-Cookie`.
4. Flag = exception (`FlaggedError`/`DocIdRotatedError`) + circuit
   breaker SQLite 36 jam, termasuk saat radar yang kena flag.
5. Teks utuh, cursor pagination (`end_cursor`), filter umur post +
   buying intent + maks reply.
6. Guardrail: dedup post/username cooldown 7 hari, jam aktif, jeda acak
   yang dicek juga antar-run, spintax, rasio 3 normal : 1 link.

Keputusan yang dipertahankan dari bukti live, bukan dari bundle:
- `recent=0` default search (terbukti), bukan `recent=1`.
- `keyword_search` tetap ada.
- Template contoh tanpa klaim pemakaian palsu.
- `--dry-run` benar-benar kering: tanpa search live, tanpa browser.
- Browser reply wajib verifikasi terkirim, bukan return True buta.
- Akun tumbal + proxy = opsi operator (env kosong default), bukan syarat.
  Search read-only tidak memicu insiden 12 Dec; link di akun hari pertama
  yang memicu. Official keyword search publik butuh App Review, jadi
  Layer 1 tetap jalur discovery.
