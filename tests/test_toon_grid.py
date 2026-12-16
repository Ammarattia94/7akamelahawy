import io
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import toon_grid as grid

VID = "Wg3r2RfiKwk"
NOW = datetime(2026,12,16,16,9,tzinfo=timezone.utc)


def art(text_band="orange", quality=94):
    img=Image.new("RGB",(405,720),"teal")
    ImageDraw.Draw(img).rectangle((40,415,360,537),fill=text_band)
    data=io.BytesIO()
    img.save(data,"JPEG",quality=quality)
    return data.getvalue()


def test_public_grid_uses_only_the_right_shorts_tile():
    src = f"https://i.ytimg.com/vi/{VID}/hq720_2.jpg?sqp=test"
    def tile(url):
        return {"shortsLockupViewModel":{"entityId":"shorts-shelf-item-"+VID,
            "thumbnailViewModel":{"thumbnailViewModel":{"image":{
                "sources":[{"url":url,"width":405,"height":720}]}}}}}
    page=json.dumps({"ordinary":src.replace("hq720_2","hqdefault"),"other":tile(src.replace(VID,"x"*11))})
    assert grid.grid_sources(page)=={}
    assert grid.grid_sources(page+json.dumps(tile(src)))=={VID:src}


def test_jpeg_tolerance_but_check_text():
    assert grid.matches(art(),art(quality=68))
    assert not grid.matches(art(),art("teal"))


def test_mismatch_can_retry_once_but_must_be_confirmed(monkeypatch):
    post={"youtube":VID}
    send=Mock()
    cover=art()
    monkeypatch.setattr(grid,"public_tile",lambda vid:art("teal"))
    for minutes, count in [(0,1),(2,1),(12,2),(35,2)]:
        grid.check_cover(post,cover,send,NOW+timedelta(minutes=minutes))
        assert not post["yt_cover"]
        assert send.call_count==count
    monkeypatch.setattr(grid,"public_tile",lambda vid:art(quality=72))
    grid.check_cover(post,cover,send,NOW+timedelta(minutes=40))
    assert post["yt_cover"] and post["yt_grid_verified_at"]
    assert send.call_count==2


def test_no_resend_if_grid_missing_or_art_changed(monkeypatch):
    post={"youtube":VID}
    send=Mock()
    grid.check_cover(post,art(),send,NOW)
    monkeypatch.setattr(grid,"public_tile",Mock(side_effect=LookupError()))
    grid.check_cover(post,art(),send,NOW+timedelta(minutes=25))
    grid.check_cover(post,art("white"),send,NOW+timedelta(minutes=30))
    assert not post["yt_cover"]
    send.assert_called_once_with(VID,art())
