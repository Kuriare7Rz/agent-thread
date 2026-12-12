#!/usr/bin/env python3
"""Orchestrator Full Otomatisasi Hybrid Threads Affiliate (Anti-Flag Guardrails).

Cara pakai:
  pip install -r requirements.txt
  playwright install chrome

  python3 bot_runner.py login
  python3 bot_runner.py run --config campaigns.json --dry-run
  python3 bot_runner.py run --config campaigns.json
  python3 bot_runner.py official-post --config campaigns.json
"""
from __future__ import annotations

import argparse
import hashlib
import datetime as dt
import json
import random
import re
import sqlite3
import time
from typing import Any

from threads_browser_reply import BrowserThreadsReplier
from threads_official import OfficialThreadsClient
from threads_radar import DocIdRotatedError, FlaggedError, ThreadPost, ThreadsRadarClient, load_env_file

DB_PATH = "state.db"


class StateStore:
    def __init__(self, path: str = DB_PATH):
        self.conn = sqlite3.connect(path)
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS actions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                post_id TEXT UNIQUE,
                username TEXT,
                action_type TEXT,
                has_link INTEGER,
                reply_text TEXT,
                created_at INTEGER
            )
            """
        )
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS circuit_breaker (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                locked_until INTEGER DEFAULT 0,
                reason TEXT DEFAULT ''
            )
            """
        )
        self.conn.execute(
            "INSERT OR IGNORE INTO circuit_breaker (id, locked_until, reason) VALUES (1, 0, '')"
        )
        self.conn.commit()

    def is_locked(self) -> tuple[bool, str]:
        row = self.conn.execute(
            "SELECT locked_until, reason FROM circuit_breaker WHERE id = 1"
        ).fetchone()
        if row and row[0] > int(time.time()):
            until = dt.datetime.fromtimestamp(row[0]).strftime("%Y-%m-%d %H:%M")
            return True, f"Terkunci sampai {until} karena: {row[1]}"
        return False, ""

    def trip_breaker(self, reason: str, hours: int = 36) -> None:
        until = int(time.time()) + hours * 3600
        self.conn.execute(
            "UPDATE circuit_breaker SET locked_until = ?, reason = ? WHERE id = 1",
            (until, reason),
        )
        self.conn.commit()

    def already_replied_post(self, post_id: str) -> bool:
        return (
            self.conn.execute("SELECT 1 FROM actions WHERE post_id = ?", (post_id,)).fetchone()
            is not None
        )

    def recently_replied_user(self, username: str, cooldown_days: int = 7) -> bool:
        cutoff = int(time.time()) - cooldown_days * 86400
        return (
            self.conn.execute(
                "SELECT 1 FROM actions WHERE username = ? AND created_at > ?",
                (username.lower(), cutoff),
            ).fetchone()
            is not None
        )

    def count_today(self, only_links: bool = False) -> int:
        start_of_day = int(
            dt.datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        )
        if only_links:
            q = "SELECT COUNT(*) FROM actions WHERE created_at >= ? AND has_link = 1 AND action_type = 'reply'"
        else:
            q = "SELECT COUNT(*) FROM actions WHERE created_at >= ? AND action_type = 'reply'"
        return int(self.conn.execute(q, (start_of_day,)).fetchone()[0])

    def normals_since_last_link(self) -> int:
        rows = self.conn.execute(
            "SELECT has_link FROM actions WHERE action_type = 'reply' ORDER BY id DESC LIMIT 20"
        ).fetchall()
        count = 0
        for (has_link,) in rows:
            if has_link:
                break
            count += 1
        return count

    def last_action_at(self) -> int:
        row = self.conn.execute("SELECT MAX(created_at) FROM actions WHERE action_type = 'reply'").fetchone()
        return int(row[0] or 0)

    def record_action(
        self, post_id: str, username: str, action_type: str, has_link: bool, text: str
    ) -> None:
        self.conn.execute(
            """
            INSERT OR IGNORE INTO actions
            (post_id, username, action_type, has_link, reply_text, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (post_id, username.lower(), action_type, int(has_link), text, int(time.time())),
        )
        self.conn.commit()


def render_spintax(template: str) -> str:
    pattern = re.compile(r"\{([^{}]+)\}")
    while pattern.search(template):
        template = pattern.sub(lambda m: random.choice(m.group(1).split("|")), template)
    return template.strip()


def is_within_active_hours(start_hour: int, end_hour: int) -> bool:
    hour = dt.datetime.now().hour
    return start_hour <= hour < end_hour


def filter_candidate(post: ThreadPost, cfg: dict[str, Any], store: StateStore) -> bool:
    now = int(time.time())
    max_age_sec = int(cfg.get("max_post_age_hours", 6)) * 3600
    max_replies = int(cfg.get("max_existing_replies", 15))
    intent_words = [w.lower() for w in cfg.get("intent_keywords", [])]
    blacklist_users = {u.lower() for u in cfg.get("blacklist_usernames", [])}

    if not post.code:
        # Tanpa code, URL jatuh ke halaman profil — browser bisa
        # mengklik Reply di post acak. Tolak kandidatnya.
        return False
    if post.username.lower() in blacklist_users:
        return False
    if post.taken_at and (now - post.taken_at) > max_age_sec:
        return False
    if post.reply_count > max_replies:
        return False
    if store.already_replied_post(post.post_id):
        return False
    if store.recently_replied_user(post.username, cooldown_days=7):
        return False
    if intent_words and not any(w in post.text.lower() for w in intent_words):
        return False
    return True


def run_cycle(config_path: str, dry_run: bool = False) -> None:
    with open(config_path, encoding="utf-8") as f:
        cfg = json.load(f)

    if dry_run:
        # Dry-run murni: validasi config + render template saja.
        # Tanpa search live, tanpa launch browser, tanpa sentuh akun.
        for camp in cfg["campaigns"]:
            for q in camp["search_queries"]:
                print(f"[DRY-RUN] query={q!r} campaign={camp['name']}")
            for tmpl in camp["normal_reply_templates"] + camp["affiliate_reply_templates"]:
                print(f"[DRY-RUN] template -> {render_spintax(tmpl)}")
        print("[DRY-RUN] selesai, tidak ada request/network/browser.")
        return

    store = StateStore(cfg.get("db_path", DB_PATH))
    locked, lock_msg = store.is_locked()
    if locked:
        print(f"[CIRCUIT BREAKER] {lock_msg}")
        return

    limits = cfg["limits"]
    if not dry_run and not is_within_active_hours(
        limits["active_start_hour"], limits["active_end_hour"]
    ):
        print("[SKIP] Di luar jam aktif manusia.")
        return

    today_total = store.count_today(only_links=False)
    today_links = store.count_today(only_links=True)
    if today_total >= limits["max_replies_per_day"]:
        print(f"[SKIP] Kuota harian tercapai ({today_total}/{limits['max_replies_per_day']}).")
        return

    # Jeda minimum juga antar-cycle (cron berdekatan tidak boleh menembus).
    last = store.last_action_at()
    min_gap = int(limits.get("min_gap_seconds", 420))
    if last and int(time.time()) - last < min_gap:
        print(f"[SKIP] Aksi terakhir {int(time.time())-last}s lalu < jeda minimum {min_gap}s.")
        return

    radar = ThreadsRadarClient.from_env(cfg.get("env_path", ".env"))
    replier = BrowserThreadsReplier(
        profile_dir=cfg.get("browser_profile_dir", "./chrome_profile_main"),
        headless=bool(cfg.get("headless", False)),
        proxy=load_env_file(cfg.get("env_path", ".env")).get("MAIN_PROXY") or None,
    )

    campaigns = list(cfg["campaigns"])
    random.shuffle(campaigns)
    actions_this_cycle = 0
    max_per_cycle = int(limits.get("max_replies_per_cycle", 2))

    for camp in campaigns:
        if actions_this_cycle >= max_per_cycle:
            break
        query = random.choice(camp["search_queries"])
        print(f"[RADAR] Cari query: {query!r}")
        try:
            posts, _ = radar.post_search(query, first=15, recent=False)
        except DocIdRotatedError as e:
            print(f"[DOC_ID ROTATED] {e} — harvest ulang, berhenti rapi.")
            return
        except FlaggedError as e:
            print(f"[RADAR FLAGGED] Radar kena flag: {e}")
            store.trip_breaker(e.reason, hours=int(limits.get("cooldown_hours_on_flag", 36)))
            return

        candidates = [p for p in posts if filter_candidate(p, camp, store)]
        print(f"[RADAR] Ditemukan {len(posts)} post, lolos filter: {len(candidates)}")
        random.shuffle(candidates)

        for post in candidates:
            if actions_this_cycle >= max_per_cycle:
                break

            normals_done = store.normals_since_last_link()
            min_normals_ratio = int(limits.get("normal_replies_per_link", 3))
            can_send_link = (
                today_links < limits["max_link_replies_per_day"]
                and normals_done >= min_normals_ratio
            )

            if can_send_link:
                text = render_spintax(random.choice(camp["affiliate_reply_templates"]))
                has_link = True
            else:
                text = render_spintax(random.choice(camp["normal_reply_templates"]))
                has_link = False

            print(f"[REPLY] target={post.url} | link={has_link} | text={text}")
            try:
                replier.reply_to_post(post.url, text, dry_run=dry_run)
                if not dry_run:
                    store.record_action(post.post_id, post.username, "reply", has_link, text)
                    if has_link:
                        today_links += 1
                    today_total += 1
                actions_this_cycle += 1
            except FlaggedError as e:
                print(f"[HARD STOP] Akun utama terdeteksi flag: {e}")
                store.trip_breaker(e.reason, hours=int(limits.get("cooldown_hours_on_flag", 36)))
                return

            if actions_this_cycle < max_per_cycle:
                pause = random.uniform(limits["min_gap_seconds"], limits["max_gap_seconds"])
                print(f"[PACE] Tunggu {pause:.0f} detik sebelum aksi berikutnya...")
                if not dry_run:
                    time.sleep(pause)


def run_official_post(config_path: str, dry_run: bool = False) -> None:
    with open(config_path, encoding="utf-8") as f:
        cfg = json.load(f)

    posts = cfg.get("official_posts", [])
    if not posts:
        print("Tidak ada antrean official_posts di config.")
        return

    store = StateStore(cfg.get("db_path", DB_PATH))
    fresh = [
        it for it in posts
        if not store.already_replied_post(
            "official:" + hashlib.sha256(it["main_text"].encode()).hexdigest()[:16]
        )
    ]
    if not fresh:
        print("Semua official_posts sudah pernah terbit (dedup).")
        return
    item = random.choice(fresh)
    main_text = render_spintax(item["main_text"])
    aff_reply = render_spintax(item["affiliate_reply"])
    if dry_run:
        print(f"[DRY-RUN OFFICIAL]\nMain : {main_text}\nReply: {aff_reply}")
        return

    client = OfficialThreadsClient.from_env(cfg.get("env_path", ".env"))
    root_id, reply_id = client.publish_post_with_affiliate_reply(
        main_text=main_text,
        affiliate_reply_text=aff_reply,
        topic_tag=item.get("topic_tag"),
    )
    store.record_action(
        "official:" + hashlib.sha256(item["main_text"].encode()).hexdigest()[:16],
        "official", "official_post", True, main_text,
    )
    print(f"[OFFICIAL OK] root_id={root_id} | reply_id={reply_id}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Hybrid Threads Affiliate Automation")
    parser.add_argument("mode", choices=["login", "run", "official-post"])
    parser.add_argument("--config", default="campaigns.json")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if args.mode == "login":
        # Pakai profile_dir + proxy yang sama dengan mode run, supaya
        # sesi login tersimpan di folder/IP yang benar.
        cfg: dict[str, Any] = {}
        try:
            with open(args.config, encoding="utf-8") as f:
                cfg = json.load(f)
        except (OSError, json.JSONDecodeError):
            pass
        env_path = cfg.get("env_path", ".env")
        BrowserThreadsReplier(
            profile_dir=cfg.get("browser_profile_dir", "./chrome_profile_main"),
            headless=False,
            proxy=load_env_file(env_path).get("MAIN_PROXY") or None,
        ).login_interactive()
    elif args.mode == "run":
        run_cycle(args.config, dry_run=args.dry_run)
    elif args.mode == "official-post":
        run_official_post(args.config, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
