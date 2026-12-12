"""The daily line-up of games and how each one picks its players from prepared episodes.

Every game reads the same episode folders (queue/ and the library of posted ones): no extra
Transfermarkt calls. A pick function returns None when the material is not there; the caller then
falls back to «من اللاعب؟», which only needs one player.
"""
from __future__ import annotations

import json
import random

from .config import ROOT
from .episode import euros

# Transfermarkt club id -> the short Arabic name fans use. Clubs not listed here (and not in the
# names cache) are never the answer of a club game: a wrong spelling is worse than no game.
CLUB_AR = {
    5: "ميلان", 11: "أرسنال", 12: "روما", 13: "أتلتيكو مدريد", 15: "باير ليفركوزن", 16: "دورتموند",
    27: "بايرن ميونخ", 31: "ليفربول", 46: "إنتر", 79: "شتوتغارت", 114: "بشكتاش", 131: "برشلونة",
    148: "توتنهام", 244: "مارسيليا", 281: "مانشستر سيتي", 294: "بنفيكا", 336: "سبورتنج لشبونة",
    379: "وست هام", 399: "ليدز", 405: "أستون فيلا", 409: "سالزبورج", 417: "نيس", 418: "ريال مدريد",
    430: "فيورنتينا", 506: "يوفنتوس", 583: "باريس سان جيرمان", 610: "أياكس", 631: "تشيلسي",
    720: "بورتو", 762: "نيوكاسل", 985: "مانشستر يونايتد", 989: "بورنموث", 1003: "ليستر سيتي",
    1041: "ليون", 1082: "ليل", 1148: "برينتفورد", 1237: "برايتون", 2288: "سوانزي", 6195: "نابولي",
    18544: "النصر",
}


def club_ar(club_id) -> str:
    if club_id is None:
        return ""
    name = CLUB_AR.get(int(club_id))
    if name:
        return name
    try:
        names = json.loads((ROOT / "state" / "names_ar.json").read_text(encoding="utf-8"))
        return names.get("clubs", {}).get(str(club_id), "")
    except (OSError, ValueError):
        return ""


def crest_path(club_id) -> str | None:
    p = ROOT / "assets" / "crests" / f"{club_id}.png"
    return str(p) if club_id is not None and p.exists() else None


def _played_for(ep: dict) -> set[int]:
    return {int(c["club_id"]) for c in ep.get("career", []) if c.get("club_id") is not None}


def _has_photo(ep: dict) -> bool:
    from pathlib import Path
    return bool(ep.get("photo")) and Path(ep["photo"]).exists()


# ---- أغلى ولا أرخص؟ -------------------------------------------------------------------------
def pick_pair(eps: list[dict], rng: random.Random | None = None) -> tuple[dict, dict] | None:
    """Two players whose values differ by 1.25x-6x (not a coin toss, not obvious), preferring a
    surprise: the cheaper one used to be worth more (a famous name, now cheap)."""
    eps = [e for e in eps if _has_photo(e) and euros(e.get("market_value", "")) > 0]
    best, score = None, -1.0
    for i, a in enumerate(eps):
        for b in eps[i + 1:]:
            va, vb = euros(a["market_value"]), euros(b["market_value"])
            hi, lo = (a, b) if va > vb else (b, a)
            ratio = max(va, vb) / min(va, vb)
            if not 1.25 <= ratio <= 6:
                continue
            s = 1.0 / ratio                                      # closer = harder
            if (lo.get("peak_value_eur") or 0) > (hi.get("peak_value_eur") or 0):
                s += 1.0                                         # the famous one is the cheap one
            if a.get("club_id") == b.get("club_id"):
                s -= 0.5
            if s > score:
                best, score = (a, b), s
    if best and rng is not None and rng.random() < 0.5:
        best = (best[1], best[0])
    return best


# ---- shared-club games ----------------------------------------------------------------------
def _clubs(eps: list[dict], need: int) -> list[tuple[int, list[dict]]]:
    """Clubs with an Arabic name, a crest and at least `need` players with photos who played
    there. Former clubs first: a shared current club is too easy."""
    by: dict[int, list[dict]] = {}
    for e in eps:
        if not _has_photo(e):
            continue
        for cid in _played_for(e):
            by.setdefault(cid, []).append(e)
    out = []
    for cid, players in by.items():
        if len(players) >= need and club_ar(cid) and crest_path(cid):
            current = sum(1 for p in players if p.get("club_id") == cid)
            out.append((current, -len(players), cid, players))
    out.sort(key=lambda x: (x[0], x[1], x[2]))
    return [(cid, players) for _, _, cid, players in out]


def pick_odd(eps: list[dict], rng: random.Random | None = None, avoid_clubs: set | None = None) -> dict | None:
    """«مين الغريب؟»: three players who all played for one club + one who never did."""
    rng = rng or random.Random(0)
    avoid = {int(c) for c in (avoid_clubs or set())}
    clubs = _clubs(eps, 3)
    for cid, players in clubs:                       # never fall back to a club already used
        if cid in avoid:
            continue
        odd = [e for e in eps if _has_photo(e) and cid not in _played_for(e)]
        if not odd:
            continue
        three = rng.sample(players, 3)
        stranger = rng.choice(odd)
        four = three + [stranger]
        rng.shuffle(four)
        return {"club_id": cid, "club_ar": club_ar(cid), "players": four, "odd": four.index(stranger)}
    return None


def pick_club(eps: list[dict], rng: random.Random | None = None, avoid: int | None = None,
              avoid_ids: set | None = None) -> dict | None:
    """«خمّن النادي»: a hidden crest and up to three players who played there, as clues."""
    rng = rng or random.Random(0)
    skip = set(avoid_ids or ()) | ({avoid} if avoid is not None else set())
    clubs = _clubs(eps, 2)
    rng.shuffle(clubs)
    clubs.sort(key=lambda c: -min(3, len(c[1])))                  # three clues beat two
    for cid, players in clubs:
        if cid in skip:
            continue
        clues = rng.sample(players, min(3, len(players)))
        return {"club_id": cid, "club_ar": club_ar(cid), "players": clues}
    return None


# ---- صح ولا غلط؟ ----------------------------------------------------------------------------
def pick_truefalse(eps: list[dict], rng: random.Random | None = None, rounds: int = 3) -> list[dict] | None:
    """Rounds of «X played for Y?»: true from the player's own career (a former club), false from
    a well-known club he never played for. At least one of each."""
    rng = rng or random.Random(0)
    known = [cid for cid in CLUB_AR if crest_path(cid)]
    pool = [e for e in eps if _has_photo(e)]
    rng.shuffle(pool)
    truths = [True, False] + [rng.random() < 0.5 for _ in range(rounds - 2)]
    rng.shuffle(truths)
    out = []
    for e in pool:
        if len(out) == rounds:
            break
        want = truths[len(out)]
        mine = _played_for(e)
        if want:
            opts = [c for c in mine if c != e.get("club_id") and club_ar(c) and crest_path(c)]
        else:
            opts = [c for c in known if c not in mine]
        if not opts:
            continue
        cid = rng.choice(sorted(opts))
        out.append({"player": e, "club_id": cid, "club_ar": club_ar(cid), "truth": want})
    return out if len(out) == rounds else None


# ---- the daily line-up ----------------------------------------------------------------------
GAMES = {
    "who":   {"title": "من اللاعب؟", "yt": "من اللاعب؟ ⚽ خمّن اللاعب من مسيرته",
              "tags": ["من اللاعب", "خمن اللاعب", "guess the player"]},
    "duel":  {"title": "أغلى ولا أرخص؟", "yt": "أغلى ولا أرخص؟ 💰 مين قيمته السوقية أعلى",
              "hashtag": "#أغلى_ولا_أرخص",
              "tags": ["أغلى ولا أرخص", "القيمة السوقية", "higher or lower football"]},
    "odd":   {"title": "مين الغريب؟", "yt": "مين الغريب؟ 🕵️ ٣ لعبوا في نفس النادي.. مين لأ",
              "hashtag": "#مين_الغريب",
              "tags": ["مين الغريب", "odd one out football"]},
    "club":  {"title": "خمّن النادي", "yt": "خمّن النادي 🛡️ اللاعيبة دول لعبوا فيه.. إيه هو",
              "hashtag": "#خمن_النادي",
              "tags": ["خمن النادي", "guess the club"]},
    "tf":    {"title": "صح ولا غلط؟", "yt": "صح ولا غلط؟ ✅❌ ٣ أسئلة كورة في ٥ ثواني",
              "hashtag": "#صح_ولا_غلط",
              "tags": ["صح ولا غلط", "true or false football"]},
}

CAPTIONS = {
    "duel": ["مين أغلى في السوق: {a} ولا {b}؟ 🤔\nاكتب ١ أو ٢ في الكومنتس قبل الكشف 👇",
             "{a} ضد {b}.. مين قيمته السوقية أعلى؟ 💰\nجاوب في الكومنتس: ١ ولا ٢؟"],
    "odd":  ["٣ منهم لعبوا في نفس النادي.. وواحد بس غريب 🕵️\nمين الغريب؟ اكتب رقمه في الكومنتس 👇",
             "واحد من الأربعة دول مالوش علاقة بالباقيين 👀\nمين الغريب؟ رقم كام؟"],
    "club": ["اللاعيبة دول لعبوا كلهم في نادي واحد 🛡️\nإيه هو؟ اكتب اسمه في الكومنتس 👇",
             "٣ لاعيبة.. نادي واحد جمعهم 🤔\nعرفته؟ الإجابة عندكم في الكومنتس 👇"],
    "tf":   ["٣ أسئلة صح ولا غلط في ٥ ثواني بس ⏱️\nجبت كام من ٣؟ قولنا في الكومنتس 👇",
             "صح ولا غلط؟ ركّز عشان الوقت قليل 😅\nاكتب نتيجتك في الكومنتس!"],
}


def game_for(cfg: dict, slot) -> str:
    """config.yaml -> schedule.games maps each slot ("13:00") to a game; «من اللاعب؟» otherwise."""
    games = (cfg.get("schedule") or {}).get("games") or {}
    if slot is None:
        return "who"
    g = games.get(slot.strftime("%H:%M"), "who")
    return g if g in GAMES else "who"


PLAYER_REST_DAYS = 7   # a player shown in any post sits out the other games this long


def used_keys(state: dict, days: int = 45, now=None) -> set[str]:
    """What the games already showed recently, so nothing repeats or gives another game away:
    - the games' own keys (a pair, a club with its players, a statement), for `days`;
    - "clubseen:<id>": a club that was the answer of «مين الغريب؟» or «خمّن النادي», for `days`
      (the 12 Dec bug: Roma with the same three players in both games, three hours apart);
    - "player:<id>": everyone shown in any post, «من اللاعب؟» included, for PLAYER_REST_DAYS."""
    from datetime import datetime, timedelta, timezone
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)
    rest = now - timedelta(days=PLAYER_REST_DAYS)
    out: set[str] = set()
    for p in state.get("posts", []):
        at = datetime.fromisoformat(p["at"])
        if p.get("keys") and at > cutoff:
            out.update(p["keys"])
            for k in p["keys"]:
                kind, _, rest_k = k.partition(":")
                if kind in ("odd", "club"):
                    out.add("clubseen:" + rest_k.split(":")[0])
        if at > rest:
            for pid in (p.get("players") or []) + ([p["tm_id"]] if p.get("tm_id") else []):
                out.add(f"player:{int(pid)}")
    return out


def _club_ids(used: set[str]) -> set[int]:
    """Clubs already used as an answer, by «مين الغريب؟» or «خمّن النادي» alike."""
    return {int(k.split(":")[1]) for k in used if k.split(":")[0] in ("clubseen", "club", "odd")}


def rested_players(state: dict, now=None) -> set[int]:
    """Players shown in any post in the last PLAYER_REST_DAYS days: no post may show them again yet,
    so two posts in a row never share a player."""
    return _rested(used_keys(state, now=now))


def _rested(used: set[str]) -> set[int]:
    return {int(k.split(":")[1]) for k in used if k.startswith("player:")}


def keys_of(game: str, g) -> list[str]:
    if game == "duel":
        return ["duel:" + "-".join(sorted(str(e["tm_id"]) for e in g))]
    if game == "odd":
        return [f"odd:{g['club_id']}:" + "-".join(sorted(str(e["tm_id"]) for e in g["players"]))]
    if game == "club":
        return [f"club:{g['club_id']}"]
    if game == "tf":
        return [f"tf:{r['player']['tm_id']}:{r['club_id']}" for r in g]
    return []


def pick(game: str, eps: list[dict], rng: random.Random, used: set[str]):
    """The game's material from eps, avoiding anything in `used`; None if there isn't any."""
    rested = _rested(used)
    eps = [e for e in eps if int(e["tm_id"]) not in rested]
    for attempt in range(12):
        r = random.Random(rng.random())
        if game == "duel":
            pool = list(eps)
            g = None
            cands = []                                           # pairs not shown before
            for i, a in enumerate(pool):
                for b in pool[i + 1:]:
                    pr = pick_pair([a, b])
                    if pr and keys_of("duel", pr)[0] not in used:
                        cands.append(pr)
            if cands:
                sc = lambda p: (1.0 if (min(p, key=lambda e: euros(e["market_value"])).get("peak_value_eur") or 0) >
                                (max(p, key=lambda e: euros(e["market_value"])).get("peak_value_eur") or 0) else 0) + r.random()
                g = max(cands, key=sc)
                if r.random() < 0.5:
                    g = (g[1], g[0])
            return g
        if game == "odd":
            g = pick_odd(eps, r, avoid_clubs=_club_ids(used))
        elif game == "club":
            g = pick_club(eps, r, avoid_ids=_club_ids(used))
        elif game == "tf":
            g = pick_truefalse(eps, r)
        else:
            return None
        if g is None:
            return None
        if not set(keys_of(game, g)) & used:
            return g
    return None


def hashtags(game: str, tags: list[str]) -> list[str]:
    """The page's hashtags with «من اللاعب؟»'s own swapped for this game's."""
    own = GAMES[game].get("hashtag")
    if not own:
        return list(tags)
    out = [t for t in tags if t not in ("#من_اللاعب", "#guesstheplayer")]
    return out[:1] + [own] + out[1:]


def caption(game: str, g, rng: random.Random) -> str:
    text = rng.choice(CAPTIONS[game])
    if game == "duel":
        text = text.format(a=g[0]["name_ar"], b=g[1]["name_ar"])
    return text


def reel_for(game: str, g):
    if game == "duel":
        from .render.duel import DuelReel
        return DuelReel(*g)
    if game == "odd":
        from .render.odd import OddReel
        return OddReel(g)
    if game == "club":
        from .render.club import ClubReel
        return ClubReel(g)
    from .render.truefalse import TrueFalseReel
    return TrueFalseReel(g)


def players_of(game: str, g) -> list[dict]:
    if game == "duel":
        return list(g)
    if game == "tf":
        return [r["player"] for r in g]
    return list(g["players"])
