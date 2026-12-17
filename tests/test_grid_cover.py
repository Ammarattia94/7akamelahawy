from PIL import ImageChops, ImageStat
import pytest

from hakam.render.grid_cover import grid_cover
from hakam.render.topic_menu import social_cover


@pytest.mark.parametrize("hints", [False, True])
def test_short_cover_inside_centered_grid(hints):
    args = ("دوري أبطال أوروبا", "مين ما واجهش الريال في نهائي من ٢٠١٤ لـ٢٠١٨؟", hints)
    im = grid_cover(*args)
    assert im.size == (720, 1280)
    # No change to the Arabic question, timer or lettering.
    assert not ImageChops.difference(im.crop((0, 341, 720, 939)),
                                     social_cover(*args).crop((0, 329, 720, 927))).getbbox()
    # Detect the long horizontal brass rails independently of the frame template.
    rows = [y for y in range(1280) if ImageStat.Stat(im.crop((70, y, 650, y+1))).mean[0] > 95]
    top, bottom = min(rows), max(rows)
    assert 280 < top < 330 and 950 < bottom < 1000
    assert abs((top + bottom) / 2 - 640) <= 4

@pytest.mark.parametrize("team", ["مصر", "الأهلي", "الزمالك"])
def test_race_grid_frame(team):
    from hakam.render.race_cover import race_cover
    im = race_cover(team, 1920, 2026)
    rails = [y for y in range(im.height)
             if ImageStat.Stat(im.crop((70,y,650,y+1))).mean[0] > 95]
    assert min(rails) > 280 and max(rails) < 1000
    assert abs((min(rails)+max(rails))/2 - 640) <= 4
