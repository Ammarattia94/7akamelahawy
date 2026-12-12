"""Builds one «من اللاعب؟» episode from a Transfermarkt player id.

Output: <dir>/episode.json plus photo.jpg / flag.png; crests go to assets/crests/<club_id>.png.
Every fact on screen comes from Transfermarkt. Quality gates (any failure -> EpisodeError,
and the player is skipped):
  * he must be at a club now (not retired / without club);
  * 2-12 clubs on the path, and the path must end at his current club;
  * a crest for every club.
Photo rule (same as AKHBAR): the portrait is tied to his Transfermarkt id (right player) and is
shown sharp at the reveal only if it was uploaded after he joined his current club. Otherwise
the reveal shows the current club's crest instead of his face.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path

from . import writer
from .career import build_path, norm
from .config import CREST_DIR, ROOT
from .render.card import ar_num
from .tm import Transfermarkt

log = logging.getLogger(__name__)


class EpisodeError(RuntimeError):
    pass


def euros(s: str) -> float:
    """'€120.00M' -> 120e6, '€850k' -> 850e3, '-' -> 0."""
    m = re.search(r"€\s*([\d.,]+)\s*(bn|m|k)?", (s or "").lower())
    if not m:
        return 0.0
    v = float(m.group(1).replace(",", ""))
    return v * {"bn": 1e9, "m": 1e6, "k": 1e3}.get(m.group(2) or "", 1)


def money_ar(value: float) -> str:
    if value <= 0:
        return ""
    if value >= 1e6:
        n, unit = value / 1e6, "مليون"
    else:
        n, unit = value / 1e3, "ألف"
    num = f"{n:.0f}" if abs(n - round(n)) < 0.05 else f"{n:.1f}"
    return f"{ar_num(num).replace('.', '٫')} {unit} يورو"


def difficulty_for(peak_value: float, cfg: dict, nation: str = "") -> str:
    """By peak market value, adjusted for an Egyptian audience: home players are easy,
    other Arab players one step easier."""
    th = cfg.get("difficulty", {})
    if peak_value >= float(th.get("easy_from_eur", 50e6)):
        level = 0
    elif peak_value >= float(th.get("medium_from_eur", 12e6)):
        level = 1
    else:
        level = 2
    if nation in th.get("home_nations", []):
        level = 0
    elif nation in th.get("arab_nations", []):
        level = max(0, level - 1)
    return ("easy", "medium", "hard")[level]


def prepare(tm_id: int, out_dir: Path, cfg: dict, tm: Transfermarkt | None = None,
            difficulty: str | None = None, write_text: bool = True) -> dict:
    tm = tm or Transfermarkt()
    prof = tm.profile(tm_id)
    if not prof.club_id:
        raise EpisodeError(f"{prof.name or tm_id}: not at a club now")
    for code in (cfg.get("pool") or {}).get("exclude_leagues") or []:          # e.g. no Egyptian league
        if prof.club_id in {cid for cid, _ in tm.competition_clubs(code)}:
            raise EpisodeError(f"{prof.name}: plays in {code} ({prof.club}), a league we leave out")
    transfers = tm.transfers(tm_id)

    def resolve_parent(name: str):
        want = norm(name).split()
        for cid, cname in tm.search_clubs(name)[:5]:
            have = norm(cname).split()
            if want and all(any(h.startswith(w) for h in have) for w in want):
                return cid, cname
        return None

    path = build_path(transfers, resolve_parent)
    if not 2 <= len(path) <= 12:
        raise EpisodeError(f"{prof.name}: {len(path)} clubs on the path (need 2-12)")
    if path[-1].club_id != prof.club_id:
        raise EpisodeError(f"{prof.name}: history ends at {path[-1].club}, profile says {prof.club}")

    out_dir.mkdir(parents=True, exist_ok=True)
    career = []
    for m in path:
        crest = tm.crest(m.club_id, CREST_DIR / f"{m.club_id}.png")
        if crest.stat().st_size < 500:
            raise EpisodeError(f"{prof.name}: crest for {m.club} looks empty")
        career.append({**m.as_dict(), "crest": crest.relative_to(ROOT).as_posix()})

    photo, verified = None, False
    if prof.photo_url:
        tm.photo(prof.photo_url, out_dir / "photo.jpg"); photo = "photo.jpg"
        if prof.photo_uploaded and prof.joined:
            joined = datetime(prof.joined.year, prof.joined.month, prof.joined.day, tzinfo=timezone.utc)
            verified = prof.photo_uploaded >= joined
    rule = cfg.get("photo") or {}
    if not photo and rule.get("require_photo", True):
        raise EpisodeError(f"{prof.name}: no photo on Transfermarkt")
    if photo and not verified and not rule.get("allow_older_photo", True):
        raise EpisodeError(f"{prof.name}: his photo is older than his current club")
    flag = "flag.png" if prof.nation_flag_id and tm.flag(prof.nation_flag_id, out_dir / "flag.png") else None

    values = [euros(prof.market_value)] + [euros(t.get("marketValue", "")) for t in transfers]
    peak = max(values) if values else 0.0
    diff = difficulty or difficulty_for(peak, cfg, prof.nation)
    last = next((t for t in transfers if not t.get("upcoming") and not t.get("futureTransfer")), {})

    ep = {
        "id": f"tm{tm_id}",
        "tm_id": tm_id,
        "name_en": prof.name,
        "club_en": prof.club,
        "club_id": prof.club_id,
        "joined": prof.joined.isoformat() if prof.joined else None,
        "position_en": prof.position,
        "position_ar": writer.POSITION_AR.get(prof.position, ""),
        "nation_en": prof.nation,
        "flag": flag,
        "market_value": prof.market_value,
        "market_value_ar": money_ar(euros(prof.market_value)),
        "peak_value_eur": peak,
        "difficulty": diff,
        "career": career,
        "photo": photo,
        "photo_uploaded": prof.photo_uploaded.isoformat() if prof.photo_uploaded else None,
        "photo_verified": verified,
        "last_move": {"date": last.get("date"), "fee": last.get("fee"),
                      "from": (last.get("from") or {}).get("clubName"), "to": (last.get("to") or {}).get("clubName")},
        "source": f"https://www.transfermarkt.com/x/profil/spieler/{tm_id}",
        "prepared_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    if write_text:
        facts = {k: ep[k] for k in ("tm_id", "name_en", "club_en", "club_id", "position_en", "nation_en",
                                    "market_value", "difficulty", "last_move")}
        facts["career"] = [f"{c['year']} {c['club']}{' (loan)' if c['loan'] else ''}" for c in career]
        ep.update(writer.write_episode(facts, cfg))
    save(ep, out_dir)
    ep = resolve(ep, out_dir)
    log.info("prepared %s: %d clubs, difficulty %s, photo verified=%s", prof.name, len(career), diff, verified)
    return ep


def save(ep: dict, out_dir: Path) -> Path:
    p = out_dir / "episode.json"
    p.write_text(json.dumps(ep, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return p


def load(out_dir: Path) -> dict:
    """Episode with absolute asset paths, ready for rendering."""
    return resolve(json.loads((out_dir / "episode.json").read_text(encoding="utf-8")), out_dir)


def resolve(ep: dict, out_dir: Path) -> dict:
    ep = {**ep, "career": [{**c, "crest": str(ROOT / c["crest"])} for c in ep["career"]]}
    for key in ("photo", "flag"):
        if ep.get(key):
            ep[key] = str(out_dir / ep[key])
    return ep
