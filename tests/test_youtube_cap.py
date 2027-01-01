from datetime import datetime, timezone
from pathlib import Path

from hakam.__main__ import youtube_upload


def test_fifth_reel_of_the_day_skips_youtube(tmp_path, monkeypatch):
    monkeypatch.setenv("YT_REFRESH_TOKEN", "x")
    video = tmp_path / "r.mp4"
    video.write_bytes(b"0")
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    state = {"posts": [{"at": now, "youtube": f"id{k}"} for k in range(4)] + [{"at": now}]}
    out = youtube_upload({"caption": "c"}, Path(video), "", state)
    assert "Short held" in out and "Instagram" not in out
    assert "youtube" not in state["posts"][-1]
