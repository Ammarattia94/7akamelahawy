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
from .config import OUT_DIR, POOL_PATH, QUEUE_DIR, SITE_DIR, load_config, load_pool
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
    return best


def is_due(state: dict, cfg: dict, now: datetime) -> bool:
    """With schedule.slots: due once a slot opens, until a reel goes out for it. Otherwise: inside
    the active hours once `interval_hours` have passed since the last reel."""
    last = max((datetime.fromisoformat(p["at"]) for p in state["posts"]), default=None)
    if cfg["schedule"].get("slots"):
        slot = open_slot(cfg, now)
        if slot is None:
            return False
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
def cmd_check(args) -> int:
    cfg, state = load_config(), st.load()
    now = datetime.now(timezone.utc)
    due = args.force or is_due(state, cfg, now)
    if cfg["schedule"].get("format") == "cafe" and not args.force:
        from .cafe import select
        if due and not select(open_slot(cfg, now), state):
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


def render_to_site(ep: dict, cfg: dict, reel=None, cover_img=None) -> dict:
    """Video + cover into site/ (GitHub Pages). «من اللاعب؟» by default; another game passes its reel."""
    from .render.video import Reel
    reels = SITE_DIR / "reels"
    if SITE_DIR.exists():
        shutil.rmtree(SITE_DIR)
    reels.mkdir(parents=True)
    if reel is None:
        reel = Reel(ep)
        cover_img = reel.card.cover()
    video = reel.render(reels / f"{ep['id']}.mp4", progress=lambda i, n: log.info("frame %d/%d", i, n))
    cover = reels / f"{ep['id']}.jpg"
    (cover_img if cover_img is not None else reel.cover()).save(cover, quality=92)
    (SITE_DIR / "index.html").write_text("<!doctype html><title>hakam</title>", encoding="utf-8")
    return {"video": video.relative_to(SITE_DIR).as_posix(), "cover": cover.relative_to(SITE_DIR).as_posix(),
            "duration": round(reel.tl.dur, 1)}


def game_material(state: dict, cfg: dict) -> tuple[list[dict], list[dict]]:
    """(library, spare queue) episodes. The spare queue skips the next RESERVE «من اللاعب؟» players."""
    def read(dirs):
        out = []
        for d in dirs:
            try:
                out.append({**load_episode(d), "_dir": d.as_posix()})
            except (OSError, ValueError, KeyError):
                continue
        return out
    lib = read(sorted(LIBRARY_DIR.glob("tm*"))) if LIBRARY_DIR.exists() else []
    have = {int(e["tm_id"]) for e in lib}
    spare = [e for e in read(queued(state, cfg)[RESERVE:]) if int(e["tm_id"]) not in have]
    return lib, spare


def build_game(game: str, state: dict, cfg: dict, now: datetime) -> dict | None:
    """Material, reel, cover and caption for one of the other games; None if there isn't enough."""
    from . import games
    lib, spare = game_material(state, cfg)
    used = games.used_keys(state)
    rng = random.Random(now.strftime("%Y%m%d%H") + game)
    g = games.pick(game, lib, rng, used) or games.pick(game, lib + spare, rng, used)
    if g is None:
        return None
    players = games.players_of(game, g)
    local = now.astimezone(ZoneInfo(cfg["schedule"]["timezone"]))
    gid = f"{game}-{local:%Y%m%d-%H%M}"
    reel = games.reel_for(game, g)
    built = render_to_site({"id": gid}, cfg, reel, reel.cover())
    title = games.GAMES[game]["title"]
    return {
        "id": gid, "tm_id": None, "game": game, "keys": games.keys_of(game, g),
        "players": [int(p["tm_id"]) for p in players],
        "name_en": f"{title} " + " / ".join(dict.fromkeys(p["name_en"] for p in players)),
        "name_ar": " / ".join(dict.fromkeys(p["name_ar"] for p in players)),
        "club_en": "", "difficulty": "", "photo_verified": True, "clubs": 0, "used_ai": False,
        "source": f"game:{game}",
        "from_queue": sorted({f"queue/{Path(p['_dir']).name}" for p in players if "/queue/" in p["_dir"]}),
        "caption": finish_caption(games.caption(game, g, rng), games.hashtags(game, cfg.get("hashtags", []))), **built,
    }


def cmd_build(args) -> int:
    cfg, state = load_config(), st.load()
    now = datetime.now(timezone.utc)
    OUT_DIR.mkdir(exist_ok=True)
    if cfg["schedule"].get("format") == "cafe":
        from .cafe import select, stage
        slot = open_slot(cfg, now)
        if os.getenv("CAFE_PREVIEW") == "true":
            slot = now.astimezone(ZoneInfo("Africa/Cairo")).replace(hour=13, minute=0)
        manifest = select(slot, state)
        if not manifest or (not is_due(state, cfg, now) and os.getenv("CAFE_PREVIEW") != "true"):
            gh_output(skip=True, state_changed=False)
            return 0
        from .publishing_manager import verify_release
        verify_release(manifest)
        stage(manifest, SITE_DIR)
        (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        gh_output(skip=False, state_changed=False)
        return 0
    from .games import game_for
    from agency_strategy import rotate
    slot = open_slot(cfg,now) if not args.player and not args.game else None
    if slot:
        cfg["schedule"]["games"] = rotate(cfg["schedule"].get("games",{}),slot,slot.date())
    game = "who" if args.player else (args.game or game_for(cfg, slot))
    if game != "who":
        manifest = build_game(game, state, cfg, now)
        if manifest:
            (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
            log.info("built %s (%ss)", manifest["name_en"], manifest["duration"])
            gh_output(skip=False, state_changed=False)
            return 0
        log.warning("not enough players for %s yet; posting «من اللاعب؟» instead", game)
    changed, source = False, "live"
    queue = [] if args.player else queued(state)
    if queue:
        ep, source = load_episode(queue[0]), f"queue/{queue[0].name}"
    else:
        try:
            tm = Transfermarkt()
            added = 0 if args.player else refill(state, cfg, now, tm)
            if added:
                log.info("added %d players to the pool", added)
            ep, changed = make_episode(state, cfg, now, tm, args.player, OUT_DIR / "episodes")
        except (EpisodeError, TransfermarktError) as exc:
            log.warning("no episode: %s", exc)
            if isinstance(exc, TransfermarktError):
                warn_queue_empty(state, now, str(exc))
                changed = True
            if changed:
                st.save(state)
            gh_output(skip=True, state_changed=changed)
            return 0 if isinstance(exc, TransfermarktError) else 1
    # Repair a leaked answer before rendering and before any publishing attempt.
    if any(ep.get(k) and ep[k].casefold() in ep.get("caption","").casefold()
           for k in ("name_ar","name_en","club_ar","club_en")):
        ep["caption"]="مين اللاعب؟ اكتب إجابتك قبل الكشف ⚽"
        log.info("Replaced a spoiler with a neutral quiz prompt")
    built = render_to_site(ep, cfg)
    manifest = {
        "id": ep["id"], "tm_id": ep["tm_id"], "name_en": ep["name_en"], "name_ar": ep["name_ar"],
        "club_en": ep["club_en"], "difficulty": ep["difficulty"], "photo_verified": ep["photo_verified"],
        "clubs": len(ep["career"]), "source": source, "used_ai": ep.get("used_ai", False),
        "caption": finish_caption(ep["caption"], cfg.get("hashtags", [])), **built,
    }
    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    if changed:
        st.save(state)
    log.info("built %s (%s, %d clubs, %ss) from %s", ep["name_en"], ep["difficulty"], len(ep["career"]),
             built["duration"], source)
    gh_output(skip=False, state_changed=changed)
    return 0


def cmd_publish(args) -> int:
    from . import notify
    from .publish.instagram import Instagram
    cfg, state = load_config(), st.load()
    m = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    if cfg["schedule"].get("format") == "cafe":
        from .cafe import select, publish_full
        now = datetime.now(timezone.utc)
        if not is_due(state, cfg, now) or select(open_slot(cfg, now), state) != m:
            log.warning("No matching open café slot. Skipping stale or duplicate upload.")
            return 0
        from .publishing_manager import verify_release
        verify_release(m)
        if m["part"] == "Full":
            return publish_full(m, Path(args.site), state, PLAYLIST)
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
    if not m.get("photo_verified"):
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
    tz = ZoneInfo(cfg["schedule"]["timezone"])
    today = datetime.now(tz).date()
    from .publish.priority import weekly_pending
    cafe = m.get("game") == "cafe"
    if not cafe and weekly_pending():
        return "YouTube reserved for both weekly videos. This reel is on Instagram only."
    cap = int(yc.get("max_per_day", 4))
    if cafe and today.isoformat() == yc.get("extra_short_date"):
        cap += 1
    if not cafe and today.weekday() == 4:
        cap = int(yc.get("max_per_day_friday", cap))
    on_yt = sum(1 for p in state.get("posts", []) if p.get("youtube") and p.get("at") and p.get("part") != "Full"
                and datetime.fromisoformat(p["at"]).astimezone(tz).date() == today)
    if on_yt >= cap:                                 # the channel's daily upload limit (see config.yaml)
        return f"ℹ️ YouTube: today's {cap} Shorts are up; this one is on Instagram only"
    from .publish.youtube import YouTube
    from .games import GAMES
    g = GAMES.get(m.get("game") or "who", GAMES["who"])
    title = g["yt"] + (f" | المستوى: {level}" if level and not m.get("game") else "") + " #shorts"
    desc = f"{m['caption']}\n\n#shorts #كورة #حكم_القهاوي"
    tags = ["كورة", "كرة القدم", "football quiz", "shorts", *g["tags"]]
    if cafe:
        title = m["name_ar"] + " #shorts"
        tags = tags[:4]
    yt = YouTube(os.environ["YT_CLIENT_ID"], os.environ["YT_CLIENT_SECRET"], os.environ["YT_REFRESH_TOKEN"])
    for attempt in ((1,) if cafe else (1, 2)):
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
            try:                                     # file it in the page's playlist; never fails the post
                yt.add_to_playlist(vid, yt.playlist(PLAYLIST, PLAYLIST_ABOUT))
            except Exception as exc:                 # noqa: BLE001 - e.g. the old upload-only login
                log.warning("YouTube playlist: %s", exc)
            return f"▶️ YouTube: {YouTube.link(vid)}"
        except Exception as exc:                     # noqa: BLE001 - reported, never fatal
            log.warning("YouTube upload attempt %d failed: %s", attempt, exc)
            err = str(exc)
            if "login failed" in err:
                break
    return f"⚠️ YouTube upload failed: {err[:250]}"


PLAYLIST = "حكم القهاوي"
PLAYLIST_ABOUT = ("تحديات كورة يومية من القهوة ☕⚽ من اللاعب؟ أغلى ولا أرخص؟ مين الغريب؟ خمّن النادي؟ صح ولا غلط؟ "
                  "جاوب في الكومنتس 👇")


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
    OUT_DIR.mkdir(exist_ok=True)
    video = OUT_DIR / f"{post['id']}.mp4"
    r = httpx.get(f"{args.base_url.rstrip('/')}/reels/{post['id']}.mp4", timeout=120, follow_redirects=True)
    r.raise_for_status(); video.write_bytes(r.content)
    ig = Instagram(os.environ["IG_USER_ID"], os.environ["IG_ACCESS_TOKEN"], os.environ.get("IG_API_VERSION", ""))
    caption = ig._call("GET", post["media_id"], fields="caption").get("caption", "")
    level = {"easy": "سهل", "medium": "متوسط", "hard": "صعب"}.get(post.get("difficulty"), "")
    line = youtube_upload({"caption": caption, "game": post.get("game"), "name_ar": post.get("name", "")},
                          video, level, state, post)
    print(line)
    return 0 if post.get("youtube") else 1


def cmd_preview(args) -> int:
    from .render.video import Reel
    cfg = load_config()
    tm = Transfermarkt()
    out = OUT_DIR / "preview"
    for pid in args.players:
        try:
            ep = prepare(int(pid), out / f"tm{pid}", cfg, tm, write_text=not args.no_text)
        except (EpisodeError, TransfermarktError) as exc:
            print(f"✗ {pid}: {exc}")
            continue
        ep.setdefault("name_ar", ep["name_en"]); ep.setdefault("club_ar", ep["club_en"])
        reel = Reel(ep)
        reel.card.cover().save(out / f"tm{pid}" / "cover.jpg", quality=92)
        if not args.cover_only:
            reel.render(out / f"tm{pid}" / "reel.mp4")
        print(f"✓ {ep['name_en']} · {ep['difficulty']} · {len(ep['career'])} clubs · photo verified={ep['photo_verified']}"
              f" -> {out / f'tm{pid}'}")
        if ep.get("caption"):
            print("   " + ep["caption"].replace("\n", "\n   "))
    return 0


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
    v = sub.add_parser("preview"); v.add_argument("players", nargs="+")
    v.add_argument("--cover-only", action="store_true"); v.add_argument("--no-text", action="store_true")
    v.set_defaults(f=cmd_preview)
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
