"""The Friday long videos on YouTube (16:9, 4K), run by the "Weekly long videos" workflow.

    python scripts/weekly.py hakam [--dry-run] [--limit N] [--preset fast]
    python scripts/weekly.py toon  [--dry-run] [--limit N] [--preset fast]

hakam: «اختبار الأسبوع», every حكم القهاوي reel posted in the last 7 days. The reels are not kept in the repo: each
posting run saves its reel as the "reel" artifact (kept 10 days), and this collects them through the GitHub API.
toon: Toon Ammar «this week's legends», every film posted in the last 7 days (state/posted.json in the toonammar
repo, checked out at ./toon; each film is the release <slug>).

Each video is posted once a week (state/weekly.json, keyed by the Friday's date). A hakam video never repeats a reel
of an earlier weekly video (each entry keeps the reels it used). `--now` posts a one-off hakam video today, any day,
from every reel still saved (the launch video of 14 Dec 2026); the next Friday then uses only newer reels. A dry run builds the video and its
cover into out/weekly/ and posts nothing. Exit code 1 when something failed (red run + Telegram message).
"""
from __future__ import annotations

import argparse
import io
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from hakam.publish.youtube import YouTube  # noqa: E402
from hakam.weekly.cut import noisy  # noqa: E402
from hakam.weekly.quiz import Question, Quiz  # noqa: E402
from hakam.weekly.toon import Legends, Story  # noqa: E402

CAIRO = ZoneInfo("Africa/Cairo")
REPO = os.environ.get("GITHUB_REPOSITORY", "Ammarattia94/7akamelahawy")
TOON_REPO = "Ammarattia94/toonammar"
TOON = Path(os.environ.get("TOON_DIR", ROOT / "toon"))
STATE = ROOT / "state" / "weekly.json"
OUT = ROOT / "out" / "weekly"
HAKAM_PLAYLIST = "حكم القهاوي"
TOON_PLAYLIST = "Toons Ammar | Football Stories"


def say(text: str) -> None:
    print(text, flush=True)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text + "\n\n")


def telegram(text: str) -> None:
    tok, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if tok and chat:
        try:
            httpx.post(f"https://api.telegram.org/bot{tok}/sendMessage", data={"chat_id": chat, "text": text}, timeout=30)
        except httpx.HTTPError:
            pass


def gh() -> httpx.Client:
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not tok:
        tok = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True).stdout.strip()
    return httpx.Client(timeout=120, follow_redirects=True,
                        headers={"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"})


def week(now: datetime) -> tuple[datetime, str]:
    """(the start of the week's window, the Friday's date as the week's key: today on a Friday, else the coming one)."""
    local = now.astimezone(CAIRO)
    friday = local.date() + timedelta(days=(4 - local.weekday()) % 7)
    return now - timedelta(days=7), friday.isoformat()


def load_state() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_state(kind: str, key: str, entry: dict) -> None:
    """Commits state/weekly.json (rebasing on newer commits), so a video is never posted twice."""
    for attempt in range(6):
        st = load_state()
        st.setdefault(kind, {})[key] = entry
        STATE.write_text(json.dumps(st, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        if not os.environ.get("GITHUB_ACTIONS"):
            return
        git = ["git", "-C", str(ROOT)]
        subprocess.run(git + ["config", "user.name", "hakam-bot"], check=True)
        subprocess.run(git + ["config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com"], check=True)
        subprocess.run(git + ["add", str(STATE)], check=True)
        subprocess.run(git + ["commit", "-q", "-m", f"state: weekly {kind} video {key}"], check=False)
        if subprocess.run(git + ["push", "-q"]).returncode == 0:
            return
        # During rebase "ours" is upstream. Preserve the sibling job's ID on
        # conflict, then reapply our entry to that fresh state on the next pass.
        subprocess.run(git + ["pull", "-q", "--rebase", "-X", "ours"], check=True)
        time.sleep(5 * (attempt + 1))
    raise RuntimeError("could not save state/weekly.json (6 tries)")


# ---- the week's material --------------------------------------------------------------------------------------
def used_reels() -> set[str]:
    """The reels already in an earlier weekly video."""
    return {i for e in load_state().get("hakam", {}).values() for i in e.get("used", [])}


def hakam_questions(since: datetime, work: Path, limit: int = 0) -> list[Question]:
    posts = json.loads((ROOT / "state" / "posted.json").read_text(encoding="utf-8"))["posts"]
    used = used_reels()
    week_posts = [p for p in posts if p.get("at") and datetime.fromisoformat(p["at"]) >= since and p["id"] not in used]
    want = {p["id"]: p for p in week_posts}
    http = gh()
    found: dict[str, dict] = {}
    page = 1
    while True:                                     # newest first; a reel's artifact is the run that posted it
        r = http.get(f"https://api.github.com/repos/{REPO}/actions/artifacts",
                     params={"name": "reel", "per_page": 100, "page": page})
        r.raise_for_status()
        arts = r.json().get("artifacts", [])
        for a in arts:
            if a.get("expired") or datetime.fromisoformat(a["created_at"].replace("Z", "+00:00")) < since - timedelta(hours=6):
                continue
            z = http.get(a["archive_download_url"])
            if z.status_code != 200:
                continue
            with zipfile.ZipFile(io.BytesIO(z.content)) as zf:
                try:
                    m = json.loads(zf.read("out/manifest.json"))
                except KeyError:
                    continue
                if m.get("id") not in want or m["id"] in found:
                    continue
                video = work / "reels" / f"{m['id']}.mp4"
                video.parent.mkdir(parents=True, exist_ok=True)
                video.write_bytes(zf.read("site/" + m["video"]))
                found[m["id"]] = {"video": video, "game": m.get("game") or "who", "name": m.get("name_ar", "")}
        if len(arts) < 100 or not arts:
            break
        page += 1
    loud = [i for i, f in found.items() if noisy(f["video"])]
    if loud:                                        # made before the murmur bed was removed: never in a long video
        say(f"🔇 {len(loud)} reel(s) have a noisy sound bed and are left out: {', '.join(loud)}")
        for i in loud:
            del found[i]
    missing = [p["id"] for p in week_posts if p["id"] not in found and p["id"] not in loud]
    if missing:
        say(f"⚠️ {len(missing)} of the week's reels have no saved video and are left out: {', '.join(missing)}")
    qs = [Question(found[p["id"]]["game"], found[p["id"]]["video"], found[p["id"]]["name"], p["id"])
          for p in week_posts if p["id"] in found]
    return qs[:limit] if limit else qs


def toon_stories(since: datetime, work: Path, limit: int = 0) -> list[Story]:
    posted = json.loads((TOON / "state" / "posted.json").read_text(encoding="utf-8"))["posts"]
    films = [p for p in posted if p.get("kind", "film") == "film" and p.get("at")
             and datetime.fromisoformat(p["at"]) >= since]
    http = httpx.Client(timeout=600, follow_redirects=True)
    out = []
    for p in films[:limit] if limit else films:
        rel = gh().get(f"https://api.github.com/repos/{TOON_REPO}/releases/tags/{p['id']}")
        rel.raise_for_status()
        asset = next(a for a in rel.json()["assets"] if a["name"].endswith(".mp4"))
        film = work / "films" / f"{p['id']}.mp4"
        film.parent.mkdir(parents=True, exist_ok=True)
        with http.stream("GET", asset["browser_download_url"]) as r:
            r.raise_for_status()
            with open(film, "wb") as fh:
                for block in r.iter_bytes(1 << 20):
                    fh.write(block)
        name, _, sub = p["title"].partition(":")
        sub = sub.strip()
        out.append(Story(p["id"], name.strip(), sub[:1].upper() + sub[1:], TOON / "covers" / f"{p['id']}.jpg", film,
                         p.get("youtube", "")))
    return out


# ---- posting --------------------------------------------------------------------------------------------------
def thumbnail(img, path: Path) -> bytes:
    """A 1280x720 JPEG under YouTube's 2 MB limit."""
    from PIL import Image
    im = img.convert("RGB").resize((1280, 720), Image.Resampling.LANCZOS)
    for q in (92, 85, 75):
        im.save(path, quality=q)
        if path.stat().st_size < 2_000_000:
            break
    return path.read_bytes()


def post(kind: str, video: Path, cover: bytes, title: str, desc: str, tags: list[str], lang: str, playlist: str,
         key: str, used: list[str]) -> str:
    if kind == "toon":
        from upload_toon import login
        yt = login()
    elif kind == "hakam":
        yt = YouTube(os.environ["YT_CLIENT_ID"], os.environ["YT_CLIENT_SECRET"], os.environ["YT_REFRESH_TOKEN"])
    else:
        raise ValueError("Unknown channel")
    err = ""
    for attempt in (1, 2):
        try:
            vid = yt.upload_short(video, title, desc, tags, lang=lang)
            break
        except Exception as exc:                     # noqa: BLE001
            err = str(exc)
            say(f"YouTube upload attempt {attempt} failed: {err[:300]}")
            if "login failed" in err or "quota" in err.lower():
                raise
            time.sleep(60)
    else:
        raise RuntimeError(err)
    save_state(kind, key, {"youtube": vid, "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                           "title": title, "used": used})
    actions = [("cover", lambda: yt.set_thumbnail(vid, cover))]
    if kind == "hakam":
        actions.append(("playlist", lambda: yt.add_to_playlist(vid, yt.playlist(playlist))))
    for what, call in actions:
        try:
            call()
        except Exception as exc:                     # noqa: BLE001 - never undoes the post
            say(f"⚠️ YouTube {what}: {exc}")
    return vid


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=["hakam", "toon"])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int, default=0, help="only the first N questions/films (for a quick test)")
    ap.add_argument("--preset", default="fast", help="x264 preset (ultrafast for a quick test)")
    ap.add_argument("--now", action="store_true", help="hakam only: post today (any day) from every saved reel")
    a = ap.parse_args()
    now = datetime.now(timezone.utc)
    since, key = week(now)
    if a.now:
        if a.kind != "hakam":
            ap.error("--now is for the hakam video only")
        since, key = datetime(2000, 1, 1, tzinfo=timezone.utc), now.astimezone(CAIRO).date().isoformat()
    if not a.dry_run and not a.now and now.astimezone(CAIRO).weekday() != 4:
        say("The weekly videos are posted on Fridays only (Cairo): nothing posted today.")
        return 0
    if not a.dry_run and load_state().get(a.kind, {}).get(key):
        say(f"This week's {a.kind} video ({key}) is already on YouTube: nothing to do.")
        return 0
    work = OUT / a.kind
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    friday = datetime.fromisoformat(key).date()
    if a.kind == "hakam":
        qs = hakam_questions(since, work, a.limit)
        if len(qs) < 5:
            say(f"Only {len(qs)} reel(s) this week: no weekly video.")
            return 0 if a.dry_run else 1
        show = Quiz(qs, friday, work / "parts", a.preset)
        used = [q.id for q in qs]
        tags, lang, playlist, label = ["كورة", "كرة القدم", "football quiz", "اختبار كورة", "حكم القهاوي"], "ar", HAKAM_PLAYLIST, "اختبار الأسبوع"
    else:
        stories = toon_stories(since, work, a.limit)
        if len(stories) < 2:
            say(f"Only {len(stories)} film(s) this week: no weekly video.")
            return 0 if a.dry_run else 1
        show = Legends(stories, work / "parts", a.preset)
        used = [s.slug for s in stories]
        tags, lang, playlist, label = (["football stories", "football legends", "animation", "cartoon", "Toon Ammar",
                                        *[s.name for s in stories]], "en", TOON_PLAYLIST, "this week's legends")
    t0 = time.time()
    video, cover_img = show.build(work / f"{a.kind}-{key}.mp4", log=lambda s: print(s, flush=True))
    cover = thumbnail(cover_img, work / f"{a.kind}-{key}.jpg")
    title, desc = show.title(), show.description()
    (work / "youtube.json").write_text(json.dumps({"title": title, "description": desc, "tags": tags},
                                                  ensure_ascii=False, indent=1), encoding="utf-8")
    mins = (time.time() - t0) / 60
    say(f"Built {video.name}: {video.stat().st_size / 1e9:.2f} GB in {mins:.0f} min.\n{title}")
    if a.dry_run:
        say("Dry run: nothing posted.")
        return 0
    vid = post(a.kind, video, cover, title, desc, tags, lang, playlist, key, used)
    link = f"https://youtu.be/{vid}"
    say(f"Posted: {link}")
    telegram(f"🎬 Weekly video posted ({label}): {title}\n{link}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:                         # noqa: BLE001
        say(f"❌ {exc}")
        raise
