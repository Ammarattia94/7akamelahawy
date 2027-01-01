from datetime import date
from pathlib import Path
from unittest.mock import Mock
import json
import sys

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import daily_schedule as schedule


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(schedule.post_toon, "TOON", tmp_path)
    monkeypatch.setattr(schedule, "ROOT", tmp_path)
    (tmp_path / "state").mkdir()
    (tmp_path / "state/posted.json").write_text('{"posts":[]}')
    (tmp_path / "config.yaml").write_text(json.dumps({
        "lineup": {"time": "18:00", "legends": [{"slug": s, "name": s} for s in ("A","B","C")]},
        "schedule": {"slots": ["13:00"], "games": {"13:00": "full"}}
    }))
    return tmp_path


def test_lineup_order_skip_unready_and_posted(store, monkeypatch):
    (store / "state/posted.json").write_text('{"posts":[{"id":"A","at":"2026-12-15T16:00:00Z"}]}')
    check = Mock(side_effect=[None, True])
    monkeypatch.setattr(schedule.post_toon, "ready", check)
    assert list(schedule.toons(date(2026,12,16)))[0].title == "C"
    assert [call.args[1] for call in check.call_args_list] == ["B", "C"]


def test_already_published_cairo_day(store):
    (store / "state/posted.json").write_text('{"posts":[{"id":"A","title":"A","youtube":"x","at":"2026-12-15T22:05:00Z"}]}')
    assert list(schedule.toons(date(2026,12,16)))[0].status == "On YouTube"


def test_missing_release_and_weekly_cairo_times(store, monkeypatch):
    monkeypatch.setattr(schedule.post_toon, "ready", lambda *_: None)
    for day, time in [(date(2026,12,18), "19:30"), (date(2026,7,17), "20:30")]:
        rows = [*schedule.hakam(day), *schedule.toons(day)]
        assert [r.status for r in rows] == ["Missing", "Missing", "Conditional"]
        assert rows[-1].time == time


def test_telegram_requires_confirmation(store, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "test")
    response = Mock(return_value=httpx.Response(200, json={"ok": False}))
    monkeypatch.setattr(schedule.httpx, "post", response)
    with pytest.raises(SystemExit):
        schedule.send(store / "config.yaml", date(2026,12,16))
    assert response.call_count == 1


def test_media_grid_shows_both_covers_and_handles_missing_one(store):
    from PIL import Image
    tall, wide = store / "film.jpg", store / "quiz.jpg"
    Image.new("RGB", (720,1280), "red").save(tall)
    Image.new("RGB", (1280,720), "blue").save(wide)
    rows = [schedule.Row("13:00", "Hakam", "Video", "تحدي الكورة", cover=wide),
            schedule.Row("18:00", "Toons", "Short", "Film", cover=tall),
            schedule.Row("19:00", "Hakam", "Short", "No release", "Missing")]
    schedule.draw_plan(date(2026,12,16), rows, store / "grid.png")
    with Image.open(store / "grid.png") as grid:
        assert grid.getpixel((370,438))[2] > 240
        assert grid.getpixel((878,521))[0] > 240


def test_hakam_january_private_reserves_are_omitted():
    for day, active in [(1, ["10:00", "12:00", "13:00", "15:00", "19:00"]),
                        (2, ["10:00", "13:00", "15:00", "19:00"])]:
        rows = list(schedule.hakam(date(2027, 1, day)))
        assert [r.time for r in rows] == active
        assert all("Instagram" not in r.status for r in rows)
