"""Post today's Toon Ammar film: Instagram @toonammar (Reel) + YouTube (same channel, «حكاوي عمار» playlist).

Run by the "Toon Ammar daily" workflow from the posting time (config lineup.time, 18:00 Cairo; its own crons, plus the hakam
watcher, which starts it when that time has passed and nothing is posted yet). Never posts before that time. The toonammar repo is checked out at ./toon: it is the film store
(config.yaml line-up, posts/<slug>/, covers/<slug>.jpg, state/posted.json; each film is the release <slug>).

Safe to run any number of times:
- one film per Cairo day;
- before posting, Instagram itself is asked whether today's film is already up (a run that posted but could not
  save its record would otherwise post it again); the same for YouTube (the channel's uploads are searched by title);
- a film that reached Instagram but not YouTube is uploaded at the next run.

    python scripts/post_toon.py [--slug salah-95]

Exit code 1 (red run + Telegram alert from the workflow) whenever something failed and needs another try.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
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


def post_time(cfg: dict) -> tuple[int, int]:
    """The daily posting time in Cairo, from the toonammar config (lineup.time, "18:00")."""
    h, m = str(cfg["lineup"].get("time", "18:00")).split(":")
    return int(h), int(m)


def gh_headers() -> dict:
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    return {"Authorization": f"Bearer {tok}"} if tok else {}


def gh_release(http: httpx.Client, slug: str) -> dict | None:
    """The film's release; None only when GitHub says it does not exist (404). Any other error is raised, so a
    GitHub hiccup is a red run that is tried again, never a silent "no film today"."""
    for attempt in range(4):
        try:
            r = http.get(f"https://api.github.com/repos/{REPO}/releases/tags/{slug}", headers=gh_headers())
            if r.status_code == 404:
                return None
            r.raise_for_status()
            return r.json()
        except httpx.HTTPError:
            if attempt == 3:
                raise
            time.sleep(10 * (attempt + 1))
    return None


def ready(http: httpx.Client, slug: str) -> dict | None:
    d = TOON / "posts" / slug
    if not ((d / "instagram.txt").exists() and (d / "youtube.json").exists() and (TOON / "covers" / f"{slug}.jpg").exists()):
        return None
    rel = gh_release(http, slug)
    if not rel:
        return None
    asset = next((a for a in rel.get("assets", []) if a["name"].endswith(".mp4")), None)
    return {"slug": slug, "video": asset["browser_download_url"]} if asset else None


def ig(method: str, path: str, tries: int = 3, **data) -> dict:
    """One Graph call. 5xx and network errors are tried again; 4xx are raised at once (retrying cannot help)."""
    tok = os.environ["TOON_IG_TOKEN"]
    for attempt in range(tries):
        try:
            with httpx.Client(timeout=120) as c:
                r = c.post(f"{GRAPH}/{path}", data={**data, "access_token": tok}) if method == "POST" else \
                    c.get(f"{GRAPH}/{path}", params={**data, "access_token": tok})
            if r.status_code < 500:
                if r.status_code >= 400:
                    raise RuntimeError(f"Instagram {r.status_code}: {r.text[:400]}")
                return r.json()
            err = RuntimeError(f"Instagram {r.status_code}: {r.text[:300]}")
        except httpx.HTTPError as exc:
            err = exc
        if attempt < tries - 1:
            time.sleep(15 * (attempt + 1))
    raise err


def on_instagram(caption: str, hours: float = 30) -> dict | None:
    """Is a post with this caption already on the account (posted in the last `hours`)? Then return it."""
    key = caption.strip()[:60]
    items = ig("GET", f"{os.environ['TOON_IG_USER_ID']}/media", fields="id,caption,permalink,timestamp", limit=10).get("data", [])
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    for m in items:
        at = datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
        if at >= since and (m.get("caption") or "").strip()[:60] == key:
            return {"media_id": m["id"], "permalink": m.get("permalink", ""), "at": at.astimezone(timezone.utc).isoformat()}
    return None


def post_reel(video_url: str, cover_url: str, caption: str) -> dict:
    uid = os.environ["TOON_IG_USER_ID"]
    import agency_gate
    caption = agency_gate.normalize(caption)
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
    try:
        mid = ig("POST", f"{uid}/media_publish", tries=1, creation_id=cid)["id"]
    except Exception:
        time.sleep(30)                                # did it go out anyway? (a timeout after Instagram published)
        found = on_instagram(caption, hours=1)
        if found:
            return found
        raise
    try:
        link = ig("GET", mid, fields="permalink").get("permalink", "")
    except Exception:  # noqa: BLE001 - the post is out; the link is only for the dashboard
        link = ""
    return {"media_id": mid, "permalink": link}


def save(posted: dict, msg: str) -> None:
    """Commits state/posted.json to toonammar. Rebases on top of any newer commit; undoes a stuck rebase."""
    f = TOON / "state" / "posted.json"
    git = ["git", "-C", str(TOON)]
    subprocess.run(git + ["config", "user.name", "toon-bot"], check=True)
    subprocess.run(git + ["config", "user.email", "toon-bot@users.noreply.github.com"], check=True)
    for attempt in range(6):
        f.write_text(json.dumps(posted, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        subprocess.run(git + ["add", "state/posted.json"], check=True)
        subprocess.run(git + ["commit", "-q", "-m", msg], check=False)     # nothing new to commit is fine
        if subprocess.run(git + ["push", "-q"]).returncode == 0:
            return
        if subprocess.run(git + ["pull", "-q", "--rebase", "-X", "theirs"]).returncode != 0:
            subprocess.run(git + ["rebase", "--abort"], check=False)
            subprocess.run(git + ["fetch", "-q"], check=False)
            subprocess.run(git + ["reset", "-q", "--hard", "origin/main"], check=False)
            fresh = json.loads(f.read_text(encoding="utf-8"))            # keep the other side's entries, add ours
            mine = {p["id"]: p for p in posted["posts"]}
            posted = {**fresh, "posts": [mine.pop(p["id"], p) for p in fresh["posts"]] + list(mine.values())}
        time.sleep(5 * (attempt + 1))
    raise RuntimeError("could not save state/posted.json to the toonammar repo (6 tries)")


def summary(text: str) -> None:
    print(text, flush=True)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text + "\n")


def telegram(text: str) -> None:
    tok, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if tok and chat:
        try:
            httpx.post(f"https://api.telegram.org/bot{tok}/sendMessage", data={"chat_id": chat, "text": text}, timeout=30)
        except httpx.HTTPError:
            pass


def youtube(entry: dict, posted: dict) -> bool:
    """Uploads a posted film to YouTube unless the channel has it already. True when it is on YouTube."""
    from hakam.publish.priority import weekly_pending
    if weekly_pending():
        summary("Daily film queued for YouTube until both Friday videos are uploaded.")
        return False
    meta = json.loads((TOON / "posts" / entry["id"] / "youtube.json").read_text(encoding="utf-8"))
    vid = upload_toon.find_uploaded(meta["title"]) or upload_toon.main(entry["id"], set_cover=False)
    entry["youtube"] = vid
    save(posted, f"{entry['title']} on YouTube: {vid}")
    summary(f"YouTube: {entry['title']} https://youtu.be/{vid}")
    return True


def covers(posted: dict) -> list[str]:
    """Submit the portrait once and check actual Shorts tiles on subsequent runs."""
    from toon_grid import check_cover
    problems, yt = [], None

    def send(vid, art):
        nonlocal yt
        yt = yt or upload_toon.login()
        yt.set_thumbnail(vid, art)

    for p in posted["posts"]:
        if not p.get("youtube") or p.get("yt_cover"):
            continue
        jpg = TOON / "covers" / f"{p['id']}.jpg"
        if not jpg.is_file():
            problems.append(f"Missing YouTube artwork for {p['id']}")
            continue
        try:
            before = dict(p)
            message = check_cover(p, jpg.read_bytes(), send)
            if p != before:
                save(posted, f"{p['title']}: YouTube thumbnail {message}")
            summary(f"YouTube thumbnail {message}: {p['title']} https://youtu.be/{p['youtube']}")
            if not p.get("yt_cover"):
                print(f"::warning::Shorts grid for {p['id']}: {message}")
        except Exception as exc:
            problems.append(f"YouTube cover of {p['title']}: {str(exc)[:300]}")
    return problems


def check() -> int:
    """Morning check, hours before the evening post: the Instagram and YouTube logins work and today's film is ready."""
    for c in covers(json.loads((TOON / "state" / "posted.json").read_text(encoding="utf-8"))):
        print(f"::warning::{c}")                      # a missing cover never fails the morning check
    bad = []
    try:
        ig("GET", os.environ["TOON_IG_USER_ID"], fields="username")
    except Exception as exc:  # noqa: BLE001
        bad.append(f"Instagram login for @toonammar does not work: {str(exc)[:200]}")
    try:
        upload_toon.login()._access_token()
    except Exception as exc:  # noqa: BLE001
        bad.append(f"YouTube login does not work: {str(exc)[:200]}")
    cfg = yaml.safe_load((TOON / "config.yaml").read_text(encoding="utf-8"))
    posted = json.loads((TOON / "state" / "posted.json").read_text(encoding="utf-8"))
    done = {p["id"] for p in posted["posts"]}
    http = httpx.Client(timeout=60, follow_redirects=True)
    todo = [x["slug"] for x in cfg["lineup"]["legends"] if x["slug"] not in done]
    ready_n = sum(1 for slug in todo[:40] if ready(http, slug))
    # the PC studio's folders (anime-football/toon/autopilot.py writes state/studio.json)
    try:
        st = json.loads((TOON / "state" / "studio.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    wait_ok, approved = len(st.get("waiting_ok", [])), len(st.get("approved", []))
    if st.get("updated") and (datetime.now(timezone.utc) - datetime.fromisoformat(st["updated"])).days >= 3:
        bad.append(f"The PC has not made films for {(datetime.now(timezone.utc) - datetime.fromisoformat(st['updated'])).days} days "
                   "(is it switched on?).")
    for p in st.get("problems", []):
        bad.append(f"Story {p['slug']} could not be made: {p['text'].splitlines()[1] if len(p['text'].splitlines()) > 1 else p['text']}"[:250])
    if ready_n == 0:
        bad.append(f"Reserve 0/14. No film is ready for tonight's {cfg['lineup'].get('time', '18:00')} post.")
    elif ready_n < 14:
        msg = (f"Toon Ammar reserve: {ready_n}/14 days ready. Finish {14-ready_n} more films. "
               f"{approved} in production, {wait_ok} awaiting checks or animation.")
        summary(msg)
        telegram(msg)
    for b in bad:
        print(f"::error::{b}")
    if bad:
        telegram("⚠️ Toon Ammar morning check:\n" + "\n".join("• " + b for b in bad))
        return 1
    summary(f"Logins work; {ready_n} film(s) ready, {approved} being made, {wait_ok} awaiting checks or animation.")
    return 0


def learn_film_caption(posted, now):
    """Only use measured public interactions at comparable post ages."""
    from agency_strategy import remember
    samples={}
    for item in posted.get("posts",[]):
        if not item.get("tag_variant") or not item.get("media_id"): continue
        if item["id"] in posted.get("strategy24",{}): continue
        age=(now-datetime.fromisoformat(item["at"])).total_seconds()/3600
        if not 24<=age<36: continue
        try:
            m=ig("GET", item["media_id"],tries=1,fields="like_count,comments_count")
            samples[item["id"]]={"at":item["at"],"read":now.isoformat(),"kind":item["tag_variant"],
                                  "likes":m["like_count"],"comments":m["comments_count"]}
        except Exception:
            print("Film metrics unavailable, keep current strategy")
    if samples:
        posted["strategy24"]=remember(posted.get("strategy24",{}),samples,now)
        save(posted,"Measure published film engagement")


def film_caption(original,posted,slug):
    from agency_strategy import winner
    prefix,sep,line=original.rpartition("\n")
    tags=line.split()
    if len(tags)<6 or not sep or not all(t.startswith("#") for t in tags): return original,None
    variant=winner(posted.get("strategy24",{}),["short","full"],slug)
    if not variant:
        variant="short" if sum(bool(p.get("tag_variant")) for p in posted["posts"])%2 else "full"
    if variant=="short":
        return prefix+sep+" ".join(tags[:4]+tags[-1:]),variant
    return original,variant


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--slug", default="")
    a.add_argument("--check", action="store_true", help="only check the logins and that a film is ready (morning run)")
    a.add_argument("--covers", action="store_true", help="only set missing YouTube covers (never posts)")
    args = a.parse_args()
    if args.check:
        return check()
    if args.covers:
        probs = covers(json.loads((TOON / "state" / "posted.json").read_text(encoding="utf-8")))
        for p in probs:
            print(f"::error::{p}")
        return 1 if probs else 0
    cfg = yaml.safe_load((TOON / "config.yaml").read_text(encoding="utf-8"))
    posted = json.loads((TOON / "state" / "posted.json").read_text(encoding="utf-8"))
    http = httpx.Client(timeout=60, follow_redirects=True)
    now = datetime.now(CAIRO)
    problems = []

    learn_film_caption(posted,now)

    # 1. a film on Instagram that never reached YouTube (the upload failed last time) goes up first
    for p in posted["posts"]:
        if p.get("kind") == "film" and not p.get("youtube") and (TOON / "posts" / p["id"] / "youtube.json").exists():
            try:
                youtube(p, posted)
            except Exception as exc:  # noqa: BLE001 - tried again at the next run
                problems.append(f"YouTube upload of {p['title']}: {exc}")

    # 2. today's film -- never before the posting time (a late morning timer once posted at 09:38)
    hh, mm = post_time(cfg)
    if not args.slug and now.date().isoformat() in map(str, cfg["lineup"].get("skip_dates", [])):
        summary(f"No Toons film scheduled for {now.date()} Cairo.")
    elif not args.slug and (now.hour, now.minute) < (hh, mm):
        summary(f"Not posting yet: the film goes out at {hh:02d}:{mm:02d} Cairo (now {now:%H:%M}).")
    elif any(datetime.fromisoformat(p["at"]).astimezone(CAIRO).date() == now.date() for p in posted["posts"]) and not args.slug:
        summary("Today's film is already posted.")
    else:
        done = {p["id"] for p in posted["posts"]}
        order = [x["slug"] for x in cfg["lineup"]["legends"]]
        names = {x["slug"]: x["name"] for x in cfg["lineup"]["legends"]}
        film = None
        for slug in ([args.slug] if args.slug else [s for s in order if s not in done]):
            film = ready(http, slug)
            if film:
                break
        if not film:
            print("::warning::No Toon Ammar film is ready to post.")
            summary("No film ready today.")
            if now.hour == hh and now.minute < mm + 45:        # one alert a day, from the first run
                telegram(f"🎬 Toon Ammar: no film is ready for today's {hh:02d}:{mm:02d} post. The PC needs to make the next films.")
        else:
            slug = film["slug"]
            meta = json.loads((TOON / "posts" / slug / "youtube.json").read_text(encoding="utf-8"))
            caption = (TOON / "posts" / slug / "instagram.txt").read_text(encoding="utf-8").strip()
            caption,variant=film_caption(caption,posted,slug)
            art = f"posts/{slug}/instagram.jpg" if (TOON / "posts" / slug / "instagram.jpg").is_file() else f"covers/{slug}.jpg"
            cover = f"https://raw.githubusercontent.com/{REPO}/main/{art}"
            res = on_instagram(caption)                        # already out (an earlier run could not save it)?
            if res:
                summary("Found today's film already on Instagram; recording it (no second post).")
            else:
                res = post_reel(film["video"], cover, caption)
            entry = {"id": slug,"tag_variant":variant, "title": meta.get("short_title") or names.get(slug, slug.title()), "kind": "film",
                     "at": res.pop("at", None) or datetime.now(timezone.utc).isoformat(timespec="seconds"), **res}
            posted["posts"] = [p for p in posted["posts"] if p["id"] != slug] + [entry]
            save(posted, f"Posted {entry['title']} on Instagram")
            summary(f"Instagram: {entry['title']} {res.get('permalink', '')}")
            try:
                youtube(entry, posted)
            except Exception as exc:  # noqa: BLE001 - tried again at the next run (step 1)
                problems.append(f"YouTube upload of {entry['title']}: {exc}")

    # 3. every film on YouTube carries its own cover (warned, not failed: the film is out either way)
    for c in covers(posted):
        print(f"::warning::{c}")

    for p in problems:
        print(f"::error::{p}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
