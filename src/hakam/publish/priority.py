"""Reserve Friday uploads until both weekly jobs have recorded a YouTube ID."""
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo


def weekly_pending(now=None, state=Path("state/weekly.json")):
    cairo = ZoneInfo("Africa/Cairo")
    today = (now or datetime.now(cairo)).astimezone(cairo).date()
    if today.weekday() != 4:
        return False
    try:
        data = json.loads(state.read_text(encoding="utf-8"))
        for kind in ("hakam", "toon"):
            video = data[kind][today.isoformat()]["youtube"]
            if not isinstance(video, str) or not video.strip():
                return True
    except (OSError, ValueError, KeyError, TypeError):
        return True
    return False
