from types import SimpleNamespace

import pytest
from PIL import ImageChops

from hakam.render import menu, pieces
from hakam.render.club import ClubReel
from hakam.render.duel import DuelReel
from hakam.render.goal import GoalReel
from hakam.render.odd import OddReel
from hakam.render.truefalse import TrueFalseReel
from hakam.render.video import FPS, BaseReel, Reel

REELS = [Reel, DuelReel, OddReel, ClubReel, TrueFalseReel, GoalReel]


@pytest.mark.parametrize("cls", REELS)
def test_last_frame_shows_selected_title_and_loop(cls):
    reel = cls.__new__(cls)
    reel.episode_id = "episode-14"
    reel.tl = SimpleNamespace(LOGO_END=1.0, READY_END=2.0)
    keys = list(BaseReel.GAMES)
    assert set(keys) == {c.GAME for c in REELS}
    j = keys.index(reel.GAME)
    assert reel.cues[-1] == (30, j)
    selected = reel.intro(42 / FPS).convert("RGB")
    # Only the chosen row has yellow chalk on the baseline.
    for i in range(len(keys)):
        y = menu.row(i)
        strip = selected.crop((280, y + 32, 829, y + 65))
        assert (any(c == pieces.YELLOW for _, c in strip.getcolors(strip.width * strip.height))) == (
            i == j
        )
    final = reel.intro(reel.tl.READY_END - 1 / FPS).convert("RGB")
    expected = pieces.header(reel.GAME, reel.GAMES[reel.GAME], "").convert("RGB")
    assert ImageChops.difference(final, expected).getbbox() is None


@pytest.mark.parametrize("key", list(BaseReel.GAMES))
def test_menu_routes_are_stable_and_visit_all_games(key):
    keys = tuple(BaseReel.GAMES)
    starts = set()
    for episode in range(64):
        cues = menu.route(keys, key, episode)
        assert cues == menu.route(keys, key, episode)
        assert set(i for _, i in cues) == set(range(len(keys)))
        assert all(a < b for (a, _), (b, _) in zip(cues, cues[1:]))
        assert keys[cues[-1][1]] == key
        starts.add(cues[0][1])
    assert len(starts) == len(keys)
