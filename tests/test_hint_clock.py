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
        if part!="Full":
            with pytest.raises(ValueError, match="HOLD"):
                verify_release(item)
            item["assets"].update(format="first-frame-v1",video_cover_timestamp_ms=1600)
        verify_release(item)


def test_reject_giveaway_hints():
    from hakam.cafe_check import check_hints
    for first in ("لوني أزرق ولقبي الثعالب", "ملعبي هايبري", "لعبت في برشلونة وريال مدريد"):
        assert check_hints(first + "|تاني/تالت|ليستر سيتي|سبب")
    for first in ("ليستر سيتي", "تاني"):
        with pytest.raises(ValueError):
            check_hints(first + "|تاني/تالت|ليستر سيتي|سبب")
    check_hints("خسرت نهائي الكأس|وصلت لربع النهائي/فزت بعدها|ليستر سيتي|سبب")
