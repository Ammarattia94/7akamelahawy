"""Regression checks for both live morning slots, without network calls."""
import json
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from hakam import career_slot as releases
from hakam.__main__ import career_slot, is_due
from hakam.config import ROOT, load_config
from hakam.state import post_entry

CAIRO = ZoneInfo("Africa/Cairo")


def at(hour):
    return datetime(2026, 12, 19, hour, tzinfo=CAIRO)


def test_only_new_renderer_and_five_unchanged_cafe_slots():
    cfg = load_config()
    assert [h for h in range(24) if career_slot(cfg,at(h))] == [10,12]
    assert "who" not in cfg["schedule"]["games"].values()
    morning = {"posts":[]}
    for hour in [10,12]:
        assert is_due(morning,cfg,at(hour))
        assert not is_due(morning,cfg,at(hour).replace(minute=30))
        morning["posts"].append({"at":at(hour).replace(minute=21).isoformat(),
                                 "career_slot":at(hour).isoformat()})
        assert not is_due(morning,cfg,at(hour).replace(minute=22))
    assert is_due(morning,cfg,at(13))


def test_block_permanent_ids_older_group_names_and_cafe_mentions(tmp_path):
    folder = tmp_path/"cafe"/"2026-12-01"
    folder.mkdir(parents=True)
    (folder/"quiz.txt").write_text("ماتا سجل في النهائي|صح/غلط|صح|سجل في الدقيقة الأخيرة",encoding="utf8")
    (folder/"release.json").write_text(json.dumps({"items":{"Short-1":{
        "revised_question":"معاه دي ماريا في الفريق"}}}),encoding="utf8")
    history={"done_before":[123],"posts":[
        {"tm_id":331726,"id":"tm331726","name":"Tammy Abraham"},
        {"game":"duel","players":[258889,346890],"at":"2026-01-01T10:00:00+00:00"},
        {"id":"tm555","unconfirmed":True}]}
    ids,names=releases.used(history,tmp_path)
    assert {123,331726,258889,346890,555} <= ids
    assert {"ماتا","ديماريا","tammyabraham"} <= names
    assert "كيتا" not in set(releases.mentions("باكيتا صنع الهدف"))


def test_review_binding_and_slot_recheck(tmp_path):
    history={"posts":[]}
    # Test manifest binding with a fixture, never approve a historical production cut.
    base=tmp_path/"morning"
    base.mkdir()
    player=json.loads((ROOT/"morning"/"players.json").read_bytes())[0]
    (base/"players.json").write_text(json.dumps([player]))
    d=base/f"tm{player['tm_id']}"
    d.mkdir()
    (d/"short.mp4").write_bytes(b"fixture video")
    (d/"cover.jpg").write_bytes(b"fixture cover")
    review=dict(identity=releases.identity(player),template_id=releases.template_id(),
        format="first-frame-v1",video_cover_timestamp_ms=1600,caption="guess the player",
        mp4=releases.digest(d/"short.mp4"),jpg=releases.digest(d/"cover.jpg"))
    (d/"review.json").write_text(json.dumps(review))
    folder, player = releases.pick(history,tmp_path)
    m=releases.build(folder,player,at(10),tmp_path)
    assert releases.verify(m,folder,player,at(10),tmp_path)
    assert not releases.verify(m,folder,player,at(12),tmp_path)
    assert m["assets"]["video_cover_timestamp_ms"]==1600
    assert m["assets"]["mp4"]==m["video_hash"] and m["assets"]["jpg"]==m["cover_hash"]
    assert m["source"].startswith("morning/")
    assert player["name_ar"] not in m["caption"]
    for field in ["video","cover"]:
        path=tmp_path/m[field]
        original=path.read_bytes()
        path.write_bytes(b"changed")
        with pytest.raises(ValueError):
            releases.verify(m,folder,player,at(10),tmp_path)
        path.write_bytes(original)
    for row in [post_entry(m),{"players":[player["tm_id"]]}, {"name":player["name_en"]}]:
        result=releases.pick({"posts":[row]},tmp_path)
        assert not result or result[1]["tm_id"]!=player["tm_id"]


def test_no_unreviewed_or_legacy_fallback(tmp_path):
    base=tmp_path/"morning"
    base.mkdir()
    rows=json.loads((ROOT/"morning"/"players.json").read_text(encoding="utf8"))
    first=rows[0]
    (base/"players.json").write_text(json.dumps([first]))
    player=base/f"tm{first['tm_id']}"
    player.mkdir()
    assert not releases.pick({"posts":[]},tmp_path)
    (player/"review.json").write_text(json.dumps(dict(template_id="retired",
        identity=releases.identity(first),video_cover_timestamp_ms=4967,mp4="abc")))
    assert not releases.pick({"posts":[]},tmp_path)
