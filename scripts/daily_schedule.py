"""Read-only Cairo posting plan. Run python -m scripts.daily_schedule for a local preview."""
import argparse
import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import httpx
import yaml
from PIL import Image, ImageDraw, ImageFont

from scripts import post_toon

CAIRO = post_toon.CAIRO
ROOT = Path(__file__).resolve().parents[1]


@dataclass
class Row:
    time: str
    channel: str
    kind: str
    title: str
    status: str = "Planned"
    cover: Path | None = None


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def hakam(day):
    plan = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf8"))["schedule"]
    source = ROOT / "cafe" / day.isoformat() / "release.json"
    release = read(source) if source.exists() else {}
    posted = {p["id"]: p for p in read(ROOT / "state/posted.json")["posts"]}
    for slot in plan["slots"]:
        if day.strftime("%Y-%m") == "2027-01":
            active = ("10:00", "13:00", "15:00", "19:00")
            if slot not in active and not (day.day == 1 and slot == "12:00"):
                continue
        if plan["games"][slot] == "crests":
            key = day.isoformat() + "T" + slot
            p = next((r for r in posted.values() if r.get("career_slot", "").startswith(key)), {})
            status = "On YouTube" if p.get("youtube") else "Planned"
            yield Row(slot, "Hakam", "Short", "خمّن اللاعب من الشعارات", status)
            continue
        part = release.get("slots", {}).get(slot)
        item = release.get("items", {}).get(part, {})
        p = posted.get(f"cafe-{release.get('episode')}-{part}", {})
        kind = "Video" if plan["games"][slot] == "full" else "Short"
        status = "Planned" if item.get("mp4") and item.get("jpg") else "Missing"
        if p.get("youtube"):
            status = "On YouTube"
        elif p.get("unconfirmed"):
            status = "Check YouTube"
        yield Row(slot, "Hakam", kind, item.get("title") or "No release prepared", status,
                  source.parent / f"{part}.jpg" if part else None)


def toons(day):
    folder = post_toon.TOON
    cfg = yaml.safe_load((folder / "config.yaml").read_text(encoding="utf8"))
    lineup = cfg["lineup"]
    posts = read(folder / "state/posted.json")["posts"]
    slot = "%02d:%02d" % post_toon.post_time(cfg)
    today = next((p for p in posts if datetime.fromisoformat(p["at"]).astimezone(CAIRO).date() == day), None)
    if today:
        status = "On YouTube" if today.get("youtube") else "On Instagram" if today.get("media_id") else "Check"
        yield Row(slot, "Toons", "Short", today["title"], status, folder / "covers" / f"{today['id']}.jpg")
    elif str(day) in map(str, lineup.get("skip_dates", [])):
        yield Row(slot, "Toons", "Off", "No film scheduled", "Off")
    else:
        done = {p["id"] for p in posts}
        with httpx.Client(timeout=12, follow_redirects=True) as client:
            for film in lineup["legends"]:
                slug = film["slug"]
                if slug in done:
                    continue
                try:
                    ready = post_toon.ready(client, slug)
                except httpx.HTTPError:
                    yield Row(slot, "Toons", "Short", film["name"], "Unverified")
                    break
                if ready:
                    yield Row(slot, "Toons", "Short", film["name"], cover=folder / "covers" / f"{slug}.jpg")
                    break
            else:
                yield Row(slot, "Toons", "Short", "No film ready", "Missing")
    if day.weekday() == 4:
        weekly = datetime(day.year, day.month, day.day, 17, 30, tzinfo=timezone.utc).astimezone(CAIRO)
        yield Row(weekly.strftime("%H:%M"), "Toons", "Video", "Weekly legends • requires 2 films", "Conditional")


def font(size, bold=False):
    if os.name == "nt":
        return ImageFont.truetype("arialbd.ttf" if bold else "arial.ttf", size)
    return ImageFont.truetype("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf", size)


def fit_title(title, width, height):
    # Keep each language's reading order inside its own tile.
    for size in range(42, 13, -2):
        face = font(size, True)
        lines = []
        for part in title.replace(" | ", "\n").replace(" — ", "\n").splitlines():
            line = ""
            for word in part.split():
                candidate = (line + " " + word).strip()
                if line and face.getlength(candidate) > width:
                    lines.append(line)
                    line = word
                else:
                    line = candidate
            lines.append(line)
        if len(lines) * (size + 13) <= height and all(face.getlength(s) <= width for s in lines):
            break
    return lines, size


def draw_plan(day, rows, path):
    ink, muted, green, blue, gold = "#F5F8FF", "#B9C9DB", "#66E8B6", "#93B9FF", "#FFD38B"
    height = 268 + ((len(rows)+1)//2)*588
    im = Image.new("RGB", (1440, height), "#0B1321")
    d = ImageDraw.Draw(im)

    def label(x, y, txt, size, color=ink, bold=False, anchor="lm"):
        d.text((x, y), txt, font=font(size, bold), fill=color, anchor=anchor)

    label(42, 52, day.strftime("%A   /   %d %B %Y").upper(), 30, green, True)
    label(42, 125, "Publishing schedule", 64, ink, True)
    label(1396, 130, "Cairo time", 37, muted, anchor="rm")
    for i, r in enumerate(rows):
        x, y = 32 + i%2*700, 198 + i//2*588
        color = green if r.channel == "Hakam" else blue
        d.rounded_rectangle((x, y, x+676, y+564), 26, fill="#19293E")
        label(x+25, y+57, r.time, 58, ink, True)
        label(x+649, y+56, r.channel + "  /  " + r.kind, 35, color, True, "rm")
        # Use the complete original cover, including the edges of vertical artwork.
        wide = r.kind == "Video"
        has_cover = r.cover and r.cover.is_file()
        if has_cover:
            with Image.open(r.cover) as cover:
                cover.thumbnail((624, 264) if wide else (242, 430), Image.Resampling.LANCZOS)
                cx, cy = (338, 240) if wide else (146, 323)
                im.paste(cover, (x+cx-cover.width//2, y+cy-cover.height//2))
        left = 296 if has_cover and not wide else 26
        center = x + (left + 650)//2
        top = 382 if wide and has_cover else 115
        lines, size = fit_title(r.title, 650-left, 482-top)
        for j, line in enumerate(lines):
            pos = (top+482+(2*j-len(lines)+1)*(size+13))//2
            label(center, y+pos, line, size, ink, True, "mm")
        tone = muted if r.status == "Planned" else green if r.status.startswith("On ") else gold
        label(center, y+521, r.status, 31, tone, True, "mm")
    label(42, height-36, "Hakam   /   YouTube only", 30, muted)
    label(1396, height-36, "Toons Shorts   /   YouTube  •  Instagram  •  TikTok", 30, muted, anchor="rm")
    im.save(path)


def send(path, day):
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    data = {"chat_id": os.environ["TELEGRAM_CHAT_ID"],
            "caption": day.strftime("Publishing schedule  •  %a, %d %b %Y  •  Cairo")}
    try:
        resp = httpx.post(f"https://api.telegram.org/bot{token}/sendPhoto", data=data,
                          files={"photo": ("schedule.png", path.read_bytes(), "image/png")}, timeout=40)
        if resp.is_success and resp.json().get("ok") and resp.json()["result"]["message_id"]:
            print(f"Telegram confirmed schedule delivery for {day}")
            return
    except (httpx.HTTPError, ValueError, KeyError):
        pass
    raise SystemExit("Telegram delivery unconfirmed. Check the chat before retrying.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("schedule.png"))
    parser.add_argument("--send-for", help="Send only if this is still today's Cairo date")
    args = parser.parse_args()
    day = datetime.now(CAIRO).date()
    rows = sorted([*hakam(day), *toons(day)], key=lambda r: r.time)
    draw_plan(day, rows, args.output)
    for row in rows:
        print(row.time, row.channel, row.kind, row.title, row.status)
    if args.send_for:
        if args.send_for != str(day) or datetime.now(CAIRO).date() != day:
            raise SystemExit("Stale delivery date")
        send(args.output, day)
