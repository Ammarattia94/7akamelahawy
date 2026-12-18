import json
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
import yaml

from hakam.__main__ import is_due, open_slot, wanted_difficulty
from hakam.career import build_path, is_reserve, is_youth, parent_name
from hakam.episode import difficulty_for, euros, money_ar
from hakam.render.card import Card, row_split
from hakam.tm import parse_competition, parse_profile, parse_squad
from hakam.writer import write_episode

FIX = Path(__file__).parent / "fixtures"


def transfers(tm_id):
    return json.loads((FIX / f"transfers_{tm_id}.json").read_text(encoding="utf-8"))["transfers"]


# ---- career path ----------------------------------------------------------------------------------
def test_rogers_path_matches_hand_made_episode():
    path = build_path(transfers(503743), lambda name: (281, "Manchester City") if name == "Man City" else None)
    assert [(m.club, m.year, m.loan) for m in path] == [
        ("Manchester City", 2019, False), ("Lincoln City", 2021, True), ("Bournemouth", 2021, True),
        ("Blackpool", 2023, True), ("Middlesbrough", 2023, False), ("Aston Villa", 2024, False),
        ("Chelsea", 2026, False)]


def test_haissem_hassan_reserve_team_and_promotion_collapse():
    path = build_path(transfers(620164))
    assert [(m.club, m.year, m.loan) for m in path][:5] == [
        ("LB Châteauroux", 2018, False), ("Villarreal", 2020, False), ("CD Mirandés", 2021, True),
        ("Sporting Gijón", 2023, True), ("Real Oviedo", 2024, False)]


@pytest.mark.parametrize("name", ["Man City U23", "Villarreal CF B", "Jong PSV", "Real Madrid Castilla", "Bayern Munich II"])
def test_reserve_names(name):
    assert is_reserve(name) and not is_youth(name)


@pytest.mark.parametrize("name", ["West Brom U18", "Paris FC Youth", "Châteauroux U17", "Ajax U19"])
def test_youth_names(name):
    assert is_youth(name)


def test_parent_name():
    assert parent_name("Man City U23") == "Man City"
    assert parent_name("Jong PSV") == "PSV"


def test_loan_made_permanent_shows_without_tag():
    t = [
        {"date": "01/07/2022", "dateUnformatted": "2022-07-01", "fee": "loan transfer",
         "from": {"clubName": "A", "href": "/a/verein/1"}, "to": {"clubName": "B", "href": "/b/verein/2"}},
        {"date": "30/06/2023", "dateUnformatted": "2023-06-30", "fee": "End of loan",
         "from": {"clubName": "B", "href": "/b/verein/2"}, "to": {"clubName": "A", "href": "/a/verein/1"}},
        {"date": "01/07/2023", "dateUnformatted": "2023-07-01", "fee": "€5.00M",
         "from": {"clubName": "A", "href": "/a/verein/1"}, "to": {"clubName": "B", "href": "/b/verein/2"}},
    ]
    path = build_path(list(reversed(t)))
    assert [(m.club, m.year, m.loan) for m in path] == [("B", 2022, False)]


# ---- Transfermarkt profile ------------------------------------------------------------------------
def test_parse_profile():
    p = parse_profile((FIX / "profile_503743.html").read_text(encoding="utf-8"), 503743)
    assert p.name == "Morgan Rogers"
    assert (p.club, p.club_id) == ("Chelsea FC", 631)
    assert p.joined.isoformat() == "2026-07-21"
    assert p.position == "Left Winger"
    assert (p.nation, p.nation_flag_id) == ("England", 189)
    assert p.market_value == "€120.00M"
    assert p.photo_url.endswith("/portrait/big/503743-1793960714.jpg")
    assert p.photo_uploaded.date().isoformat() == "2026-11-06"


# ---- money & difficulty ---------------------------------------------------------------------------
def test_money():
    assert euros("€120.00M") == 120e6 and euros("€850k") == 850e3 and euros("-") == 0
    assert money_ar(120e6) == "١٢٠ مليون يورو"
    assert money_ar(1.2e6) == "١٫٢ مليون يورو"
    assert money_ar(850e3) == "٨٥٠ ألف يورو"


CFG = {"difficulty": {"easy_from_eur": 50e6, "medium_from_eur": 12e6, "home_nations": ["Egypt"],
                      "arab_nations": ["Algeria", "Morocco"]},
       "schedule": {"timezone": "Africa/Cairo", "interval_hours": 5, "active_from": "11:00",
                    "active_until": "00:30", "rotation": ["easy", "medium", "hard"]}}


def test_difficulty_audience():
    assert difficulty_for(90e6, CFG, "England") == "easy"
    assert difficulty_for(20e6, CFG, "England") == "medium"
    assert difficulty_for(5e6, CFG, "England") == "hard"
    assert difficulty_for(5e6, CFG, "Egypt") == "easy"          # Egyptian audience knows him
    assert difficulty_for(20e6, CFG, "Algeria") == "easy"       # Arab: one step easier
    assert difficulty_for(5e6, CFG, "Morocco") == "medium"


# ---- schedule -------------------------------------------------------------------------------------
def utc(h, m=0, day=10):
    return datetime(2026, 12, day, h, m, tzinfo=timezone.utc)   # Cairo = UTC+2 in December


def test_every_five_hours_inside_active_hours():
    state = {"posts": []}
    assert not is_due(state, CFG, utc(7))          # 09:00 Cairo: too early
    assert is_due(state, CFG, utc(9))              # 11:00 Cairo: first reel
    state["posts"].append({"tm_id": 1, "at": utc(9).isoformat()})
    assert not is_due(state, CFG, utc(12))         # 3 h later
    assert is_due(state, CFG, utc(13, 55))         # 4h55 later is close enough
    state["posts"].append({"tm_id": 2, "at": utc(14).isoformat()})
    assert is_due(state, CFG, utc(19))             # 21:00 Cairo
    state["posts"].append({"tm_id": 3, "at": utc(19).isoformat()})
    assert not is_due(state, CFG, utc(0, day=11))  # 02:00 Cairo: sleeping hours
    assert is_due(state, CFG, utc(9, day=11))      # next morning


def test_rotation():
    assert wanted_difficulty({"posts": []}, CFG) == "easy"
    assert wanted_difficulty({"posts": [{}] * 4}, CFG) == "medium"


SLOTS = {**CFG, "schedule": {**CFG["schedule"], "slots": ["11:00", "16:00", "21:00"], "grace_hours": 3,
                               "min_gap_hours": 2}}


def test_fixed_slots():
    state = {"posts": []}
    assert not is_due(state, SLOTS, utc(8, 50))        # 10:50 Cairo: before the first slot
    assert is_due(state, SLOTS, utc(9, 5))             # 11:05
    state["posts"].append({"tm_id": 1, "at": utc(9, 6).isoformat()})
    assert not is_due(state, SLOTS, utc(11))           # 13:00: the 11:00 slot is served
    assert is_due(state, SLOTS, utc(14, 1))            # 16:01
    state["posts"].append({"tm_id": 2, "at": utc(14, 3).isoformat()})
    assert not is_due(state, SLOTS, utc(15))
    # the 21:00 slot is not served until 00:30: too late, skipped
    assert is_due(state, SLOTS, utc(21))               # 23:00, still inside grace
    assert not is_due(state, SLOTS, utc(22, 30, day=10))   # 00:30: grace is over
    assert open_slot(SLOTS, utc(22, 30)) is None
    assert open_slot(SLOTS, utc(20)).hour == 21        # late slot found from the next local day too
    # a late post for one slot does not let the next slot double up within the minimum gap
    state["posts"].append({"tm_id": 3, "at": utc(8, 0, day=11).isoformat()})   # 10:00 (manual)
    assert not is_due(state, SLOTS, utc(9, 10, day=11))   # 11:10: posted 30+ min before... gap rule
    assert is_due(state, SLOTS, utc(10, 1, day=11))       # 12:01: two hours since, slot still open


def test_real_config_posts_seven_a_day():
    """Two career games followed by five café slots, each exactly once."""
    from datetime import timedelta
    from zoneinfo import ZoneInfo
    from hakam.config import load_config
    cfg = load_config()
    state, t = {"posts": []}, utc(0, day=10)
    while t < utc(0, day=11):
        if is_due(state, cfg, t):
            from hakam.__main__ import career_slot, open_slot
            slot = open_slot(cfg, t)
            state["posts"].append({"tm_id": len(state["posts"]), "at": t.isoformat(),
                                   "career_slot": slot.isoformat() if career_slot(cfg, slot) else None})
        t += timedelta(minutes=2)
    cairo = [datetime.fromisoformat(p["at"]).astimezone(ZoneInfo("Africa/Cairo")).strftime("%H:%M") for p in state["posts"]]
    assert cairo == cfg["schedule"]["slots"] == ["10:00", "12:00", "13:00", "15:00", "17:00", "19:00", "22:00"]


# ---- layout ---------------------------------------------------------------------------------------
def test_row_split():
    assert row_split(2) == [2] and row_split(3) == [3] and row_split(4) == [2, 2]
    assert row_split(5) == [3, 2] and row_split(7) == [3, 2, 2] and row_split(9) == [3, 3, 3]
    assert row_split(10) == [4, 3, 3] and row_split(12) == [4, 4, 4]


def test_layout_stays_in_instagram_safe_zone_and_snakes():
    from hakam.render.card import BUTTONS_X, BUTTONS_Y, SAFE_BOTTOM, SAFE_TOP
    for n in range(2, 13):
        c = Card({"career": [{"crest": "x", "year": 2000 + i, "loan": False} for i in range(n)]})
        r = c.COIN * c.scale / 2
        for i in range(n):
            x, y = c.coin_pos(i)
            assert SAFE_TOP < y - r and y + r + 60 < SAFE_BOTTOM          # coin + year label
            assert x + r < (BUTTONS_X if y + r > BUTTONS_Y else 1060) and x - r > 20
        assert c.clubs_bottom < c.PCY - c.RING_R                          # photo sits under the clubs
        assert c.PCY + c.RING_R + 45 < SAFE_BOTTOM                        # ring + tier pill above caption
    c = Card({"career": [{"crest": "x", "year": 2000 + i, "loan": False} for i in range(10)]})
    xs = [c.coin_pos(i)[0] for i in range(10)]
    assert xs[0] > xs[3]          # first row right to left
    assert xs[4] < xs[6]          # second row snakes back left to right


def test_cover_fits_instagram_grid_and_feed_crops():
    """Profile grid shows y 240-1680 of a reel cover (3:4), the feed y 285-1635 (4:5)."""
    for n in range(2, 13):
        c = Card({"career": [{"crest": "x", "year": 2000 + i, "loan": False} for i in range(n)]})
        dc = c._cover_size()
        for x, y in c._cover_positions(dc, c.COVER_TOP, c.COVER_BOTTOM):
            assert c.COVER_TOP <= y - 0.71 * dc and y + 0.85 * dc <= c.COVER_BOTTOM      # badge .. year
            assert 75 <= x - 0.62 * dc and x + 0.62 * dc <= 1005      # coin + its number badge (0.59) + shadow
        assert 285 < c.COVER_TOP - 260 and c.COVER_BOTTOM + 200 < 1635                    # title .. brand line


# ---- writer safety --------------------------------------------------------------------------------
def test_caption_never_gives_the_answer(monkeypatch, tmp_path):
    import hakam.writer as w
    monkeypatch.setattr(w, "NAMES_PATH", tmp_path / "names.json")
    monkeypatch.setattr(w, "run_claude", lambda *a, **k: {
        "name_ar": "مورجان روجرز", "club_ar": "تشيلسي", "caption": "سهلة! ده مورجان روجرز طبعًا"})
    out = write_episode({"tm_id": 1, "name_en": "Morgan Rogers", "club_en": "Chelsea FC", "club_id": 631,
                         "difficulty": "easy"}, {})
    assert "روجرز" not in out["caption"] and out["name_ar"] == "مورجان روجرز"


def test_league_and_squad_parsers():
    clubs = parse_competition((FIX / "competition_EGY1.html").read_text(encoding="utf-8"))
    assert clubs[:3] == [(664, "Zamalek SC"), (7, "Al Ahly FC"), (44664, "Pyramids FC")]
    assert len({c for c, _ in clubs}) == len(clubs)
    squad = parse_squad((FIX / "squad_1110.html").read_text(encoding="utf-8"))
    assert len(squad) > 15 and squad[0] == (1018834, "Matty Young", "€450.0K")


# ---- the other games ------------------------------------------------------------------------------
def _eps(tmp_path):
    from PIL import Image
    photo = tmp_path / "p.jpg"; Image.new("RGB", (60, 60), (90, 90, 90)).save(photo)
    car = {1: [5, 31], 2: [5, 11], 3: [5, 27], 4: [631, 11], 5: [27, 31], 6: [418, 5]}
    vals = {1: "€20.00M", 2: "€30.00M", 3: "€8.00M", 4: "€55.00M", 5: "€12.00M", 6: "€3.00M"}
    return [{"tm_id": i, "id": f"tm{i}", "name_en": f"P{i}", "name_ar": f"لاعب {i}", "club_id": c[-1],
             "market_value": vals[i], "peak_value_eur": 1e7 * i, "photo": str(photo),
             "career": [{"club_id": x} for x in c]} for i, c in car.items()]


def test_slot_picks_its_game():
    from hakam.games import game_for
    cfg = yaml.safe_load(Path(__file__).resolve().parents[1].joinpath("config.yaml").read_text(encoding="utf-8"))
    cairo = ZoneInfo("Africa/Cairo")
    assert list(cfg["schedule"]["games"].values()) == ["crests", "crests", "full", "short1", "short2", "short3", "short4"]
    cfg["schedule"]["games"] = dict(zip(("10:00","13:00","16:00","19:00","22:00"), ("who","duel","odd","club","tf")))
    got = [game_for(cfg, datetime(2026, 12, 12, int(h), 0, tzinfo=cairo)) for h in (10, 13, 16, 19, 22)]
    assert got == ["who", "duel", "odd", "club", "tf"] and game_for(cfg, None) == "who"


def test_games_pick_real_material_and_never_repeat(tmp_path):
    import random
    from hakam import games
    eps = _eps(tmp_path)
    odd = games.pick_odd(eps, random.Random(1))
    stranger = odd["players"][odd["odd"]]
    assert odd["club_id"] == 5 and 5 not in {c["club_id"] for c in stranger["career"]}
    assert sum(5 in {c["club_id"] for c in p["career"]} for p in odd["players"]) == 3
    tf = games.pick_truefalse(eps, random.Random(2))
    for r in tf:
        played = {c["club_id"] for c in r["player"]["career"]}
        assert (r["club_id"] in played) == r["truth"] and r["club_ar"]
    assert {r["truth"] for r in tf} == {True, False}
    used = set()
    for _ in range(3):                                    # a pair shown once is not shown again
        pair = games.pick("duel", eps, random.Random(3), used)
        k = games.keys_of("duel", pair)[0]
        assert k not in used
        used.add(k)
    club = games.pick("club", eps, random.Random(4), {"club:5"})
    assert club and club["club_id"] != 5


def test_one_game_never_gives_another_away(tmp_path):
    """12 Dec: «مين الغريب؟» showed Roma with three players, and «خمّن النادي» asked for Roma
    three hours later with the same three. A club used by one game is off for the other, and
    the players shown sit out the next days."""
    import random
    from datetime import datetime, timezone
    from hakam import games
    eps = _eps(tmp_path)
    odd = games.pick_odd(eps, random.Random(1))
    shown = [int(p["tm_id"]) for p in odd["players"]]
    state = {"posts": [{"id": "odd-20261212-1600", "game": "odd", "keys": games.keys_of("odd", odd),
                        "players": shown, "at": "2026-12-12T14:00:00+00:00"}]}
    used = games.used_keys(state, now=datetime(2026, 12, 12, 17, 0, tzinfo=timezone.utc))
    for seed in range(20):
        club = games.pick("club", eps, random.Random(seed), used)
        if club:
            assert club["club_id"] != odd["club_id"]
            assert not {int(p["tm_id"]) for p in club["players"]} & set(shown)
        again = games.pick("odd", eps, random.Random(seed), used)
        if again:
            assert again["club_id"] != odd["club_id"]
    later = games.used_keys(state, now=datetime(2026, 12, 25, tzinfo=timezone.utc))
    assert f"player:{shown[0]}" not in later and f"clubseen:{odd['club_id']}" in later


def test_game_posts_do_not_block_players():
    from hakam import state as st
    state = st.empty()
    m = {"id": "duel-20261212-1300", "tm_id": None, "game": "duel", "name_en": "x", "keys": ["duel:1-2"], "players": [1, 2]}
    state["posts"].append({**st.post_entry(m), "at": "2026-12-12T11:00:00+00:00"})
    assert st.posted_ids(state) == set() and st.already_posted(state, m)
    assert not st.already_posted(state, {**m, "id": "duel-20261213-1300"})


def test_game_cover_box_fits_grid_and_feed_crops():
    from hakam.render.pieces import COVER_BOX
    x0, y0, x1, y1 = COVER_BOX
    assert 75 <= x0 and x1 <= 1005 and 285 < 390 - 100 and y0 > 540 and y1 < 1478 - 50 and 1575 + 25 < 1635


def test_who_queue_skips_players_from_recent_games(tmp_path, monkeypatch):
    """12 Dec: a duel showed two players who were also next in the «من اللاعب؟» queue."""
    import json
    from datetime import datetime, timedelta, timezone
    from hakam import __main__ as M
    q = tmp_path / "queue"
    for tm in (111, 222):
        (q / f"tm{tm}").mkdir(parents=True)
        (q / f"tm{tm}" / "episode.json").write_text(json.dumps(
            {"tm_id": tm, "caption": "c", "name_ar": "x", "prepared_at": str(tm)}), encoding="utf-8")
    monkeypatch.setattr(M, "QUEUE_DIR", q)
    monkeypatch.setattr(M, "photo_ok", lambda ep, d, cfg: True)
    now = datetime.now(timezone.utc)
    state = {"posts": [{"id": "duel-x", "game": "duel", "keys": ["duel:111-999"], "players": [111, 999],
                        "at": (now - timedelta(hours=3)).isoformat()}]}
    assert [d.name for d in M.queued(state, {})] == ["tm222"]
    state["posts"][0]["at"] = (now - timedelta(days=8)).isoformat()      # rested long enough
    assert [d.name for d in M.queued(state, {})] == ["tm111", "tm222"]
