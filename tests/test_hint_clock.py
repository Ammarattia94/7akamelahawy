import pytest
from hakam.cafe_check import check_bonus
from hakam.render.topic_menu import FRAMES, SETTLED_FRAME, HINT_SECONDS, player_hints


def test_clock():
    assert player_hints("خمّن اللاعب")
    assert player_hints("خمّن النادي")
    assert not player_hints("مين الغريب؟")
    assert HINT_SECONDS == (5, 5, 10)
    assert FRAMES - SETTLED_FRAME == 60


def test_impossible_clues():
    check_bonus([["bonus", "who|first/second|answer|why"]])
    for clues in ("first/first", "answer/second"):
        with pytest.raises(ValueError):
            check_bonus([["bonus", f"who|{clues}|answer|why"]])


def test_publishing_manager_rejects_stale_and_missing_templates():
    from hakam.publishing_manager import template_id, verify_release
    for part in ("Short-4", "Full"):
        item = {"part": part, "assets": {}}
        with pytest.raises(ValueError, match="HOLD"):
            verify_release(item)
        item["assets"]["template_id"] = "old"
        with pytest.raises(ValueError, match="HOLD"):
            verify_release(item)
        item["assets"]["template_id"] = template_id(part)
        verify_release(item)
