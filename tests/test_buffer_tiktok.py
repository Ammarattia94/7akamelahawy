import sys
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import buffer_tiktok as b


def test_no_backfill_or_duplicates():
    quiz = dict(id="quiz",part="Short-4",game="cafe",media_id="123")
    film = dict(id="film",kind="film",media_id="12")
    assert b.new_post([quiz],[quiz],"hakam") is None
    assert b.new_post([], [dict(quiz,part="Full")],"hakam") is None
    assert b.new_post([], [dict(quiz,unconfirmed=True)],"hakam") is None
    assert b.new_post([], [quiz,film],"hakam")==quiz
    assert b.new_post([], [quiz,film],"toon")==film


def test_buffer_submission(monkeypatch):
    api=Mock(side_effect=[{"account":{"organizations":[{"id":"org"}]}},
        {"channels":[dict(name="@toonammar", id="tt",service="tiktok",isQueuePaused=False)]},
        {"createPost":{"post":{"id":"simulated","status":"sending"}}}])
    monkeypatch.setattr(b,"graphql",api)
    monkeypatch.setattr(b,"request",Mock(return_value={"type":"video","status":"ready","id":"media"}))
    assert b.deliver(b"mock","اختبار",4967)["id"]=="simulated"
    query=api.call_args.args[0]
    assert "shareNow" in query and "thumbnailOffset:4967" in query and 'channelId:"tt"' in query


def test_toon_frame_must_match_the_approved_cut(tmp_path):
    import json
    import hashlib
    import pytest

    path = tmp_path / "social.json"
    video = b"film including the painted intro"
    data = {"video_sha256": hashlib.sha256(video).hexdigest(), "duration_ms": 50000,
            "video_cover_timestamp_ms": 21150}
    path.write_text(json.dumps(data))
    assert b.toon_offset(tmp_path, video) == 21150
    with pytest.raises(ValueError, match="different film"):
        b.toon_offset(tmp_path, b"replacement")
    for ms in (0, -1, 50000, 100000, None):
        path.write_text(json.dumps(dict(data, video_cover_timestamp_ms=ms)))
        with pytest.raises(ValueError):
            b.toon_offset(tmp_path, video)


def test_no_silent_first_frame(tmp_path):
    import pytest

    (tmp_path / "youtube.json").write_text("{}")
    with pytest.raises(ValueError, match="Missing"):
        b.toon_offset(tmp_path, b"film")
    (tmp_path / "youtube.json").write_text('{"cover_t": 4.967}')
    assert b.toon_offset(tmp_path, b"film") == 4967
    with pytest.raises(ValueError, match="cover time"):
        b.deliver(b"film", "Test", None)
