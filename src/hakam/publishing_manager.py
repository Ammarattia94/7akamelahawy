"""Agent 22 • Publishing Manager. See agents/22-publishing-manager.md."""

from hashlib import sha256
from .config import ROOT
import json

PREVIOUS_FULL = "cf1a57616246aedcead8fc9357ab1d518e21e3eaa76f8e70d345e8441b1c2451"
PREVIOUS_SHORT = "69b5b3974042deb12683015cd7d41fdcf546f6b3830cb2f9a54179dd174655b1"
PREVIOUS_CREST = "831f1d2f82273ec2e78c24a104c133889653f9a09d07529510ea8a92107c10ed"


def template_id(part):
    shared = [
        "src/hakam/render/" + name + ".py" for name in ("topic_menu", "menu", "pieces", "card", "video")
    ]
    files = shared + ["scripts/cafe_render/base.py"]
    if part == "Full":
        files.append("scripts/cafe_render/long_quiz.py")
    else:
        files.extend(
            "src/hakam/render/" + name + ".py"
            for name in ("first_frame", "first_frame_check", "portraits", "foley", "cafe_crests")
        )
        files.extend(["scripts/cafe_render/quizshorts.py", "scripts/category_shorts.py"])
    digest = sha256()
    for name in files:
        digest.update((ROOT / name).read_bytes().replace(b"\r\n", b"\n"))
    digest.update((ROOT / "assets/Logo-Grass.png").read_bytes())
    return digest.hexdigest()


def existing_booking(key, item, at, previous):
    """Allow only the old export already verified for this exact reservation."""
    if item.get("template_id") != previous or not at.startswith("2027-01-"):
        return False
    path = ROOT / "state/advance.json"
    if not path.is_file():
        return False
    entry = json.loads(path.read_bytes()).get(key, {})
    return bool(
        entry.get("verified")
        and entry.get("video")
        and entry.get("batch") == "jan-2027"
        and entry.get("at") == at
        and item.get("mp4") == entry.get("sha256")
        and entry["at"][:10] <= {
            PREVIOUS_CREST: "2027-01-10",
            PREVIOUS_SHORT: "2027-01-07",
            PREVIOUS_FULL: "2027-01-08",
        }.get(previous, "")
    )


def verify_release(manifest):
    part = manifest["part"]
    item = manifest["assets"]
    # Keep the exact approved, pre-booked January 1–8 episodes intact.
    if part == "Full" and item.get("template_id") == PREVIOUS_FULL:
        day = manifest.get("day", "")
        key = manifest.get("id", "")
        if ("2027-01-01" <= day <= "2027-01-08" and key == f"cafe-day-{day}-Full"
                and existing_booking(key, item, day + "T13:00:00+02:00", PREVIOUS_FULL)):
            return
    if part != "Full" and item.get("template_id") == PREVIOUS_SHORT:
        hour = {"Short-1": "15", "Short-2": "17", "Short-3": "19", "Short-4": "22"}.get(part, "")
        at = manifest.get("day", "") + "T" + hour + ":00:00+02:00"
        if existing_booking(manifest.get("id", ""), item, at, PREVIOUS_SHORT):
            return
    if item.get("template_id") != template_id(part) or (
        part != "Full"
        and (item.get("format") != "first-frame-v1" or item.get("video_cover_timestamp_ms") != 1600)
    ):
        raise ValueError(f"Publishing Manager HOLD: regenerate and review stale {part}")
