from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "config.yaml"
POOL_PATH = ROOT / "players.yaml"
STATE_PATH = ROOT / "state" / "posted.json"
CACHE_DIR = ROOT / "cache"
CREST_DIR = ROOT / "assets" / "crests"      # committed: crests rarely change
FONT_DIR = ROOT / "assets" / "fonts"
QUEUE_DIR = ROOT / "queue"                   # episodes prepared ahead (optional)
OUT_DIR = ROOT / "out"
SITE_DIR = ROOT / "site"

USER_AGENT = "hakam-quiz-bot/0.1 (football quiz video renderer)"


def load_config(path: Path | None = None) -> dict[str, Any]:
    with open(path or CONFIG_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_pool(path: Path | None = None) -> list[dict[str, Any]]:
    with open(path or POOL_PATH, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return data.get("players", [])
