"""Exercise the new production gate without network or upload credentials."""

import json

import pytest

from hakam import publishing_manager as manager
from hakam.config import ROOT


def test_reservation_is_specific_to_file_and_time(tmp_path, monkeypatch):
    item = dict(template_id=manager.PREVIOUS_SHORT, mp4="first")
    key = "cafe-day-2027-01-03-Short-1"
    slot = "2027-01-03T15:00:00+02:00"
    record = dict(video="old-video", sha256="first", verified=True, at=slot, batch="jan-2027")
    (tmp_path / "state").mkdir()
    (tmp_path / "state/advance.json").write_text(json.dumps({key: record}))
    monkeypatch.setattr(manager, "ROOT", tmp_path)
    assert manager.existing_booking(key, item, slot, manager.PREVIOUS_SHORT)
    assert not manager.existing_booking(key + "2", item, slot, manager.PREVIOUS_SHORT)
    assert not manager.existing_booking(key, item, slot.replace("15:", "17:"), manager.PREVIOUS_SHORT)
    assert not manager.existing_booking(key, dict(item, mp4="changed"), slot, manager.PREVIOUS_SHORT)


def test_new_day_rejects_old_menu():
    item = dict(template_id=manager.PREVIOUS_SHORT, mp4="archived-file")
    with pytest.raises(ValueError, match="HOLD"):
        manager.verify_release(dict(part="Short-1", day="2027-01-08", assets=item))


def test_cast_and_no_spoilers():
    from hakam.render import first_frame as art

    blocks = [
        x.splitlines()
        for x in (ROOT / "cafe/2027-01-01/quiz.txt").read_text(encoding="utf-8-sig").strip().split("\n\n")
    ]
    odd = art.question(blocks, 0, 0)
    assert odd["d"] == 15 and len(odd["photos"]) == 4
    assert odd["photos"][odd["options"].index(odd["answer"])] == "isco"
    with pytest.raises(ValueError):
        art.question(
            blocks, 0, 0, dict(portraits=["Isco", "Karim Benzema", "Gareth Bale", "Cristiano Ronaldo"])
        )
    salah = art.question(blocks, 2, 0)
    assert salah["photos"] == ["mohamed-salah"] and salah["options"] == ["صح", "غلط"]
    assert "creativecommons.org" in art.note(salah["photos"])
    clue = art.question(blocks, 1, 0)
    assert clue["photos"] == ["patrik-schick"] and clue["d"] == 20
    hidden = dict(clue, photos=[])
    for tick in (0, 149, 150, 299, 300, 599):
        assert art.frame(clue, tick).tobytes() == art.frame(hidden, tick).tobytes()
    assert art.frame(clue, 600).tobytes() != art.frame(hidden, 600).tobytes()
    assert art.cover(clue).tobytes() == art.cover(hidden).tobytes()
    assert art.frame(odd, 0).size == (1080, 1920)
    assert art.frame(odd, 0).tobytes() != art.frame(dict(odd, photos=[]), 0).tobytes()


def test_prebooked_episode_scope(tmp_path, monkeypatch):
    (tmp_path / "state").mkdir()
    monkeypatch.setattr(manager, "ROOT", tmp_path)
    for day in ["2027-01-08", "2027-01-09"]:
        key = f"cafe-day-{day}-Full"
        item = dict(template_id=manager.PREVIOUS_FULL, mp4="booked")
        m = dict(id=key, day=day, part="Full", assets=item)
        record = dict(video="id", sha256="booked", verified=True, batch="jan-2027",
                      at=day + "T13:00:00+02:00")
        (tmp_path / "state/advance.json").write_text(json.dumps({key: record}))
        monkeypatch.setattr(manager, "template_id", lambda _: "current")
        if day == "2027-01-08":
            manager.verify_release(m)
            item["mp4"] = "replacement"
        with pytest.raises(ValueError, match="HOLD"):
            manager.verify_release(m)
