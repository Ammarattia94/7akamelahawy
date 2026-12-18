"""Book only explicitly dated café recoveries, with one reservation per approved video."""
from datetime import datetime, timedelta, timezone
import json
import base64
import os
from pathlib import Path
from urllib.error import HTTPError
import time

from agency_gate import normalize
from failure_alert import api
from hakam import recovery, state
from hakam.config import load_config, ROOT
from hakam.cafe import stage
from hakam.publishing_manager import verify_release
from hakam.publish.youtube import YouTube

CHANNEL = "UCXu26K2glngpy6YsAj8m18g"
FILE = "contents/state/advance.json"


def ledger():
    try:
        data = api(FILE + "?ref=main")
    except HTTPError as exc:
        if exc.code == 404:
            return {}, None
        raise
    return json.loads(base64.b64decode(data["content"])), data["sha"]


def record(key, entry, expected):
    data, sha = ledger()
    if data.get(key) != expected:
        raise ValueError("Booking changed during verification")
    data[key] = entry
    encoded = base64.b64encode((json.dumps(data, indent=2) + "\n").encode()).decode()
    api(FILE, {"branch": "main", "message": "Hakam YouTube reservation " + key,
               "content": encoded, **({"sha": sha} if sha else {})}, method="PUT")


def verify(row, target, title):
    status = row["status"]
    if (row["snippet"]["channelId"] != CHANNEL or row["snippet"]["title"] != title
            or status.get("privacyStatus") != "private"
            or not status.get("publishAt") or datetime.fromisoformat(status["publishAt"]) != target
            or status.get("uploadStatus") in ("deleted", "failed", "rejected")):
        raise ValueError("YouTube booking not confirmed, check the existing upload before any retry")


def move_booking(yt, query, cfg, history, video_id):
    data, _ = ledger()
    keys = [key for key, value in data.items() if value.get("video") == video_id]
    if len(keys) != 1:
        raise ValueError("Expected one existing Hakam booking")
    key = keys[0]
    entry = data[key]
    for target, _, _ in recovery.windows(cfg):
        m = recovery.release(cfg, target, history)
        if not m or m["id"] != key:
            continue
        verify_release(m)
        if entry["sha256"] != m["video_hash"] or target <= datetime.now(timezone.utc):
            raise ValueError("Changed cut or time already passed")
        title = normalize(m["name_ar"] + " #shorts")[:100]
        row, = query("videos", part="snippet,status", id=video_id)
        if row["id"] != video_id or row["status"].get("uploadStatus") != "processed":
            raise ValueError("Unexpected video or unfinished processing")
        old = datetime.fromisoformat(entry["at"])
        if datetime.fromisoformat(row["status"]["publishAt"]) != target:
            verify(row, old, title)
            keep = ("embeddable", "publicStatsViewable", "license", "selfDeclaredMadeForKids", "containsSyntheticMedia")
            status = {k: row["status"][k] for k in keep if k in row["status"]}
            status.update(privacyStatus="private", publishAt=target.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
            print("Moving existing video", video_id, "from", old.isoformat(), "to", target.isoformat(), flush=True)
            response = yt.http.put("https://www.googleapis.com/youtube/v3/videos", params={"part":"status"},
                                   headers=yt._auth(), json={"id": video_id, "status": status}, timeout=25)
            if response.status_code != 200:
                print("YouTube response", response.status_code, response.json()["error"].get("message","")[:160])
                response.raise_for_status()
        # The list endpoint can briefly retain the old time after a successful PUT.
        # Poll the same ID without submitting another update.
        for delay in (0, 2, 4, 8, 15, 20):
            time.sleep(delay)
            updated, = query("videos", part="snippet,status", id=video_id)
            if updated["id"] != video_id:
                raise ValueError("Mismatched receipt")
            print("Schedule readback", video_id, updated["status"].get("publishAt"), flush=True)
            if updated["status"].get("publishAt") and datetime.fromisoformat(updated["status"]["publishAt"]) == target:
                break
        verify(updated, target, title)
        if old != target:
            record(key, dict(entry, at=target.isoformat()), entry)
        print("Verified scheduled", key, video_id, target.isoformat())
        return
    raise ValueError("No pending approved release for this booking")


def main():
    cfg, history = load_config(), state.load()
    send = os.getenv("BOOK") == "true"
    yt = YouTube(os.environ["YT_CLIENT_ID"], os.environ["YT_CLIENT_SECRET"], os.environ["YT_REFRESH_TOKEN"])

    def query(path, **params):
        response = yt.http.get("https://www.googleapis.com/youtube/v3/" + path, params=params, headers=yt._auth())
        response.raise_for_status()
        return response.json()["items"]

    channels = query("channels", part="contentDetails", mine="true")
    if [c["id"] for c in channels] != [CHANNEL]:
        raise ValueError("Wrong authenticated Hakam channel")
    if os.getenv("MOVE_VIDEO"):
        return move_booking(yt, query, cfg, history, os.environ["MOVE_VIDEO"])
    uploads = channels[0]["contentDetails"]["relatedPlaylists"]["uploads"]
    recent = query("playlistItems", part="contentDetails", playlistId=uploads, maxResults=50)
    ids = ",".join(r["contentDetails"]["videoId"] for r in recent)
    if not ids:
        raise ValueError("Cannot verify upload history")
    videos = query("videos", part="snippet,status", id=ids)
    if len(videos) != len(recent):
        raise ValueError("Incomplete channel lookup")
    now = datetime.now(timezone.utc)
    cap = cfg["youtube"]["max_per_day"] + cfg["youtube"]["career_extra_shorts"]
    for target, source, _ in recovery.windows(cfg):
        if not now + timedelta(minutes=10) < target < now + timedelta(hours=12):
            continue
        m = recovery.release(cfg, target, history)
        if not m:
            continue
        verify_release(m)
        site = ROOT / "out" / "booking"
        stage(m, site)
        key = m["id"]
        title = normalize(m["name_ar"] + " #shorts")[:100]
        data, _ = ledger()
        existing = data.get(key)
        matches = [v for v in videos if v["snippet"]["title"] == title]
        if existing:
            if (len(matches) != 1 or matches[0]["id"] != existing.get("video")
                    or existing.get("sha256") != m["video_hash"] or existing.get("at") != target.isoformat()):
                raise ValueError("Unconfirmed booking, no repeated upload")
            verify(matches[0], target, title)
            print("Verified existing booking", key, existing["video"], target.isoformat())
            continue
        if matches or any(row.get("sha256") == m["video_hash"] for row in data.values()):
            raise ValueError("An existing upload needs reconciliation")
        day = now.astimezone(target.tzinfo).date()
        def today(stamp):
            return datetime.fromisoformat(stamp).astimezone(target.tzinfo).date() == day
        used = sum(1 for p in history["posts"] if p.get("youtube") and p.get("part") != "Full"
                   and p["id"] not in data and today(p["at"]))
        used += sum(1 for row in data.values() if today(row["uploaded"]))
        if used >= cap:
            raise ValueError("Hakam daily Short upload allowance reached")
        print("Verified missing", key, "target", target.isoformat(), "used", used, "of", cap, flush=True)
        if not send:
            continue
        reservation = dict(sha256=m["video_hash"], at=target.isoformat(), uploaded=now.isoformat())
        record(key, reservation, None)
        vid = yt.upload_short(site / m["video"], title,
                              m["caption"] + "\n\n#shorts #كورة #حكم_القهاوي",
                              ["كورة", "كرة القدم", "football quiz", "shorts"], publish_at=target)
        print("Returned ID", key, vid, flush=True)
        for delay in (2, 5, 10, 20, 30, 40):
            time.sleep(delay)
            rows = query("videos", part="snippet,status", id=vid)
            if rows and rows[0]["status"].get("uploadStatus") == "processed":
                break
        if not rows or rows[0]["status"].get("uploadStatus") != "processed":
            raise ValueError("Processing unconfirmed for " + vid)
        verify(rows[0], target, title)
        entry = dict(reservation, video=vid)
        record(key, entry, reservation)
        yt.set_thumbnail(vid, (site / m["cover"]).read_bytes())
        print("Verified scheduled", key, vid, target.isoformat(), flush=True)


if __name__ == "__main__":
    main()
