"""Telegram messages: the reel itself after it is posted, and text alerts.

Needs TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID (GitHub secrets); without them nothing is sent.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path

import httpx

log = logging.getLogger(__name__)


def _creds():
    return os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")


def send_video(video: Path, text: str, client: httpx.Client | None = None) -> bool:
    token, chat = _creds()
    if not token or not chat:
        return False
    http = client or httpx.Client(timeout=120)
    resp = http.post(f"https://api.telegram.org/bot{token}/sendVideo",
                     data={"chat_id": chat, "caption": text[:1024], "supports_streaming": "true"},
                     files={"video": (video.name, video.read_bytes(), "video/mp4")})
    if resp.status_code != 200:
        log.warning("telegram video failed: %s %s", resp.status_code, resp.text[:200])
        return False
    return True


def send_text(text: str, client: httpx.Client | None = None) -> bool:
    token, chat = _creds()
    if not token or not chat:
        return False
    http = client or httpx.Client(timeout=30)
    resp = http.post(f"https://api.telegram.org/bot{token}/sendMessage", data={"chat_id": chat, "text": text[:4000]})
    return resp.status_code == 200
