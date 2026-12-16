"""The Friday long videos: their dates, Arabic counts and YouTube chapters."""
import sys
from datetime import datetime, timezone
from pathlib import Path

from hakam.weekly.cut import Cut
from hakam.weekly.quiz import questions_ar

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import weekly  # noqa: E402


def test_week_key_is_this_or_the_coming_friday():
    assert weekly.week(datetime(2026, 12, 18, 17, 30, tzinfo=timezone.utc))[1] == "2026-12-18"   # Friday
    assert weekly.week(datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc))[1] == "2026-12-18"    # Sunday
    assert weekly.week(datetime(2026, 12, 18, 23, 30, tzinfo=timezone.utc))[1] == "2026-12-25"   # Saturday in Cairo


def test_arabic_counts_and_dates():
    assert questions_ar(1) == "سؤال واحد"
    assert questions_ar(2) == "سؤالين"
    assert questions_ar(7) == "٧ أسئلة"
    assert questions_ar(35) == "٣٥ سؤال"


def test_chapters_only_when_youtube_shows_them(tmp_path):
    from PIL import Image
    c = Cut(tmp_path, Image.new("RGB", (8, 8)))
    c.parts = [(tmp_path / "a", 12.0, "Intro"), (tmp_path / "b", 80.0, "Garrincha"), (tmp_path / "c", 60.0, "Pelé")]
    assert c.chapters("") == "0:00 Intro\n0:12 Garrincha\n1:32 Pelé"
    c.parts = [(tmp_path / "a", 12.0, "Intro"), (tmp_path / "b", 80.0, "Garrincha")]
    assert c.chapters("") == ""                       # YouTube needs three or more
    c.parts = [(tmp_path / "a", 5.0, "Intro"), (tmp_path / "b", 8.0, "Short"), (tmp_path / "c", 60.0, "Long")]
    assert c.chapters("") == ""                       # each at least 10 seconds


def test_weekly_upload_only_sets_thumbnail(monkeypatch):
    from unittest.mock import Mock, call
    import upload_toon

    save = Mock()
    monkeypatch.setattr(weekly, "save_state", save)
    for key in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"):
        monkeypatch.setenv(key, "test")
    for kind in ("hakam", "toon"):
        client = Mock()
        client.upload_short.return_value = "new-video"
        monkeypatch.setattr(weekly, "YouTube", Mock(return_value=client))
        monkeypatch.setattr(upload_toon, "login", Mock(return_value=client))
        assert weekly.post(kind, Path("film.mp4"), b"jpg", "title", "desc", [], "en", "key", []) == "new-video"
        assert client.mock_calls == [
            call.upload_short(Path("film.mp4"), "title", "desc", [], lang="en"),
            call.set_thumbnail("new-video", b"jpg"),
        ]
    assert save.call_count == 2
