#!/usr/bin/env python3
"""Layer 3 — Browser Persistent Profile Replier (Playwright / Patchright).

Dipakai khusus untuk reply low-volume ke postingan orang lain memakai profil
Chrome asli yang sudah login manual (bukan urllib + UA Android).
"""
from __future__ import annotations

import os
import random
import time
from typing import Optional

from threads_radar import FlaggedError

try:
    from patchright.sync_api import sync_playwright
except ImportError:
    from playwright.sync_api import sync_playwright


class BrowserThreadsReplier:
    FLAG_TEXTS = (
        "try again later",
        "coba lagi nanti",
        "we restrict certain activity",
        "kami membatasi aktivitas",
        "log in to threads",
        "masuk ke threads",
        "you've been logged out",
        "anda telah keluar",
    )

    def __init__(
        self,
        profile_dir: str = "./chrome_profile_main",
        headless: bool = False,
        proxy: Optional[str] = None,
    ):
        self.profile_dir = os.path.abspath(profile_dir)
        self.headless = headless
        self.proxy = proxy

    def _launch_context(self, p):
        kwargs = {
            "user_data_dir": self.profile_dir,
            "headless": self.headless,
            "channel": "chrome",
            "viewport": {"width": 1366, "height": 840},
            "locale": "id-ID",
            "timezone_id": "Asia/Jakarta",
            "args": ["--disable-blink-features=AutomationControlled"],
        }
        if self.proxy:
            kwargs["proxy"] = {"server": self.proxy}
        return p.chromium.launch_persistent_context(**kwargs)

    def login_interactive(self) -> None:
        """Jalankan sekali di awal untuk login manual ke threads.com."""
        with sync_playwright() as p:
            ctx = self._launch_context(p)
            page = ctx.new_page()
            page.goto("https://www.threads.com/login", wait_until="domcontentloaded")
            print("Silakan login manual di jendela Chrome yang terbuka.")
            input("Tekan ENTER di terminal setelah berhasil masuk ke beranda Threads...")
            ctx.close()

    def _check_page_flagged(self, page) -> None:
        body_text = (page.inner_text("body") or "").lower()
        for kw in self.FLAG_TEXTS:
            if kw in body_text:
                raise FlaggedError(f"browser_flag:{kw}", 200, body_text[:300])

    def reply_to_post(self, post_url: str, reply_text: str, dry_run: bool = False) -> bool:
        if len(reply_text) > 500:
            raise ValueError("Teks reply melebihi 500 karakter.")

        with sync_playwright() as p:
            ctx = self._launch_context(p)
            try:
                page = ctx.new_page()
                page.goto(post_url, wait_until="domcontentloaded", timeout=45000)
                time.sleep(random.uniform(4.0, 8.0))
                self._check_page_flagged(page)

                page.mouse.wheel(0, random.randint(120, 320))
                time.sleep(random.uniform(2.5, 5.5))

                reply_btn = page.locator(
                    'svg[aria-label="Reply"], svg[aria-label="Balas"], '
                    'div[role="button"]:has-text("Reply"), div[role="button"]:has-text("Balas")'
                ).first
                reply_btn.click(timeout=15000)
                time.sleep(random.uniform(1.5, 3.0))

                textbox = page.locator('div[role="textbox"][contenteditable="true"]').first
                textbox.click(timeout=15000)
                for ch in reply_text:
                    page.keyboard.type(ch, delay=random.randint(35, 115))
                time.sleep(random.uniform(1.5, 3.5))

                if dry_run:
                    print(f"[DRY-RUN] Siap kirim reply ke {post_url}: {reply_text}")
                    return True

                post_btn = page.locator(
                    'div[role="button"]:has-text("Post"), div[role="button"]:has-text("Kirim")'
                ).last
                post_btn.click(timeout=15000)
                time.sleep(random.uniform(4.0, 7.0))
                self._check_page_flagged(page)
                # Verifikasi terkirim: teks reply muncul di halaman, atau
                # composer tertutup/kosong. Tanpa bukti -> gagal, bukan True buta.
                probe = reply_text.strip()[:60]
                body_text = page.inner_text("body") or ""
                composer = page.locator(
                    'div[role="textbox"][contenteditable="true"]'
                )
                try:
                    composer_gone = composer.count() == 0 or not (
                        composer.first.inner_text(timeout=3000) or ""
                    ).strip()
                except Exception:
                    # Composer detach di tengah cek = sudah tertutup
                    # setelah kirim. Anggap gone, jangan timeout 30 detik
                    # lalu gagal catat (risiko double-reply).
                    composer_gone = True
                if probe and probe in body_text:
                    return True
                if composer_gone:
                    return True
                raise RuntimeError(
                    "reply tidak terverifikasi terkirim (teks tidak muncul, "
                    "composer masih berisi) — cek manual sebelum retry"
                )
            finally:
                ctx.close()
