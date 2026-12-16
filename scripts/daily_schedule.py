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


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def hakam(day):
    plan = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf8"))["schedule"]
    source = ROOT / "cafe" / day.isoformat() / "release.json"
    release = read(source) if source.exists() else {}
    posted = {p["id"]: p for p in read(ROOT / "state/posted.json")["posts"]}
    for slot in plan["slots"]:
        part = release.get("slots", {}).get(slot)
        item = release.get("items", {}).get(part, {})
        p = posted.get(f"cafe-{release.get('episode')}-{part}", {})
        kind = "Video" if plan["games"][slot] == "full" else "Short"
        status = "Planned" if item.get("mp4") and item.get("jpg") else "Missing"
        if p.get("youtube"):
            status = "On YouTube"
        elif p.get("media_id"):
            status = "On Instagram"
        yield Row(slot, "Hakam", kind, item.get("title") or "No release prepared", status)


def toons(day):
    folder = post_toon.TOON
    cfg = yaml.safe_load((folder / "config.yaml").read_text(encoding="utf8"))
    lineup = cfg["lineup"]
    posts = read(folder / "state/posted.json")["posts"]
    slot = "%02d:%02d" % post_toon.post_time(cfg)
    today = next((p for p in posts if datetime.fromisoformat(p["at"]).astimezone(CAIRO).date() == day), None)
    if today:
        status = "On YouTube" if today.get("youtube") else "On Instagram" if today.get("media_id") else "Check"
        yield Row(slot, "Toons", "Short", today["title"], status)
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
                    yield Row(slot, "Toons", "Short", film["name"])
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


def draw_plan(day, rows, path):
    # Wrap each title separately so Arabic and English never reorder the time column.
    titlefont = font(36, True)
    blocks = []
    for r in rows:
        lines = []
        title = r.title
        if titlefont.getlength(title) > 684:
            title = title.replace(" | ", "\n", 1).replace(" — ", "\n", 1)
        for part in title.splitlines():
            line = ""
            for word in part.split():
                proposed = (line + " " + word).strip()
                if line and titlefont.getlength(proposed) > 684:
                    lines.append(line)
                    line = word
                else:
                    line = proposed
            lines.append(line)
        blocks.append((r, lines, max(144, 42 + 54 * len(lines))))
    height = 330 + sum(b[2] for b in blocks)
    ink, muted, green, blue, gold = "#F5F8FF", "#AFBFD6", "#64E4AD", "#93B8FF", "#FFD38B"
    im = Image.new("RGB", (1200, height), "#0C1422")
    d = ImageDraw.Draw(im)

    def label(x, y, txt, size, color=ink, bold=False, right=False):
        d.text((x, y), txt, font=font(size, bold), fill=color, anchor="rm" if right else "lm")

    label(52, 51, day.strftime("%A   /   %d %B %Y").upper(), 28, green, True)
    label(52, 123, "Publishing schedule", 56, ink, True)
    label(1148, 124, "Cairo time", 32, muted, right=True)
    for x, txt in [(52, "TIME"), (230, "CHANNEL"), (466, "TITLE")]:
        label(x, 205, txt, 25, muted, True)
    y = 239
    for i, (r, lines, h) in enumerate(blocks):
        color = green if r.channel == "Hakam" else blue
        d.rounded_rectangle((26, y, 1174, y+h-9), 18, fill="#18273C" if i % 2 == 0 else "#132136")
        mid = y + h // 2 - 5
        label(52, mid-21, r.time, 40, ink, True)
        label(52, mid+26, r.kind, 27, muted)
        label(230, mid-21, r.channel, 38, color, True)
        label(230, mid+26, r.status, 25, gold if r.status in ("Missing", "Unverified", "Check", "Conditional") else muted)
        rtl = any("\u0600" <= c <= "\u06ff" for c in r.title)
        for j, line in enumerate(lines):
            size = min(36, int(36 * 684 / max(1, titlefont.getlength(line))))
            label(1148 if rtl else 466, mid + (2*j-len(lines)+1)*27, line, size, ink, True, rtl)
        y += h
    label(52, y+36, "Shorts   /   YouTube  •  Instagram  •  TikTok", 27, muted)
    label(1148, y+36, "Videos   /   YouTube", 27, muted, right=True)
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
