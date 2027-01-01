"""حكم القهاوي bot.

  python -m hakam check                 is a reel due now? (writes run=true/false for GitHub Actions)
  python -m hakam build [--player ID] [--game G]
                                        make the slot's game (config.yaml -> schedule.games) + caption
                                        -> out/manifest.json, site/
  python -m hakam publish --manifest out/manifest.json --base-url URL
  python -m hakam preview ID [ID ...]   render reels locally into out/preview/ (no state, no posting)
  python -m hakam prepare --count N     fetch episodes ahead into queue/ (if Transfermarkt blocks the cloud)
  python -m hakam pool-add "Name" ...   find players on Transfermarkt and add them to players.yaml
  python -m hakam pool-refill           add players from league squads now (also automatic when low)
  python -m hakam check-token           confirm the Instagram token (and the YouTube login) work
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import random
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from . import state as st
from . import recovery
from .config import ROOT, OUT_DIR, POOL_PATH, QUEUE_DIR, SITE_DIR, load_config, load_pool
from .episode import EpisodeError, load as load_episode, prepare
from .pool import refill
from .tm import Transfermarkt, TransfermarktError
from .writer import finish_caption

LIBRARY_DIR = QUEUE_DIR.parent / "library"     # players already revealed: material for the other games
RESERVE = 5                                    # the next «من اللاعب؟» players, never shown by another game

log = logging.getLogger("hakam")


def gh_output(**kv) -> None:
    path = os.environ.get("GITHUB_OUTPUT")
    lines = [f"{k}={str(v).lower() if isinstance(v, bool) else v}" for k, v in kv.items()]
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    for line in lines:
        print(line)


# ---- scheduling ----------------------------------------------------------------------------------
def _minutes(hhmm: str) -> int:
    h, m = map(int, hhmm.split(":"))
    return h * 60 + m


def in_active_hours(cfg: dict, now: datetime) -> bool:
    """Posting window in local time; it may cross midnight (e.g. 11:00 -> 00:30)."""
    sch = cfg["schedule"]
    local = now.astimezone(ZoneInfo(sch["timezone"]))
    t = local.hour * 60 + local.minute
    a, b = _minutes(sch.get("active_from", "11:00")), _minutes(sch.get("active_until", "00:30"))
    return a <= t < b if a < b else (t >= a or t < b)


def open_slot(cfg: dict, now: datetime) -> datetime | None:
    """The posting slot (config.yaml -> schedule.slots, Cairo times) that is open now: it opened
    at most `grace_hours` ago. A slot missed for longer than that is skipped, not posted late."""
    sch = cfg["schedule"]
    tz = ZoneInfo(sch["timezone"])
    local = now.astimezone(tz)
    grace = float(sch.get("grace_hours", 3)) * 3600
    best = None
    for back in (0, 1):                                   # a late-night slot may belong to yesterday
        day = (local - timedelta(days=back)).date()
        for hhmm in sch["slots"]:
            h, m = map(int, hhmm.split(":"))
            at = datetime(day.year, day.month, day.day, h, m, tzinfo=tz)
            if 0 <= (local - at).total_seconds() < grace and (best is None or at > best):
                best = at
    slot = recovery.current(cfg, now) or best
    expected = os.environ.get("HAKAM_EXPECTED_SLOT")
    if expected and (not slot or expected != slot.strftime("%Y-%m-%dT%H:%M")):
        return None
    return slot


def is_due(state: dict, cfg: dict, now: datetime) -> bool:
    """With schedule.slots: due once a slot opens, until a reel goes out for it. Otherwise: inside
    the active hours once `interval_hours` have passed since the last reel."""
    last = max((datetime.fromisoformat(p["at"]) for p in state["posts"]), default=None)
    if cfg["schedule"].get("slots"):
        slot = open_slot(cfg, now)
        if slot is None:
            return False
        # Only the explicitly paired predecessor may use a dated spacing exception.
        # The exact release ID and video hash are still checked in all three stages.
        if last is not None and recovery.current(cfg, now) == slot:
            for target, _, plan in recovery.windows(cfg):
                if target == slot and plan.get("after") and last < slot:
                    if all(p.get("id") == plan["after"] for p in state["posts"]
                           if datetime.fromisoformat(p["at"]) == last):
                        return now - last >= timedelta(minutes=plan["gap_minutes"])
        # Keep morning games inside their own half-hour. A noon post
        # must never consume or delay the separate YouTube full episode.
        if career_slot(cfg, slot):
            return (now < slot + timedelta(minutes=30)
                    and (last is None or last < slot - timedelta(minutes=30)))
        if cfg["schedule"].get("games", {}).get(slot.strftime("%H:%M")) == "full":
            last = max((datetime.fromisoformat(p["at"]) for p in state["posts"]
                        if not p.get("career_slot")), default=None)
        min_gap = float(cfg["schedule"].get("min_gap_hours", 2)) * 3600
        # 30 minutes early counts for the slot (a manual post just before it, say)
        return last is None or (last < slot - timedelta(minutes=30) and (now - last).total_seconds() >= min_gap)
    if not in_active_hours(cfg, now):
        return False
    if last is None:
        return True
    gap = float(cfg["schedule"].get("interval_hours", 5)) * 3600 - 600
    return (now - last).total_seconds() >= gap


def wanted_difficulty(state: dict, cfg: dict) -> str:
    rot = cfg["schedule"].get("rotation") or ["easy", "medium", "hard"]
    return rot[sum(1 for p in state["posts"] if not p.get("game")) % len(rot)]


# ---- choosing an episode -------------------------------------------------------------------------
def photo_ok(ep: dict, folder: Path, cfg: dict) -> bool:
    """The reveal must show the player: a real photo file, and (unless older photos are allowed) one from his current club."""
    rule = cfg.get("photo") or {}
    if not rule.get("require_photo", True):
        return True
    has = bool(ep.get("photo")) and (folder / "photo.jpg").exists() and (folder / "photo.jpg").stat().st_size > 2000
    return has and (bool(ep.get("photo_verified")) or rule.get("allow_older_photo", True))


def queued(state: dict, cfg: dict | None = None) -> list[Path]:
    cfg = cfg if cfg is not None else load_config()
    from .games import rested_players
    done = st.posted_ids(state)
    rested = rested_players(state)            # shown in a game lately: wait, don't drop them
    eps = []
    for d in sorted(QUEUE_DIR.glob("tm*")) if QUEUE_DIR.exists() else []:
        try:
            ep = json.loads((d / "episode.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if int(ep["tm_id"]) in done or not (ep.get("caption") and ep.get("name_ar")):   # complete episodes only
            continue
        if int(ep["tm_id"]) in rested:
            log.info("queue/%s (%s) was in a post this week; it waits", d.name, ep.get("name_en", ""))
            continue
        if not photo_ok(ep, d, cfg):
            log.warning("skip queue/%s (%s): no usable player photo, taking the next one", d.name, ep.get("name_en", ""))
            continue
        eps.append((ep.get("prepared_at", ""), d))
    return [d for _, d in sorted(eps)]


def candidates(state: dict, cfg: dict, now: datetime) -> list[dict]:
    from .games import rested_players
    skip = st.posted_ids(state) | st.blocked_ids(state, now) | rested_players(state, now)
    pool = [p for p in load_pool() if int(p["tm"]) not in skip]
    random.Random(now.strftime("%Y%m%d")).shuffle(pool)
    want = wanted_difficulty(state, cfg)
    known = state.get("known", {})

    def rank(p):  # wanted difficulty first, unknown next, other difficulties last
        d = p.get("difficulty") or known.get(str(p["tm"]))
        return 0 if d == want else (1 if d is None else 2)
    return sorted(pool, key=rank)


def make_episode(state: dict, cfg: dict, now: datetime, tm: Transfermarkt, player: int | None,
                 dest: Path, max_tries: int = 5) -> tuple[dict, bool]:
    """Returns (episode, state_changed). Tries pool players until one passes the quality gates."""
    changed = False
    if player:
        return prepare(player, dest / f"tm{player}", cfg, tm), changed
    want = wanted_difficulty(state, cfg)
    backup = None
    for p in candidates(state, cfg, now)[:max_tries]:
        tm_id = int(p["tm"])
        try:   # try-outs go to a scratch folder; only the chosen player lands in dest
            ep = prepare(tm_id, OUT_DIR / "candidates" / f"tm{tm_id}", cfg, tm, difficulty=p.get("difficulty"),
                         write_text=False)
        except EpisodeError as exc:
            log.warning("skip %s: %s", p.get("name", tm_id), exc)
            st.record_failure(state, tm_id, p.get("name", ""), str(exc)); changed = True
            continue
        state.setdefault("known", {})[str(tm_id)] = ep["difficulty"]; changed = True
        if ep["difficulty"] == want:
            backup = (tm_id, p)
            break
        backup = backup or (tm_id, p)
    if not backup:
        raise EpisodeError("no pool player passed the checks; add players with pool-add")
    tm_id, p = backup
    ep = prepare(tm_id, dest / f"tm{tm_id}", cfg, tm, difficulty=p.get("difficulty"))   # cached; adds text
    return ep, changed


# ---- commands ------------------------------------------------------------------------------------
def career_slot(cfg, slot):
    return slot is not None and cfg["schedule"].get("games", {}).get(slot.strftime("%H:%M")) == "crests"


def career_pick(cfg, state):
    from .career_slot import pick
    return pick(state)


def cmd_check(args) -> int:
    cfg, state = load_config(), st.load()
    now = recovery.staging_time(cfg, datetime.now(timezone.utc), os.getenv("HAKAM_EXPECTED_SLOT"))
    due = args.force or is_due(state, cfg, now)
    if cfg["schedule"].get("format") == "cafe" and not args.force:
        if due and career_slot(cfg, open_slot(cfg, now)):
            due = bool(career_pick(cfg, state))
        elif due and not recovery.release(cfg, open_slot(cfg, now), state):
            print("::warning::No unused café package for this slot. The legacy queue is inactive.")
            due = False
    gh_output(run=due)
    return 0


def warn_queue_empty(state: dict, now: datetime, reason: str) -> None:
    """One Telegram message per 12 hours, not one per 20-minute run."""
    from . import notify
    last = state.get("warned_empty_at")
    if last and (now - datetime.fromisoformat(last)).total_seconds() < 12 * 3600:
        return
    notify.send_text("⏸️ حكم القهاوي: no reels ready in queue/ and Transfermarkt refuses the cloud.\n"
                     "Turn on the PC once: its scheduled task prepares the next reels.\n" + reason[:200])
    state["warned_empty_at"] = now.isoformat(timespec="seconds")


def cmd_build(args) -> int:
    cfg, state = load_config(), st.load()
    now = recovery.staging_time(cfg, datetime.now(timezone.utc), os.getenv("HAKAM_EXPECTED_SLOT"))
    OUT_DIR.mkdir(exist_ok=True)
    if cfg["schedule"].get("format") != "cafe":
        raise ValueError("Hakam only supports the current café release")
    else:
        from .cafe import stage
        slot = open_slot(cfg, now)
        if os.getenv("CAFE_PREVIEW") == "true":
            slot = now.astimezone(ZoneInfo("Africa/Cairo")).replace(hour=13, minute=0)
        if career_slot(cfg, slot):
            from .career_slot import build
            pick = career_pick(cfg, state) if is_due(state, cfg, now) else None
            if not pick:
                gh_output(skip=True, state_changed=False)
                return 0
            manifest = build(*pick, slot, SITE_DIR)
            (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
            gh_output(skip=False, state_changed=False)
            return 0
        manifest = recovery.release(cfg, slot, state)
        if not manifest or (not is_due(state, cfg, now) and os.getenv("CAFE_PREVIEW") != "true"):
            gh_output(skip=True, state_changed=False)
            return 0
        from .publishing_manager import verify_release
        verify_release(manifest)
        stage(manifest, SITE_DIR)
        (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        gh_output(skip=False, state_changed=False)
        return 0


def cmd_publish(args) -> int:
    from . import notify
    from .publish.instagram import Instagram
    cfg, state = load_config(), st.load()
    m = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    if cfg["schedule"].get("format") != "cafe":
        raise ValueError("Hakam only supports the current café release")
    else:
        from .cafe import publish_full
        now = datetime.now(timezone.utc)
        slot = open_slot(cfg, now)
        if not is_due(state, cfg, now):
            return 0
        if career_slot(cfg, slot):
            from .career_slot import verify
            pick = career_pick(cfg, state)
            if not pick or not verify(m, *pick, slot, Path(args.site)):
                log.warning("Wrong player, changed file or stale career slot")
                return 0
        elif recovery.release(cfg, slot, state) != m:
            log.warning("No matching open café slot. Skipping stale or duplicate upload.")
            return 0
        else:
            from .publishing_manager import verify_release
            verify_release(m)
            if m["part"] == "Full":
                return publish_full(m, Path(args.site), state)
    if st.already_posted(state, m):
        log.warning("%s was already posted; not posting again", m["name_en"])
        return 0
    base = args.base_url.rstrip("/")
    ig = Instagram(os.environ["IG_USER_ID"], os.environ["IG_ACCESS_TOKEN"], os.environ.get("IG_API_VERSION", ""))
    media_id = ig.post_reel(f"{base}/{m['video']}", m["caption"], cover_url=f"{base}/{m['cover']}",
                            share_to_feed=cfg.get("instagram", {}).get("share_to_feed", True))
    link = ig.permalink(media_id)
    state["posts"].append({**st.post_entry(m), "media_id": media_id, "permalink": link,
                           "at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    st.save(state)
    to_library(m)
    video = Path(args.site) / m["video"]
    level = {"easy": "سهل", "medium": "متوسط", "hard": "صعب"}.get(m["difficulty"], "")
    yt_line = youtube_upload(m, video, level, state)
    if m.get("game") == "cafe":
        head = f"✅ {m['name_ar']}"
    elif m.get("game"):
        from .games import GAMES
        head = f"✅ {GAMES[m['game']]['title']} posted: {m['name_ar']}"
    else:
        head = f"✅ Reel posted: {m['name_en']} ({m['name_ar']}) · {level} · {m['clubs']} clubs"
    if not m.get("photo_verified") and not m.get("career_slot"):
        head += "\nℹ️ his photo is older than his current club (he may be in an old shirt)"
    text = f"{head}\n{link}" + (f"\n{yt_line}" if yt_line else "")
    notify.send_video(video, text) if video.exists() else notify.send_text(text)
    return 0


def to_library(m: dict) -> None:
    """Revealed players move from queue/ to library/, where the other games can show them."""
    root = Path(__file__).resolve().parents[2]
    dirs = list(m.get("from_queue") or [])
    if m.get("source", "").startswith("queue/"):
        dirs.append(m["source"])
    for d in dirs:
        src = Path(d) if Path(d).is_absolute() else root / d
        if not src.exists():
            continue
        dest = root / "library" / src.name
        dest.parent.mkdir(exist_ok=True)
        shutil.rmtree(dest, ignore_errors=True)
        shutil.move(str(src), str(dest))


def youtube_upload(m: dict, video: Path, level: str, state: dict, post: dict | None = None) -> str:
    """The same reel as a YouTube Short, once Instagram has it. A YouTube problem never undoes or
    repeats the Instagram post: it is only reported in the Telegram message."""
    if not os.environ.get("YT_REFRESH_TOKEN"):
        return ""
    if not video.exists():
        return "⚠️ YouTube: the video file was missing, not uploaded"
    cfg = load_config()
    yc = cfg.get("youtube") or {}
    from .advance_gate import lookup, receipt, POSTPONED
    # January 2027 has a separate three-Shorts YouTube calendar.
    stamp = m.get("career_slot") or m.get("day") or ""
    if str(stamp).startswith("2027-01-") and (m.get("career_slot") or str(m.get("part", "")).startswith("Short-")):
        from .config import ROOT as project
        import json as _json
        entries = _json.loads((project / "state/advance.json").read_text(encoding="utf8"))
        if m.get("career_slot"):
            when = datetime.fromisoformat(stamp).astimezone(ZoneInfo("Africa/Cairo"))
            if when.hour != 10 and when.date().isoformat() != "2027-01-01":
                return "YouTube reserve for the three-Shorts schedule."
            target = when.isoformat()
        else:
            if m["part"] not in ("Short-1", "Short-3"):
                return "YouTube reserve for the three-Shorts schedule."
            hour = 15 if m["part"] == "Short-1" else 19
            target = f"{stamp}T{hour}:00:00+02:00"
        for item in entries.values():
            if item.get("batch") == "jan-2027" and item.get("at") == target:
                if item.get("verified") and item.get("video") and not item.get("paused"):
                    (post or state["posts"][-1]).update(receipt(item))
                    st.save(state)
                    return "YouTube booking: https://youtu.be/" + item["video"]
                return "YouTube reservation is being checked."
        if target.startswith("2027-01-01"):
            return "YouTube Shorts already released today."
    scheduled = lookup(m)
    if scheduled:
        (post or state["posts"][-1]).update(receipt(scheduled))
        st.save(state)
        return "▶️ YouTube booking: https://youtu.be/" + scheduled["video"]
    if m.get('id') in POSTPONED:
        return "YouTube deferred to 20 December at %02d:00 Cairo." % POSTPONED[m['id']][1]
    if m.get("recovery_at") and m.get("id"):
        # These releases use separate, advance YouTube bookings. Never upload twice,
        # including when the booking exists on YouTube but its receipt was lost.
        book = ROOT / "state" / "advance.json"
        entry = json.loads(book.read_bytes()).get(m["id"], {}) if book.exists() else {}
        if (entry.get("sha256") != m["video_hash"] or entry.get("at") != m["recovery_at"]
                or not entry.get("video")):
            return "⚠️ Check the advance YouTube booking. No second upload attempted."
        (post or state["posts"][-1]).update(youtube=entry["video"], youtube_uploaded=entry["uploaded"])
        st.save(state)
        return "▶️ YouTube booking: https://youtu.be/" + entry["video"]
    tz = ZoneInfo(cfg["schedule"]["timezone"])
    today = datetime.now(tz).date()
    from .publish.priority import weekly_pending
    cafe = m.get("game") == "cafe"
    if not cafe and not m.get("career_slot") and weekly_pending():
        return "YouTube reserved for both weekly videos. This reel is on Instagram only."
    cap = int(yc.get("max_per_day", 4))
    if cafe or m.get("career_slot"):
        cap += int(yc.get("career_extra_shorts", 0))
    if cafe and today.isoformat() == yc.get("extra_short_date"):
        cap += 1
    if not cafe and not m.get("career_slot") and today.weekday() == 4:
        cap = int(yc.get("max_per_day_friday", cap))
    on_yt = sum(1 for p in state.get("posts", []) if p.get("youtube") and p.get("at") and p.get("part") != "Full"
                and datetime.fromisoformat(p.get("youtube_uploaded") or p["at"]).astimezone(tz).date() == today)
    if on_yt >= cap:                                 # the channel's daily upload limit (see config.yaml)
        return f"ℹ️ YouTube: today's {cap} Shorts are up; this one is on Instagram only"
    if not m.get("id"):
        return "⚠️ Missing release ID. Skipped YouTube to prevent duplicate uploads."
    from .publish.youtube import YouTube
    from .games import GAMES
    g = GAMES.get(m.get("game") or "who", GAMES["who"])
    title = g["yt"] + (f" | المستوى: {level}" if level and not m.get("game") else "") + " #shorts"
    desc = f"{m['caption']}\n\n#shorts #كورة #حكم_القهاوي"
    tags = ["كورة", "كرة القدم", "football quiz", "shorts", *g["tags"]]
    if m.get("career_slot"):
        title = m["assets"]["title"] + " #shorts"
    if cafe:
        title = m["name_ar"] + " #shorts"
        tags = tags[:4]
    yt = YouTube(os.environ["YT_CLIENT_ID"], os.environ["YT_CLIENT_SECRET"], os.environ["YT_REFRESH_TOKEN"])
    for attempt in ((1,) if cafe or m.get("career_slot") else (1, 2)):
        try:
            vid = yt.upload_short(video, title, desc, tags)
            (post or state["posts"][-1])["youtube"] = vid
            st.save(state)
            cover = video.parent / Path(m.get("cover") or "").name
            if m.get("cover") and cover.exists():          # the reel's own cover as the thumbnail; never fails the post
                try:
                    yt.set_thumbnail(vid, cover.read_bytes())
                    (post or state["posts"][-1])["yt_cover"] = True
                    st.save(state)
                except Exception as exc:               # noqa: BLE001
                    log.warning("YouTube cover: %s", exc)
            return f"▶️ YouTube: {YouTube.link(vid)}"
        except Exception as exc:                     # noqa: BLE001 - reported, never fatal
            log.warning("YouTube upload attempt %d failed: %s", attempt, exc)
            err = str(exc)
            if "login failed" in err:
                break
    return f"⚠️ YouTube upload failed: {err[:250]}"


def cmd_youtube_latest(args) -> int:
    """Put the most recent Instagram reel on YouTube if it is not there yet (e.g. it went out before
    YouTube was connected). Video from GitHub Pages, caption from Instagram. Only the latest post."""
    import httpx
    from .publish.instagram import Instagram
    state = st.load()
    post = state["posts"][-1] if state["posts"] else None
    if post and post.get("unconfirmed"):
        raise RuntimeError("Verify the unconfirmed upload on the channel before retrying.")
    if not post or post.get("youtube"):
        print("nothing to do: the latest post is already on YouTube" if post else "no posts yet")
        return 0
    if post.get("game") != "cafe" or not post.get("part", "").startswith("Short-"):
        raise ValueError("Cannot retry a retired Hakam format")
    from .publishing_manager import verify_release
    matches = []
    for path in (ROOT / "cafe").glob("*/release.json"):
        release = json.loads(path.read_text(encoding="utf8"))
        if post["id"] == "cafe-" + release["episode"] + "-" + post["part"]:
            matches.append(release["items"][post["part"]])
    if len(matches) != 1 or matches[0]["mp4"] != post.get("video_hash"):
        raise ValueError("Retry requires the exact posted cut")
    verify_release({"part": post["part"], "assets": matches[0]})
    OUT_DIR.mkdir(exist_ok=True)
    video = OUT_DIR / f"{post['id']}.mp4"
    r = httpx.get(f"{args.base_url.rstrip('/')}/reels/{post['id']}.mp4", timeout=120, follow_redirects=True)
    r.raise_for_status()
    from hashlib import sha256
    if sha256(r.content).hexdigest() != post["video_hash"]:
        raise ValueError("Downloaded video differs from posted cut")
    video.write_bytes(r.content)
    ig = Instagram(os.environ["IG_USER_ID"], os.environ["IG_ACCESS_TOKEN"], os.environ.get("IG_API_VERSION", ""))
    caption = ig._call("GET", post["media_id"], fields="caption").get("caption", "")
    level = {"easy": "سهل", "medium": "متوسط", "hard": "صعب"}.get(post.get("difficulty"), "")
    line = youtube_upload({"caption": caption, "game": post.get("game"), "name_ar": post.get("name", "")},
                          video, level, state, post)
    print(line)
    return 0 if post.get("youtube") else 1


def cmd_prepare(args) -> int:
    cfg, state = load_config(), st.load()
    now = datetime.now(timezone.utc)
    tm = Transfermarkt()
    QUEUE_DIR.mkdir(exist_ok=True)
    added = refill(state, cfg, now, tm)
    if added:
        print(f"pool: added {added} players")
    have = len(queued(state))
    made = 0
    while have + made < args.count:
        sim = {**state, "posts": state["posts"] + [{"tm_id": 0, "at": now.isoformat()}] * (have + made)}
        sim["done_before"] = list(state.get("done_before", [])) + [
            int(json.loads((d / "episode.json").read_text(encoding="utf-8"))["tm_id"]) for d in queued(state)]
        try:
            ep, _ = make_episode(sim, cfg, now, tm, None, QUEUE_DIR)
        except (EpisodeError, TransfermarktError) as exc:
            print(f"stopped: {exc}")
            break
        state["failed"], state["known"] = sim["failed"], sim["known"]
        made += 1
        print(f"queued {ep['name_en']} ({ep['difficulty']})")
    st.save(state)
    print(f"queue now has {len(queued(state))} episodes")
    return 0


def cmd_pool_add(args) -> int:
    tm = Transfermarkt()
    data = yaml.safe_load(POOL_PATH.read_text(encoding="utf-8")) if POOL_PATH.exists() else {}
    players = data.get("players") or []
    have = {int(p["tm"]) for p in players}
    for q in args.names:
        hits = tm.search_players(q)
        if not hits:
            print(f"✗ {q}: not found"); continue
        tm_id, name, club = hits[0]
        if tm_id in have:
            print(f"= {q}: already in pool ({name})"); continue
        players.append({"tm": tm_id, "name": name, "club": club})
        have.add(tm_id)
        print(f"+ {q} -> {name} ({club}) tm={tm_id}")
    data["players"] = players
    header = "# Players the bot picks from. tm = Transfermarkt id. Optional: difficulty: easy|medium|hard\n"
    POOL_PATH.write_text(header + yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return 0


def cmd_pool_refill(args) -> int:
    cfg, state = load_config(), st.load()
    n = refill(state, cfg, datetime.now(timezone.utc), Transfermarkt(), force=True)
    print(f"added {n} players")
    return 0


def cmd_stats(args) -> int:
    """Followers and reel numbers -> state/stats.json and state/growth.json (read by the dashboard). See igstats.py."""
    from . import igstats
    from .config import STATE_PATH
    from .publish.instagram import Instagram

    if not (os.environ.get("IG_USER_ID") and os.environ.get("IG_ACCESS_TOKEN")):
        print("::notice::Instagram secrets are not set yet.")
        return 0
    ig = Instagram(os.environ["IG_USER_ID"], os.environ["IG_ACCESS_TOKEN"], os.environ.get("IG_API_VERSION", ""))
    # the kind of reel is its game ("who" = guess the player from his clubs); the summary is the player or the game title
    posts = [{**p, "kind": p.get("game") or "who", "summary": p.get("name", "")} for p in st.load().get("posts") or []]
    print(igstats.collect(ig, posts, STATE_PATH.parent))
    return 0


def cmd_check_token(args) -> int:
    from .publish.instagram import Instagram
    ig = Instagram(os.environ["IG_USER_ID"], os.environ["IG_ACCESS_TOKEN"], os.environ.get("IG_API_VERSION", ""))
    print("token ok for", ig.check().get("username"))
    if os.environ.get("YT_REFRESH_TOKEN"):
        from .publish.youtube import YouTube
        full = os.environ.get("YT_FULL_CHECK") == "1"
        YouTube(os.environ["YT_CLIENT_ID"], os.environ["YT_CLIENT_SECRET"], os.environ["YT_REFRESH_TOKEN"]).check(full)
        print("youtube ok: login works" + (" and uploads are allowed" if full else ""))
    return 0


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    ap = argparse.ArgumentParser(prog="hakam")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check"); c.add_argument("--force", action="store_true"); c.set_defaults(f=cmd_check)
    b = sub.add_parser("build"); b.add_argument("--player", type=int)
    b.add_argument("--game", choices=["who", "duel", "odd", "club", "tf"]); b.set_defaults(f=cmd_build)
    p = sub.add_parser("publish"); p.add_argument("--manifest", required=True); p.add_argument("--base-url", required=True)
    p.add_argument("--site", default=str(SITE_DIR)); p.set_defaults(f=cmd_publish)
    q = sub.add_parser("prepare"); q.add_argument("--count", type=int, default=7); q.set_defaults(f=cmd_prepare)
    a = sub.add_parser("pool-add"); a.add_argument("names", nargs="+"); a.set_defaults(f=cmd_pool_add)
    r = sub.add_parser("pool-refill"); r.set_defaults(f=cmd_pool_refill)
    t = sub.add_parser("check-token"); t.set_defaults(f=cmd_check_token)
    s = sub.add_parser("stats"); s.set_defaults(f=cmd_stats)
    y = sub.add_parser("youtube-latest"); y.add_argument("--base-url", required=True); y.set_defaults(f=cmd_youtube_latest)
    args = ap.parse_args(argv)
    return args.f(args)


if __name__ == "__main__":
    raise SystemExit(main())
