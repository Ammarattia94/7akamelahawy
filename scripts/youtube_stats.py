"""Channel numbers for the Agents Dashboard: subscribers, views, videos, and each playlist's size.
Writes state/youtube.json. Needs the 'youtube' sign-in (scripts/youtube_login.py); with the older
upload-only login it writes what is missing instead, so the dashboard can say so.

    python scripts/youtube_stats.py
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from hakam.publish.youtube import YouTube  # noqa: E402

OUT = ROOT / "state" / "youtube.json"


def main() -> int:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    yt = YouTube(os.environ["YT_CLIENT_ID"], os.environ["YT_CLIENT_SECRET"], os.environ["YT_REFRESH_TOKEN"])
    try:
        r = yt.http.get("https://www.googleapis.com/youtube/v3/channels", params={"part": "statistics,snippet", "mine": "true"},
                        headers=yt._auth())
        r.raise_for_status()
        ch = r.json()["items"][0]
        st = ch["statistics"]
        pls, page = [], None
        while True:
            q = {"part": "snippet,contentDetails", "mine": "true", "maxResults": 50, **({"pageToken": page} if page else {})}
            r = yt.http.get("https://www.googleapis.com/youtube/v3/playlists", params=q, headers=yt._auth())
            r.raise_for_status()
            b = r.json()
            pls += [{"title": p["snippet"]["title"], "videos": p["contentDetails"]["itemCount"], "id": p["id"]} for p in b.get("items", [])]
            page = b.get("nextPageToken")
            if not page:
                break
        out = {"updated": now, "channel": ch["snippet"]["title"],
               "subscribers": None if st.get("hiddenSubscriberCount") else int(st.get("subscriberCount", 0)),
               "views": int(st.get("viewCount", 0)), "videos": int(st.get("videoCount", 0)), "playlists": pls}
    except Exception as exc:  # noqa: BLE001 - e.g. the upload-only login (403 insufficient scopes)
        out = {**old, "updated": now, "error": "needs the new YouTube sign-in (scripts/youtube_login.py)"
               if "403" in str(exc) or "insufficient" in str(exc).lower() else str(exc)[:200]}
    else:
        out.pop("error", None)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "playlists"}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
