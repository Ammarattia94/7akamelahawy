"""Turns a Transfermarkt transfer history into the club path shown on the quiz.

Rules (they reproduce the hand-made episodes):
  * academy teams (U17, U18, U19, Youth...) are left out;
  * B / II / U21 / U23 / reserve teams count as the parent club, so the year on a coin is the
    year he first joined that club at reserve or senior level;
  * "End of loan" returns are skipped, so a loan spell appears once, tagged as a loan;
  * consecutive moves to the same club merge (a loan made permanent shows without the tag);
  * future transfers, "Retired", "Without Club" and similar are ignored.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass
from typing import Callable

NON_CLUBS = {515, 123, 2113, 75}          # Without Club, Retired, Career break, Unknown
NON_CLUB_NAMES = {"without club", "retired", "career break", "unknown", "ban"}

YOUTH_RE = re.compile(
    r"(\bU-?1[0-9]\b|\bSub-?1[0-9]\b|\bYth\.?|\bYouth\b|\bJuvenil|\bJgd\.?|\bAcademy\b|\bJuniors?\b|\bCadete)",
    re.I)
RESERVE_TOKENS = re.compile(
    r"(\bU-?2[0-3]\b|\bSub-?2[0-3]\b|\bB\b|\bC\b|\bII\b|\bIII\b|\bReserves?\b|\bRes\.|\bCastilla\b|\bAtl[eè]tic\b"
    r"|\bPromesas\b|\bNext Gen\b|\bAmateure\b|^Jong\s+|\bPrimavera\b|\bFuturo\b)",
    re.I)


@dataclass
class Move:
    club_id: int
    club: str
    year: int
    loan: bool

    def as_dict(self) -> dict:
        return asdict(self)


def club_id(href: str) -> int | None:
    m = re.search(r"/verein/(\d+)", href or "")
    return int(m.group(1)) if m else None


def is_youth(name: str) -> bool:
    return bool(YOUTH_RE.search(name))


def is_reserve(name: str) -> bool:
    return bool(RESERVE_TOKENS.search(name))


def parent_name(name: str) -> str:
    return " ".join(RESERVE_TOKENS.sub(" ", name).split())


def norm(name: str) -> str:
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(fc|cf|afc|sc|ac|cd|ud|sd|rc|rcd|sv|vfb|vfl|fk|sk|ssc|as|ss|club|de|futbol|football)\b", " ", s)
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", s).split())


def _year(t: dict) -> int | None:
    m = re.search(r"(\d{4})", t.get("date") or t.get("dateUnformatted") or "")
    return int(m.group(1)) if m else None


def build_path(transfers: list[dict],
               resolve_parent: Callable[[str], tuple[int, str] | None] | None = None) -> list[Move]:
    """transfers: Transfermarkt ceapi list (newest first, as returned)."""
    rows = [t for t in transfers if not t.get("futureTransfer") and not t.get("upcoming")]
    rows.sort(key=lambda t: (t.get("dateUnformatted") or "", _year(t) or 0))
    if rows and not rows[0].get("dateUnformatted"):
        rows = list(reversed([t for t in transfers if not t.get("futureTransfer") and not t.get("upcoming")]))

    # senior clubs seen anywhere in the history, used to map reserve teams to their parent
    seniors: dict[str, tuple[int, str]] = {}
    for t in rows:
        for side in ("from", "to"):
            c = t.get(side) or {}
            name, cid = c.get("clubName", ""), club_id(c.get("href", ""))
            if cid and name and not is_youth(name) and not is_reserve(name):
                seniors.setdefault(norm(name), (cid, name))

    def parent(name: str, cid: int) -> tuple[int, str]:
        p = parent_name(name)
        key = norm(p)
        if key in seniors:
            return seniors[key]
        want = set(key.split())
        for k, v in seniors.items():
            have = set(k.split())
            if want and (want <= have or have <= want):
                return v
        if resolve_parent:
            found = resolve_parent(p)
            if found:
                return found
        return cid, p or name

    def senior_of(club: dict) -> tuple[int | None, str]:
        name, cid = club.get("clubName", ""), club_id(club.get("href", ""))
        if cid and is_reserve(name):
            return parent(name, cid)
        return cid, name

    moves: list[Move] = []
    for t in rows:
        fee = (t.get("fee") or "").lower()
        if "end of loan" in fee:
            continue
        to = t.get("to") or {}
        name, cid, year = to.get("clubName", ""), club_id(to.get("href", "")), _year(t)
        if not cid or not year or cid in NON_CLUBS or name.strip().lower() in NON_CLUB_NAMES:
            continue
        if is_youth(name):
            continue
        cid, name = senior_of(to)
        frm = t.get("from") or {}
        if not is_youth(frm.get("clubName", "")) and senior_of(frm)[0] == cid and any(m.club_id == cid for m in moves):
            continue                       # promotion inside the same club (B team -> first team)
        loan = "loan" in fee
        if moves and moves[-1].club_id == cid:
            moves[-1].loan = moves[-1].loan and loan
            continue
        moves.append(Move(cid, name, year, loan))
    return moves
