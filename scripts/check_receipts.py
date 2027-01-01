"""Report incomplete destinations to the owner. Never initiate or retry an upload."""
import json
import os
from pathlib import Path

from hakam import state, notify
from hakam.publish.youtube import YouTube


def confirm(row):
    missing = []
    try:
        yt = YouTube(os.environ["YT_CLIENT_ID"], os.environ["YT_CLIENT_SECRET"], os.environ["YT_REFRESH_TOKEN"])
        response = yt.http.get("https://www.googleapis.com/youtube/v3/videos", headers=yt._auth(),
                               params={"part": "status,snippet", "id": row["youtube"]}, timeout=15)
        video, = response.raise_for_status().json()["items"]
        if (video["id"] != row["youtube"] or video["status"]["privacyStatus"] != "public"
                or video["snippet"]["channelId"] != "UCXu26K2glngpy6YsAj8m18g"):
            missing.append("YouTube")
    except Exception:
        missing.append("YouTube")
    return missing


if __name__ == "__main__":
    previous = json.loads((Path(os.environ["RUNNER_TEMP"]) / "before-youtube.json").read_bytes())
    existing = {r["id"] for r in previous["posts"]}
    for row in state.load()["posts"]:
        if row["id"] in existing:
            continue
        missing = confirm(row)
        if missing:
            message = ("Hakam " + row["id"] + " • public delivery unconfirmed on " + ", ".join(missing)
                       + ". Verify the existing IDs before retrying any destination.")
            print("::warning::" + message)
            notify.send_text(message)
        else:
            print("Verified public receipts:", row["id"])
