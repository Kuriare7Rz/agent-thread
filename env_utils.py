#!/usr/bin/env python3
"""Util .env kecil, stdlib saja.

Dipisah dari threads_radar supaya Layer 2 (threads_official, stdlib)
tidak ikut wajib install curl_cffi hanya untuk membaca .env.
"""
from __future__ import annotations

import os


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
