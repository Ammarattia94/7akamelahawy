"""Offline tests for scripts/publish_guard.py: the bot's real publish code runs against a pretend Instagram.

Nothing here reaches the internet: every request the bot makes is answered by `Instagram` below.
Run:  python -m pytest -q scripts
"""
from __future__ import annotations

import json

import httpx
import pytest

import publish_guard as guard


class Instagram:
    """A pretend Graph API (and a pretend GitHub Pages for the picture links). `fail` names the call that goes
    wrong and how; "publish#2" means the second publish call."""

    def __init__(self, fail: dict | None = None):
        self.fail = fail or {}
        self.calls: list[str] = []
        self.seen: dict[str, int] = {}
        self.n = 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if "graph." not in request.url.host:
            ok = request.method == "HEAD" and request.url.host == "example.github.io"
            return httpx.Response(200, headers={"content-type": "image/jpeg"}) if ok else httpx.Response(404)
        path = request.url.path.rsplit("/", 1)[-1]
        form = dict(httpx.QueryParams(request.content.decode())) if request.method == "POST" else {}
        if request.method == "POST" and path == "media":
            name = "create_story" if form.get("media_type") == "STORIES" else "create"
        elif request.method == "POST" and path == "media_publish":
            name = "publish_story" if form["creation_id"].startswith("story") else "publish"
        elif "permalink" in str(request.url):
            name = "permalink"
        else:
            name = "status"
        self.calls.append(name)
        self.seen[name] = self.seen.get(name, 0) + 1
        how = self.fail.get(f"{name}#{self.seen[name]}") or self.fail.get(name)
        if how == "timeout":
            raise httpx.ReadTimeout("The read operation timed out", request=request)
        if how == "status_error":
            return httpx.Response(200, json={"status_code": "ERROR"})
        if isinstance(how, tuple):
            return httpx.Response(how[0], json={"error": {"message": how[2], "code": how[1]}})
        if name in ("create", "create_story"):
            self.n += 1
            return httpx.Response(200, json={"id": f"{'story' if name == 'create_story' else 'box'}{self.n}"})
        if name == "status":
            return httpx.Response(200, json={"status_code": "FINISHED"})
        if name in ("publish", "publish_story"):
            return httpx.Response(200, json={"id": f"media{self.seen[name]}" if name == "publish" else "story-media"})
        return httpx.Response(200, json={"permalink": "https://www.instagram.com/p/abc/"})


# "source" is not a queue folder on purpose: after a post the bot deletes the queue folder it names
REEL = {"id": "tm999001", "tm_id": 999001, "name_en": "Test Player", "name_ar": "لاعب تجربة", "club_en": "Test FC", "difficulty": "easy",
        "photo_verified": True, "clubs": 5, "source": "live", "used_ai": False, "caption": "من اللاعب؟ ⚽", "video": "reels/tm999001.mp4",
        "cover": "reels/tm999001.jpg", "duration": 21.0}


@pytest.fixture
def publish(tmp_path, monkeypatch):
    monkeypatch.setattr("agency_gate.approve", lambda channel,caption,sources: caption)
    """Runs the guard (and with it the bot's publish command). Returns (exit code, verdict, state, pretend Instagram)."""
    from hakam import state as st

    state_path, manifest_path, outputs = tmp_path / "posted.json", tmp_path / "manifest.json", tmp_path / "outputs.txt"
    load, save = st.load, st.save
    monkeypatch.setattr(st, "load", lambda path=state_path: load(path))
    monkeypatch.setattr(st, "save", lambda state, path=state_path: save(state, path))
    monkeypatch.setattr(httpx.Client, "request", httpx.Client.request)   # put back after the guard has wrapped it
    monkeypatch.setenv("IG_USER_ID", "1784")
    monkeypatch.setenv("IG_ACCESS_TOKEN", "EAAtest")
    monkeypatch.setenv("GITHUB_OUTPUT", str(outputs))
    for name in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "IG_API_VERSION"):
        monkeypatch.delenv(name, raising=False)
    manifest_path.write_text(json.dumps(REEL, ensure_ascii=False), encoding="utf-8")
    init = httpx.Client.__init__

    def go(fail: dict | None = None):
        instagram = Instagram(fail)
        monkeypatch.setattr(httpx.Client, "__init__", lambda self, *a, **k: init(self, *a, **{**k, "transport": httpx.MockTransport(instagram)}))
        code = guard.main(["--manifest", str(manifest_path), "--base-url", "https://example.github.io/hakam/", "--site", str(tmp_path)])
        verdict = outputs.read_text(encoding="utf-8").strip().splitlines()[-1].removeprefix("verdict=")
        return code, verdict, load(state_path), instagram

    return go


def test_a_normal_reel_is_left_to_the_bot(publish):
    code, verdict, state, ig = publish()
    assert (code, verdict) == (0, "ok")
    assert state["posts"][-1]["tm_id"] == 999001 and state["posts"][-1]["media_id"] == "media1"
    assert ig.calls == ["create", "status", "publish", "permalink"]


def test_expired_token_at_the_first_call_is_safe_to_retry(publish):
    code, verdict, state, ig = publish({"create": (400, 190, "Error validating access token: Session has expired")})
    assert code != 0 and verdict == "safe" and state["posts"] == [] and "publish" not in ig.calls


def test_a_video_that_instagram_cannot_process_is_safe_to_retry(publish):
    code, verdict, state, ig = publish({"status": "status_error"})
    assert code != 0 and verdict == "safe" and state["posts"] == [] and "publish" not in ig.calls


def test_a_timeout_on_the_publish_call_is_recorded_and_a_second_run_does_not_post_again(publish):
    code, verdict, state, _ = publish({"publish": "timeout"})
    assert code != 0 and verdict == "maybe"
    assert state["posts"][-1]["tm_id"] == 999001 and state["posts"][-1]["unconfirmed"] is True
    code, verdict, state, ig = publish()                       # the same reel again, as a retry or a scheduled run would
    assert (code, verdict) == (0, "ok") and ig.calls == []     # the bot sees it in state/posted.json and sends nothing
    assert len(state["posts"]) == 1


def test_a_server_error_on_the_publish_call_is_recorded_and_never_retried(publish):
    code, verdict, state, _ = publish({"publish": (500, 2, "An unexpected error has occurred. Please retry your request later.")})
    assert code != 0 and verdict == "maybe" and len(state["posts"]) == 1


def test_publish_refused_because_the_media_is_not_ready_is_safe_to_retry(publish):
    code, verdict, state, _ = publish({"publish": (400, 9007, "Media ID is not available")})
    assert code != 0 and verdict == "safe" and state["posts"] == []


def test_a_crash_after_the_reel_went_out_is_recorded_as_posted(publish):
    code, verdict, state, ig = publish({"permalink": "timeout"})
    assert code != 0 and verdict == "posted"
    assert state["posts"][-1]["media_id"] == "media1" and "unconfirmed" not in state["posts"][-1]
    assert ig.calls.count("publish") == 1
