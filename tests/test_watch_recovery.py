import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import post_watchdog as watch
import book_recoveries as book
from hakam import recovery
from hakam.config import load_config
from hakam.__main__ import open_slot, is_due, youtube_upload

CAIRO = ZoneInfo("Africa/Cairo")
NOW = datetime(2026, 12, 18, 19, 1, tzinfo=CAIRO)
EMPTY = {"id": 50321745912, "created_at": "2026-12-18T15:02:00Z", "status": "queued"}


def test_only_ignore_confirmed_empty_queue():
    jobs = Mock(return_value={"total_count": 0, "jobs": []})
    assert not watch.blocking([EMPTY], NOW, jobs)
    jobs.assert_called_once()
    assert watch.blocking([dict(EMPTY, status="in_progress")], NOW, jobs)
    assert watch.blocking([dict(EMPTY, status="pending")], NOW, jobs)
    assert watch.blocking([dict(EMPTY, created_at=(NOW - timedelta(seconds=299)).isoformat())], NOW, jobs)
    jobs.return_value = {"total_count": 1, "jobs": [{"name": "publish"}]}
    assert watch.blocking([EMPTY], NOW, jobs)
    jobs.return_value = {}
    assert watch.blocking([EMPTY], NOW, jobs)
    jobs.side_effect = TimeoutError()
    with pytest.raises(TimeoutError):
        watch.blocking([EMPTY], NOW, jobs)


def test_dispatch_500_does_not_block_later_slots(monkeypatch, tmp_path):
    ledger = tmp_path / "ledger.json"
    start = Mock(side_effect=[RuntimeError("HTTP 500"), "ok"])
    def fetch(path):
        if path.endswith("jobs?per_page=1"):
            return {"total_count": 0, "jobs": []}
        return {"workflow_runs": [EMPTY]}
    monkeypatch.setattr(watch, "gh", lambda *args: '{"posts":[]}')
    at = NOW.replace(hour=17, minute=8)
    with pytest.raises(RuntimeError, match="500"):
        watch.check(at, True, False, ledger, fetch, start)
    assert "waiting" in watch.check(at + timedelta(minutes=2), True, False, ledger, fetch, start)
    assert "dispatched" in watch.check(NOW.replace(minute=6), True, False, ledger, fetch, start)
    assert [c.args[0].hour for c in start.call_args_list] == [17, 19]
    assert "closed" == watch.check(NOW.replace(hour=21, minute=15), True, False, ledger, fetch, start)
    monkeypatch.setattr(watch, "gh", lambda *args: json.dumps({"posts": [{"at": NOW.isoformat()}]}))
    assert "served" in watch.check(NOW.replace(minute=20), True, False, ledger, fetch, start)


def test_late_source_spacing_and_expiry(monkeypatch):
    cfg = load_config()
    hist = {"posts": [{"at": NOW.replace(hour=22, minute=15).isoformat(), "id": "cafe-day-2026-12-18-Short-4"}]}
    for target, _, plan in recovery.windows(cfg):
        assert open_slot(cfg, target) == target
        assert is_due(hist, cfg, target)
        assert not is_due({"posts": [{"at": (target - timedelta(minutes=89)).isoformat(), "id":"unrelated"}]}, cfg, target)
        assert not is_due({"posts": [{"at": (target - timedelta(minutes=5)).isoformat(), "id":plan["after"]}]}, cfg, target)
        item = recovery.release(cfg, target, hist)
        assert item["id"] == "cafe-day-2026-12-18-" + plan["part"]
        assert item["day"] == "2026-12-18"
        hist["posts"].append({"at": (target + timedelta(minutes=4)).isoformat(), "id": item["id"]})
        assert not recovery.release(cfg, target, hist)
        assert open_slot(cfg, target + timedelta(minutes=61)) != target
        assert open_slot(cfg, target + timedelta(days=1)) != target + timedelta(days=1)
    monkeypatch.setenv("HAKAM_EXPECTED_SLOT", "2026-12-18T17:00")
    assert open_slot(cfg, NOW) is None


def test_staging_cannot_release_early(monkeypatch):
    cfg = load_config()
    target, _, plan = next(recovery.windows(cfg))
    before = target - timedelta(minutes=4)
    assert recovery.staging_time(cfg, before, None) == before
    assert recovery.staging_time(cfg, before, plan["at"]) == target
    monkeypatch.setenv("HAKAM_EXPECTED_SLOT", plan["at"])
    assert open_slot(cfg, before) is None
    assert not is_due({"posts":[]}, cfg, before)
    assert open_slot(cfg, target) == target


def test_no_repeat_youtube_without_receipt(tmp_path, monkeypatch):
    monkeypatch.setenv("YT_REFRESH_TOKEN", "test")
    monkeypatch.setattr("hakam.__main__.ROOT", tmp_path)
    yt = Mock()
    monkeypatch.setattr("hakam.publish.youtube.YouTube", yt)
    cfg = load_config()
    target = next(recovery.windows(cfg))[0]
    item = recovery.release(cfg, target, {"posts": []})
    path = tmp_path / "video.mp4"
    path.write_bytes(b"test")
    history = {"posts": [{}]}
    assert "No second upload" in youtube_upload(item, path, "", history)
    yt.assert_not_called()
    row = dict(at=target.isoformat(), video="booked", uploaded=NOW.isoformat(), sha256=item["video_hash"])
    (tmp_path / "state").mkdir()
    (tmp_path / "state" / "advance.json").write_text(json.dumps({item["id"]: row}))
    monkeypatch.setattr("hakam.__main__.st.save", Mock())
    assert "booked" in youtube_upload(item, path, "", history)
    assert history["posts"][-1]["youtube"] == "booked"
    yt.assert_not_called()


def test_booking_requires_correct_owner_and_time():
    data = {"status": {"publishAt": NOW.isoformat(), "privacyStatus": "private"},
            "snippet": {"channelId": book.CHANNEL, "title": "title"}}
    book.verify(data, NOW, "title")
    with pytest.raises(ValueError):
        book.verify(data, NOW + timedelta(hours=1), "title")
    data["snippet"]["channelId"] = "other"
    with pytest.raises(ValueError):
        book.verify(data, NOW, "title")


def test_receipt_check_never_uploads(monkeypatch):
    import check_receipts as verify
    for name in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"):
        monkeypatch.setenv(name, "test")
    yt = Mock()
    monkeypatch.setattr(verify, "YouTube", Mock(return_value=yt))
    yt.http.get.return_value.raise_for_status.return_value.json.return_value = {
        "items": [{"id": "video", "snippet": {"channelId": book.CHANNEL}, "status": {"privacyStatus": "public"}}]}
    row = dict(youtube="video", platform="youtube")
    assert verify.confirm(row) == []
    assert verify.confirm(dict(row, youtube="wrong")) == ["YouTube"]
    yt.upload_short.assert_not_called()


def test_hakam_only_youtube_no_replays(monkeypatch):
    import buffer_tiktok
    import buffer_reconcile
    with pytest.raises(ValueError, match="YouTube only"):
        buffer_tiktok.forward("hakam")
    monkeypatch.setenv("SEND", "true")
    with pytest.raises(SystemExit, match="YouTube only"):
        buffer_reconcile.main()
    for day, expected in ((1, [13]), (2, [13, 15, 19])):
        # The January morning Short is served by the separate advance scheduler.
        hours = (10, 12, 13, 15, 17, 19, 22)
        assert [h for h in hours if is_due({"posts": []}, load_config(),
                datetime(2027, 1, day, h, tzinfo=CAIRO))] == expected


@pytest.mark.parametrize("lost_response", [False, True])
def test_direct_short_reserves_before_upload(tmp_path, monkeypatch, lost_response):
    from hakam import __main__ as bot
    from types import SimpleNamespace
    from copy import deepcopy
    history = {"posts": []}
    snapshots = []
    m = dict(id="fresh", game="cafe", part="Short-1", video_hash="abc", video="short.mp4",
             name_ar="Quiz", name_en="Quiz", caption="game", day="2027-02-01")
    (tmp_path / m["video"]).write_bytes(b"mock")
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(m))
    args = SimpleNamespace(manifest=path, site=tmp_path)
    for key in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"):
        monkeypatch.setenv(key, "test")
    monkeypatch.delenv("IG_ACCESS_TOKEN", raising=False)
    monkeypatch.setattr(bot.st, "load", lambda: history)
    monkeypatch.setattr(bot.st, "save", lambda s: snapshots.append(deepcopy(s["posts"][-1])))
    monkeypatch.setattr(bot, "open_slot", lambda *a: datetime(2027, 2, 1, 15, tzinfo=CAIRO))
    monkeypatch.setattr(bot, "is_due", lambda *a: True)
    monkeypatch.setattr(bot.recovery, "release", lambda *a: m)
    monkeypatch.setattr("hakam.publishing_manager.verify_release", Mock())
    yt = Mock()
    monkeypatch.setattr("hakam.publish.youtube.YouTube", Mock(return_value=yt))
    if lost_response:
        yt.upload_short.side_effect = TimeoutError("lost response")
        with pytest.raises(RuntimeError, match="lost response"):
            bot.cmd_publish(args)
        assert snapshots[-1]["unconfirmed"] and "youtube" not in snapshots[-1]
    else:
        yt.upload_short.return_value = "only-youtube"
        assert bot.cmd_publish(args) == 0
        assert snapshots[-1]["permalink"] == "https://youtube.com/shorts/only-youtube"
        assert "unconfirmed" not in snapshots[-1]
    assert snapshots[0]["unconfirmed"] and snapshots[0]["platform"] == "youtube"
    assert not snapshots[-1]["media_id"]
    bot.cmd_publish(args)
    yt.upload_short.assert_called_once()


def test_hakam_workflow_uses_only_youtube():
    root = Path(__file__).resolve().parents[1]
    workflow = (root / ".github/workflows/post.yml").read_text(encoding="utf8")
    assert "python -m hakam publish" in workflow
    for forbidden in ("secrets.IG_", "buffer_tiktok.py", "BUFFER_API_KEY", "deploy-pages@"):
        assert forbidden not in workflow
    assert "before-youtube.json" in workflow
    for name in ("check_receipts.py", "save_receipt.py"):
        assert "before-youtube.json" in (root / "scripts" / name).read_text(encoding="utf8")
