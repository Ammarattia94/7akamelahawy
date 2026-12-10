"""Keeps the player pool topped up from Transfermarkt squads.

When fewer than `pool.min_ready` players are left to post, the bot takes a few clubs from
the leagues in config.yaml (biggest clubs first, rotating day by day) and adds the squad
players worth at least that league's `min_value_eur`. Whether a player is actually usable
(2-12 clubs, at a club, path ends at his club) is still checked later, when he is picked.
"""
from __future__ import annotations

import logging
import random
from datetime import datetime

import yaml

from . import state as st
from .config import POOL_PATH, load_pool
from .episode import euros
from .tm import Transfermarkt, TransfermarktError

log = logging.getLogger(__name__)
HEADER = "# Players the bot picks from. tm = Transfermarkt id. Optional: difficulty: easy|medium|hard\n"


def ready_count(state: dict, now: datetime) -> int:
    skip = st.posted_ids(state) | st.blocked_ids(state, now)
    return sum(1 for p in load_pool() if int(p["tm"]) not in skip)


def save_pool(players: list[dict]) -> None:
    POOL_PATH.write_text(HEADER + yaml.safe_dump({"players": players}, allow_unicode=True, sort_keys=False),
                         encoding="utf-8")


def refill(state: dict, cfg: dict, now: datetime, tm: Transfermarkt, force: bool = False) -> int:
    """Adds players if the pool runs low. Returns how many were added."""
    pcfg = cfg.get("pool", {})
    if not force and ready_count(state, now) >= int(pcfg.get("min_ready", 30)):
        return 0
    sources = pcfg.get("sources", [])
    if not sources:
        return 0
    players = load_pool()
    have = {int(p["tm"]) for p in players} | st.posted_ids(state)
    rng = random.Random(now.strftime("%Y%m%d%H"))
    target, added, clubs_tried = int(pcfg.get("add_per_refill", 25)), 0, 0
    order = sources[:]
    rng.shuffle(order)
    for src in order * 2:
        if added >= target or clubs_tried >= int(pcfg.get("max_clubs_per_refill", 5)):
            break
        try:
            clubs = tm.competition_clubs(src["league"])[: int(src.get("top_clubs", 10))]
            if not clubs:
                continue
            club_id, club_name = rng.choice(clubs)
            squad = tm.squad(club_id)
        except TransfermarktError as exc:
            log.warning("pool refill: %s", exc)
            break
        clubs_tried += 1
        floor = float(src.get("min_value_eur", 10e6))
        for tm_id, name, mv in squad:
            if tm_id in have or euros(mv) < floor:
                continue
            players.append({"tm": tm_id, "name": name, "club": club_name, "from": src["league"]})
            have.add(tm_id)
            added += 1
        log.info("pool refill: %s (%s) -> pool now %d", club_name, src["league"], len(players))
    if added:
        save_pool(players)
    return added
