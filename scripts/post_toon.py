"""Post today's Toon Ammar film: Instagram @toonammar (Reel) + YouTube (same channel, «حكاوي عمار» playlist).

Run by the "Toon Ammar daily" workflow at 20:00 Cairo, with the toonammar repo checked out at ./toon (it is
the film store: config.yaml line-up, posts/<slug>/, covers/<slug>.jpg, state/posted.json; each film is the
release <slug>). Safe to run more than once a day: it posts at most one film per Cairo day.

    python scripts/post_toon.py [--slug salah] [--youtube-only salah]

The film of the day = the first legend in the line-up that is not posted yet and whose release, cover and
captions exist. Nothing ready -> a warning (the PC has not made the next film yet), and no post.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import upload_toon  # noqa: E402

TOON = Path(os.environ.get("TOON_DIR", "toon"))
REPO = "Ammarattia94/toonammar"
GRAPH = "https://graph.facebook.com/v21.0"
CAIRO = ZoneInfo("Africa/Cairo")


def gh_release(http: httpx.Client, slug: str) -> dict | None:
    r = http.get(f"https://api.github.com/repos/{REPO}/releases/tags/{slug}")
    return r.json() if r.status_code == 200 else None


def ready(http: httpx.Client, slug: str) -> dict | None:
    d = TOON / "posts" / slug
    if not ((d / "instagram.txt").exists() and (d / "youtube.json").exists() and (TOON / "covers" / f"{slug}.jpg").exists()):
        return None
    rel = gh_release(http, slug)
    if not rel:
        return None
    asset = next((a for a in rel.get("assets", []) if a["name"].endswith(".mp4")), None)
    return {"slug": slug, "video": asset["browser_download_url"]} if asset else None


def ig(method: str, path: str, **data) -> dict:
    tok = os.environ["TOON_IG_TOKEN"]
    with httpx.Client(timeout=120) as c:
        r = c.post(f"{GRAPH}/{path}", data={**data, "access_token": tok}) if method == "POST" else \
            c.get(f"{GRAPH}/{path}", params={**data, "access_token": tok})
    if r.status_code >= 400:
        raise RuntimeError(f"Instagram {r.status_code}: {r.text[:400]}")
    return r.json()


def post_reel(video_url: str, cover_url: str, caption: str) -> dict:
    uid = os.environ["TOON_IG_USER_ID"]
    cid = ig("POST", f"{uid}/media", media_type="REELS", video_url=video_url, caption=caption, cover_url=cover_url,
             share_to_feed="true")["id"]
    for _ in range(120):                              # Instagram fetches and processes the video (up to ~10 min)
        st = ig("GET", cid, fields="status_code,status")
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram could not process the video: {st}")
        time.sleep(5)
    else:
        raise RuntimeError("Instagram is still processing after 10 minutes")
    mid = ig("POST", f"{uid}/media_publish", creation_id=cid)["id"]
    return {"media_id": mid, "permalink": ig("GET", mid, fields="permalink").get("permalink", "")}


def save(posted: dict, msg: str) -> None:
    f = TOON / "state" / "posted.json"
    f.write_text(json.dumps(posted, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    git = ["git", "-C", str(TOON)]
    subprocess.run(git + ["config", "user.name", "toon-bot"], check=True)
    subprocess.run(git + ["config", "user.email", "toon-bot@users.noreply.github.com"], check=True)
    subprocess.run(git + ["add", "state/posted.json"], check=True)
    subprocess.run(git + ["commit", "-q", "-m", msg], check=True)
    for _ in range(4):
        if subprocess.run(git + ["push", "-q"]).returncode == 0:
            return
        subprocess.run(git + ["pull", "-q", "--rebase"], check=False)
    raise RuntimeError("could not push state/posted.json")


def summary(text: str) -> None:
    print(text, flush=True)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text + "\n")


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--slug", default="")
    a.add_argument("--youtube-only", default="", help="only upload this posted film to YouTube")
    args = a.parse_args()
    cfg = yaml.safe_load((TOON / "config.yaml").read_text(encoding="utf-8"))
    posted = json.loads((TOON / "state" / "posted.json").read_text(encoding="utf-8"))
    http = httpx.Client(timeout=60, follow_redirects=True)
    today = datetime.now(CAIRO).date()

    # 1. a film posted on Instagram that never reached YouTube (the upload failed last time) goes up first
    for p in posted["posts"]:
        if p.get("kind") == "film" and not p.get("youtube") and (not args.youtube_only or p["id"] == args.youtube_only):
            try:
                vid = upload_toon.main(p["id"])
                p["youtube"] = vid
                save(posted, f"{p['title']} on YouTube: {vid}")
                summary(f"YouTube: {p['title']} https://youtu.be/{vid}")
            except Exception as exc:  # noqa: BLE001 - Instagram is done; YouTube is tried again next run
                print(f"::warning::YouTube upload of {p['id']} failed: {exc}")
    if args.youtube_only:
        return 0

    # 2. today's film
    if any(datetime.fromisoformat(p["at"]).astimezone(CAIRO).date() == today for p in posted["posts"]) and not args.slug:
        summary("Today's film is already posted.")
        return 0
    done = {p["id"] for p in posted["posts"]}
    order = [x["slug"] for x in cfg["lineup"]["legends"]]
    names = {x["slug"]: x["name"] for x in cfg["lineup"]["legends"]}
    film = None
    for slug in ([args.slug] if args.slug else [s for s in order if s not in done]):
        film = ready(http, slug)
        if film:
            break
    if not film:
        print("::warning::No Toon Ammar film is ready to post. The PC makes the next films (anime-football / toonammar studio).")
        summary("No film ready today.")
        return 0
    slug = film["slug"]
    meta = json.loads((TOON / "posts" / slug / "youtube.json").read_text(encoding="utf-8"))
    caption = (TOON / "posts" / slug / "instagram.txt").read_text(encoding="utf-8").strip()
    cover = f"https://raw.githubusercontent.com/{REPO}/main/covers/{slug}.jpg"
    res = post_reel(film["video"], cover, caption)
    entry = {"id": slug, "title": meta.get("short_title") or names.get(slug, slug.title()), "kind": "film",
             "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), **res}
    posted["posts"].append(entry)
    save(posted, f"Posted {entry['title']} on Instagram")
    summary(f"Instagram: {entry['title']} {res['permalink']}")
    try:
        vid = upload_toon.main(slug)
        entry["youtube"] = vid
        save(posted, f"{entry['title']} on YouTube: {vid}")
        summary(f"YouTube: https://youtu.be/{vid}")
    except Exception as exc:  # noqa: BLE001 - tried again at the next run (step 1)
        print(f"::warning::YouTube upload failed, the next run tries again: {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
