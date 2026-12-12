"""Transfermarkt client: player search, profile, transfer history, crests and photos.

Requests identify the bot honestly (no browser disguise), are spaced out, and are cached on
disk for a day so a run makes only a handful of calls. If Transfermarkt refuses the bot,
TransfermarktError is raised; we never try to get around a block.
"""
from __future__ import annotations

import hashlib
from urllib.parse import quote_plus
import json
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from html import unescape
from pathlib import Path

import httpx

from .config import CACHE_DIR, USER_AGENT

log = logging.getLogger(__name__)

BASE = "https://www.transfermarkt.com"
CREST_URL = "https://tmssl.akamaized.net//images/wappen/big/{id}.png"
FLAG_URL = "https://tmssl.akamaized.net//images/flagge/head/{id}.png"
GAP_SECONDS = 1.5          # pause between live requests
CACHE_HOURS = 20


class TransfermarktError(RuntimeError):
    pass


@dataclass
class Profile:
    tm_id: int
    name: str
    club: str                 # "" if retired / without club
    club_id: int | None
    joined: date | None       # date he joined the current club
    position: str
    nation: str
    nation_flag_id: int | None
    market_value: str         # e.g. "€120.00M" or ""
    photo_url: str            # big portrait, "" if Transfermarkt has none
    photo_uploaded: datetime | None
    birth: str = ""
    extra: dict = field(default_factory=dict)


class Transfermarkt:
    def __init__(self, client: httpx.Client | None = None, cache_dir: Path = CACHE_DIR / "tm"):
        self.http = client or httpx.Client(
            timeout=30, follow_redirects=True,
            headers={"User-Agent": USER_AGENT, "Accept-Language": "en"})
        self.cache_dir = cache_dir
        self._last = 0.0

    # ---- transport --------------------------------------------------------------------------
    def _get(self, url: str, binary: bool = False, cache: bool = True):
        key = hashlib.sha1(url.encode()).hexdigest()[:20]
        path = self.cache_dir / key
        if cache and path.exists() and time.time() - path.stat().st_mtime < CACHE_HOURS * 3600:
            data = path.read_bytes()
            return data if binary else data.decode("utf-8", "replace")
        wait = GAP_SECONDS - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        for attempt in range(3):            # this PC's line drops now and then (a badge timed out on 12 Dec 2026)
            try:
                resp = self.http.get(url)
                break
            except httpx.TransportError as exc:
                if attempt == 2:
                    raise TransfermarktError(f"GET {url}: {exc}") from exc
                time.sleep(10 * (attempt + 1))
            except httpx.HTTPError as exc:
                raise TransfermarktError(f"GET {url}: {exc}") from exc
            finally:
                self._last = time.monotonic()
        if resp.status_code in (202, 403, 429):     # 202 = bot check page (cloud servers)
            raise TransfermarktError(f"Transfermarkt refused the request ({resp.status_code}) for {url}")
        if resp.status_code != 200:
            raise TransfermarktError(f"GET {url} -> {resp.status_code}")
        if cache:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(resp.content)
        return resp.content if binary else resp.text

    # ---- search -----------------------------------------------------------------------------
    def search_players(self, query: str) -> list[tuple[int, str, str]]:
        """[(tm_id, name, club)] in Transfermarkt's own relevance order."""
        html = self._get(f"{BASE}/schnellsuche/ergebnis/schnellsuche?query={quote_plus(query)}")
        return parse_search(html)

    def search_clubs(self, query: str) -> list[tuple[int, str]]:
        html = self._get(f"{BASE}/schnellsuche/ergebnis/schnellsuche?query={quote_plus(query)}")
        out, seen = [], set()
        for title, cid in re.findall(r'<a title="([^"]+)" href="/[^/"]+/startseite/verein/(\d+)"', html):
            if cid not in seen:
                seen.add(cid)
                out.append((int(cid), unescape(title)))
        return out

    # ---- leagues & squads (used to refill the player pool) ----------------------------------
    def competition_clubs(self, code: str) -> list[tuple[int, str]]:
        """Clubs of a league (e.g. GB1, EGY1), in Transfermarkt's order (biggest squad value first)."""
        return parse_competition(self._get(f"{BASE}/x/startseite/wettbewerb/{code}"))

    def squad(self, club_id: int) -> list[tuple[int, str, str]]:
        """[(tm_id, name, market value)] of a club's current squad."""
        return parse_squad(self._get(f"{BASE}/x/kader/verein/{club_id}"))

    # ---- player -----------------------------------------------------------------------------
    def profile(self, tm_id: int) -> Profile:
        return parse_profile(self._get(f"{BASE}/x/profil/spieler/{tm_id}"), tm_id)

    def transfers(self, tm_id: int) -> list[dict]:
        data = json.loads(self._get(f"{BASE}/ceapi/transferHistory/list/{tm_id}"))
        return data.get("transfers", [])

    # ---- images -----------------------------------------------------------------------------
    def crest(self, club_id: int, dest: Path) -> Path:
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(self._get(CREST_URL.format(id=club_id), binary=True, cache=False))
        return dest

    def flag(self, flag_id: int, dest: Path) -> Path:
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(self._get(FLAG_URL.format(id=flag_id), binary=True, cache=False))
        return dest

    def photo(self, url: str, dest: Path) -> Path:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(self._get(url, binary=True, cache=False))
        return dest


# ---- parsers (pure functions, unit-tested) -----------------------------------------------------
def parse_search(html: str) -> list[tuple[int, str, str]]:
    out, seen = [], set()
    rows = re.split(r'<td class="hauptlink">', html)[1:]
    for row in rows:
        m = re.search(r'<a title="([^"]+)" href="/[^/"]+/profil/spieler/(\d+)"', row)
        if not m or m.group(2) in seen:
            continue
        seen.add(m.group(2))
        club = re.search(r'href="/[^/"]+/startseite/verein/\d+">([^<]+)</a>', row)
        out.append((int(m.group(2)), unescape(m.group(1)), unescape(club.group(1)) if club else ""))
    return out


def parse_competition(html: str) -> list[tuple[int, str]]:
    out, seen = [], set()
    for title, cid in re.findall(r'<a title="([^"]+)" href="/[^/"]+/startseite/verein/(\d+)(?:/saison_id/\d+)?"', html):
        if cid not in seen:
            seen.add(cid)
            out.append((int(cid), unescape(title)))
    return out


def parse_squad(html: str) -> list[tuple[int, str, str]]:
    out, seen = [], set()
    for row in re.split(r"<tr class=\"(?:odd|even)\">", html)[1:]:
        m = re.search(r'<td class="hauptlink">\s*<a[^>]*href="/[^/"]+/profil/spieler/(\d+)"[^>]*>\s*([^<]+?)\s*</a>', row)
        if not m or m.group(1) in seen:
            continue
        seen.add(m.group(1))
        mv = re.search(r'<td class="rechts hauptlink">\s*<a[^>]*>([^<]+)</a>', row)
        out.append((int(m.group(1)), unescape(m.group(2)), mv.group(1).strip() if mv else ""))
    return out


def _text_after(html: str, label: str, span: int = 600) -> str:
    """First non-empty text node after a label like 'Position:'."""
    i = html.find(label)
    if i < 0:
        return ""
    chunk = re.sub(r"<[^>]+>", "\n", html[i + len(label): i + len(label) + span])
    for line in chunk.splitlines():
        line = unescape(line).strip()
        if line:
            return line
    return ""


def _date(s: str) -> date | None:
    m = re.search(r"(\d{2})/(\d{2})/(\d{4})", s or "")
    if not m:
        m2 = re.search(r"([A-Z][a-z]{2}) (\d{1,2}), (\d{4})", s or "")
        if not m2:
            return None
        return datetime.strptime(m2.group(0), "%b %d, %Y").date()
    d, mo, y = map(int, m.groups())
    return date(y, mo, d)


def parse_profile(html: str, tm_id: int) -> Profile:
    h1 = re.search(r'<h1 class="data-header__headline-wrapper[^"]*">(.*?)</h1>', html, re.S)
    name = ""
    if h1:
        inner = re.sub(r'<span class="data-header__shirt-number">.*?</span>', "", h1.group(1), flags=re.S)
        name = " ".join(unescape(re.sub(r"<[^>]+>", " ", inner)).split())
    club_m = re.search(r'class="data-header__club"[^>]*>\s*<a title="([^"]+)" href="/[^/"]+/startseite/verein/(\d+)"',
                       html)
    club, club_id = (unescape(club_m.group(1)), int(club_m.group(2))) if club_m else ("", None)
    if club_id in (515, 123, 2113, 75):          # Without Club, Retired, Career break, Unknown
        club, club_id = "", None
    cit_i = html.find("Citizenship:")
    flags = re.findall(r'flagge/\w+/(\d+)\.png[^"]*"[^>]*title="([^"]+)"', html[cit_i: cit_i + 800]) if cit_i >= 0 else []
    mv_i = html.find("data-header__market-value-wrapper")
    mv_txt = re.sub(r"<[^>]+>", "", html[mv_i: mv_i + 400]).split("Last update")[0] if mv_i >= 0 else ""
    mv = re.search(r"€\s*[\d.,]+\s*(?:bn|m|k)?", unescape(mv_txt), re.I)
    img = re.search(r'<img src="([^"]+)"[^>]*class="data-header__profile-image"', html)
    photo_url, uploaded = "", None
    if img and "default" not in img.group(1):
        photo_url = img.group(1).split("?")[0].replace("/portrait/header/", "/portrait/big/")
        ts = re.search(r"-(\d{10})\.", photo_url)
        if ts:
            uploaded = datetime.fromtimestamp(int(ts.group(1)), tz=timezone.utc)
    return Profile(
        tm_id=tm_id,
        name=name,
        club=club,
        club_id=club_id,
        joined=_date(_text_after(html, "Joined:")),
        position=_text_after(html, "Position:"),
        nation=unescape(flags[0][1]) if flags else _text_after(html, "Citizenship:"),
        nation_flag_id=int(flags[0][0]) if flags else None,
        market_value=(mv.group(0).replace(" ", "") if mv else ""),
        photo_url=photo_url,
        photo_uploaded=uploaded,
        birth=_text_after(html, "Date of birth/Age:"),
    )
