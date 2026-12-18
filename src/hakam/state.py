"""What has been posted (never repeat a player), players that failed the quality gates, and
each player's difficulty once known. Lives in state/posted.json, committed by the bot."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .config import STATE_PATH

RETRY_FAILED_AFTER_DAYS = 30


def empty() -> dict:
    return {"posts": [], "failed": [], "known": {}, "done_before": []}


def load(path: Path = STATE_PATH) -> dict:
    base = empty()
    if path.exists():
        base.update(json.loads(path.read_text(encoding="utf-8")))
    return base


def save(state: dict, path: Path = STATE_PATH) -> None:
    state["posts"] = state["posts"][-2000:]
    state["failed"] = state["failed"][-500:]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def posted_ids(state: dict) -> set[int]:
    """Players revealed in «من اللاعب؟» (game posts have no tm_id: their players stay available)."""
    return {int(p["tm_id"]) for p in state["posts"] if p.get("tm_id")} | {int(x) for x in state.get("done_before", [])}


def already_posted(state: dict, m: dict) -> bool:
    if m.get("game"):
        return any(p.get("id") == m["id"] for p in state["posts"])
    return int(m["tm_id"]) in posted_ids(state)


def post_entry(m: dict) -> dict:
    """What state/posted.json keeps about a post (media id, link and time are added by the caller)."""
    e = {"tm_id": m.get("tm_id"), "id": m["id"], "name": m["name_en"], "difficulty": m.get("difficulty", "")}
    if m.get("game"):
        e.update(game=m["game"], keys=m.get("keys", []), players=m.get("players", []))
    if m.get("career_slot"):
        e.update(career_slot=m["career_slot"], video_hash=m["video_hash"], name_ar=m.get("name_ar", ""),
                 template_id=m.get("assets", {}).get("template_id", ""))
    if m.get("game") == "cafe":
        e.update(part=m["part"], video_hash=m["video_hash"])
    return e


def blocked_ids(state: dict, now: datetime | None = None) -> set[int]:
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=RETRY_FAILED_AFTER_DAYS)
    return {int(f["tm_id"]) for f in state["failed"] if datetime.fromisoformat(f["at"]) > cutoff}


def record_failure(state: dict, tm_id: int, name: str, reason: str) -> None:
    state["failed"].append({"tm_id": tm_id, "name": name, "reason": reason[:300],
                            "at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
