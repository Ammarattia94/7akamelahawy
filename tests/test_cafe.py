from datetime import datetime
from zoneinfo import ZoneInfo
from unittest.mock import Mock


from hakam import cafe, state
from hakam.config import load_config
from hakam.__main__ import open_slot, is_due, youtube_upload

def at(hour,day=15):
    return datetime(2026,12,day,hour,0,tzinfo=ZoneInfo("Africa/Cairo"))

def test_cafe_day(tmp_path):
    cfg=load_config()
    history={"posts":[dict(at=at(10).isoformat(),id="tm462250")]}
    assert open_slot(cfg,at(10)) == at(10)
    assert not is_due(history,cfg,at(10))
    assert is_due(history,cfg,at(12))
    assert not is_due(history,cfg,at(12).replace(minute=30))
    history["posts"].append(dict(at=at(12).replace(minute=25).isoformat(),id="tm-test",career_slot=at(12).isoformat()))
    for hour,part in zip((13,15,17,19,22),("Full","Short-1","Short-2","Short-3","Short-4")):
        assert is_due(history,cfg,at(hour))
        slot=open_slot(cfg,at(hour))
        item=cafe.select(slot,history)
        assert item["part"]==part
        cafe.stage(item,tmp_path)
        assert (tmp_path/item["video"]).stat().st_size>200000
        history["posts"].append(dict(state.post_entry(item),at=at(hour).isoformat()))
        assert cafe.select(slot,history) is None
        assert not is_due(history,cfg,at(hour))
    assert cafe.select(at(13,16),history,tmp_path) is None

def test_long_once(tmp_path,monkeypatch):
    history={"posts":[]}
    item=cafe.select(at(13),history)
    cafe.stage(item,tmp_path)
    client=Mock()
    client.upload_short.return_value="video"
    monkeypatch.setattr("hakam.publish.youtube.YouTube",Mock(return_value=client))
    for k in ("YT_CLIENT_ID","YT_CLIENT_SECRET","YT_REFRESH_TOKEN"):
        monkeypatch.setenv(k,"test")
    monkeypatch.setattr(state,"save",lambda s: None)
    cafe.publish_full(item,tmp_path,history)
    assert history["posts"][0]["youtube"]=="video"
    assert cafe.select(at(13),history) is None
    client.upload_short.assert_called_once()
    client.playlist.assert_not_called()
    client.add_to_playlist.assert_not_called()

def test_launch_cap(tmp_path,monkeypatch):
    class Time(datetime):
        @classmethod
        def now(cls,tz=None):
            return at(22)
    monkeypatch.setattr("hakam.__main__.datetime",Time)
    monkeypatch.setattr(state,"save",lambda s:None)
    client=Mock()
    client.upload_short.return_value="new"
    monkeypatch.setattr("hakam.publish.youtube.YouTube",Mock(return_value=client))
    for k in ("YT_CLIENT_ID","YT_CLIENT_SECRET","YT_REFRESH_TOKEN"):
        monkeypatch.setenv(k,"test")
    history={"posts":[dict(id=str(i),at=at(h).isoformat(),youtube=str(i),part="Full" if h==13 else "other") for i,h in enumerate((10,13,15,17,19))]}
    m=cafe.select(at(22),history)
    cafe.stage(m,tmp_path)
    history["posts"].append(dict(state.post_entry(m),at=at(22).isoformat()))
    youtube_upload(m,tmp_path/m["video"],"",history)
    assert history["posts"][-1]["youtube"]=="new"
    client.upload_short.assert_called_once()
    client.playlist.assert_not_called()
    client.add_to_playlist.assert_not_called()
