"""Dated one-off windows for approved, missed café Shorts. All times are Cairo wall times."""
import hashlib
import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from . import cafe
from .config import ROOT


def windows(cfg):
    schedule = cfg["schedule"]
    zone = ZoneInfo(schedule["timezone"])
    for item in schedule.get("recoveries", []):
        target = datetime.fromisoformat(item["at"]).replace(tzinfo=zone)
        source = datetime.fromisoformat(item["source"]).replace(tzinfo=zone)
        if target <= source or target.strftime("%H:%M") in schedule["slots"]:
            raise ValueError("Invalid or overlapping recovery")
        yield target, source, item


def current(cfg, now):
    return next((target for target, _, _ in windows(cfg)
                 if target <= now < target + timedelta(minutes=60)), None)


def staging_time(cfg, now, expected):
    """Prepare an explicitly requested dated Short up to five minutes early."""
    for target, _, _ in windows(cfg):
        if (expected == target.strftime("%Y-%m-%dT%H:%M")
                and now < target <= now + timedelta(minutes=5)):
            return target
    return now


def release(cfg, slot, history, root=ROOT):
    for target, source, plan in windows(cfg):
        if target != slot:
            continue
        folder = root / "cafe" / source.date().isoformat()
        data = json.loads((folder / "release.json").read_bytes())
        digest = hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        review = json.loads((folder / "agents.json").read_bytes())
        if (digest != plan["digest"] or len(review) != 11
                or any(r["status"] not in ("pass", "warning") for r in review.values())
                or review["22-publishing-manager"]["checked"]["release"] != digest
                or data["slots"][source.strftime("%H:%M")] != plan["part"]
                or not plan["part"].startswith("Short-")):
            raise ValueError("Recovery does not match the approved release")
        item = cafe.select(source, history, root)
        if item:
            item["recovery_at"] = target.isoformat()
        return item
    return cafe.select(slot, history, root)
