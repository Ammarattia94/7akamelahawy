import json
from datetime import datetime, timezone

from hakam.publish.priority import weekly_pending


def test_friday_waits_for_both_current_week_ids(tmp_path):
    state = tmp_path / "weekly.json"
    friday = datetime(2026, 12, 17, 22, tzinfo=timezone.utc)  # Cairo midnight
    assert weekly_pending(friday, state)
    state.write_text("{")
    assert weekly_pending(friday, state)
    for first, second in (("toon", "hakam"), ("hakam", "toon")):
        records = {first: {"2026-12-18": {"youtube": "first"}},
                   second: {"2026-12-11": {"youtube": "old"}}}
        state.write_text(json.dumps(records))
        assert weekly_pending(friday, state)
        records[second]["2026-12-18"] = {"youtube": "second"}
        state.write_text(json.dumps(records))
        assert not weekly_pending(friday, state)


def test_hold_ends_at_cairo_midnight(tmp_path):
    assert not weekly_pending(datetime(2026, 12, 18, 22, tzinfo=timezone.utc), tmp_path / "missing")
