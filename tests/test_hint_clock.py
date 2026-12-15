import pytest
from hakam.cafe_check import check_bonus
from hakam.render.topic_menu import FRAMES, SETTLED_FRAME, HINT_SECONDS, player_hints


def test_clock():
    assert player_hints("خمّن اللاعب")
    assert not player_hints("خمّن النادي")
    assert HINT_SECONDS == (5, 5, 10)
    assert FRAMES - SETTLED_FRAME == 60


def test_impossible_clues():
    check_bonus([["bonus", "who|first/second|answer|why"]])
    for clues in ("first/first", "answer/second"):
        with pytest.raises(ValueError):
            check_bonus([["bonus", f"who|{clues}|answer|why"]])
