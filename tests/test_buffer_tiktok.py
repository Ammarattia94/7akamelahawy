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
