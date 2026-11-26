"""Telegram review notifications (optional: skipped silently when the secrets are not set)."""
from __future__ import annotations

import os
from pathlib import Path

import requests


def _creds():
    tok, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    return (tok, chat) if tok and chat else (None, None)


def run_url() -> str:
    srv, repo, rid = os.getenv("GITHUB_SERVER_URL"), os.getenv("GITHUB_REPOSITORY"), os.getenv("GITHUB_RUN_ID")
    return f"{srv}/{repo}/actions/runs/{rid}" if srv and repo and rid else ""


def message(text: str) -> bool:
    tok, chat = _creds()
    if not tok:
        print("[notify] Telegram not configured, skipping")
        return False
    r = requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                      data={"chat_id": chat, "text": text[:4000], "disable_web_page_preview": "true"}, timeout=60)
    print(f"[notify] sendMessage -> {r.status_code}")
    return r.ok


def video(path: Path, caption: str) -> bool:
    tok, chat = _creds()
    if not tok:
        print("[notify] Telegram not configured, skipping")
        return False
    with open(path, "rb") as f:
        r = requests.post(f"https://api.telegram.org/bot{tok}/sendVideo",
                          data={"chat_id": chat, "caption": caption[:1000], "supports_streaming": "true",
                                "width": 1080, "height": 1920},
                          files={"video": f}, timeout=600)
    print(f"[notify] sendVideo -> {r.status_code}")
    if not r.ok:  # e.g. file too big for sendVideo: still tell the person
        message(caption + "\n\n(Video Telegram par nahi bhej paya; Actions run se artifact download karein.)")
    return r.ok
