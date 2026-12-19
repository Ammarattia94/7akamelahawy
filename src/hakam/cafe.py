"""One dated café package per Cairo day. Missing packages never select legacy games."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import logging
import os
import shutil

from .config import ROOT
from . import state as st


def select(slot, state, root=ROOT):
    if not slot:
        return None
    folder = root / "cafe" / slot.date().isoformat()
    path = folder / "release.json"
    if not path.is_file():
        return None
    release = json.loads(path.read_text(encoding="utf-8"))
    part = release["slots"].get(slot.strftime("%H:%M"))
    if not part:
        return None
    entry = release["items"][part]
    key = "cafe-" + release["episode"] + "-" + part
    if any(p["id"] == key or p.get("video_hash") == entry["mp4"] for p in state["posts"]):
        return None
    return dict(id=key, game="cafe", part=part, day=folder.name,
                name_en=entry["title"], name_ar=entry["title"], caption=entry["caption"],
                difficulty="", photo_verified=True, video_hash=entry["mp4"],
                video=f"reels/{key}.mp4", cover=f"reels/{key}.jpg", assets=entry)


def stage(m, site, root=ROOT):
    folder = root / "cafe" / m["day"]
    for ext, field in [("mp4", "video"), ("jpg", "cover")]:
        src = folder / (m["part"] + "." + ext)
        if hashlib.sha256(src.read_bytes()).hexdigest() != m["assets"][ext]:
            raise ValueError(f"Changed café asset {src.name}")
        dest = site / m[field]
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
    (site / "index.html").write_text("<!doctype html><title>Hakam</title>")


def publish_full(m, site, state):
    from .advance_gate import lookup, receipt
    booked = lookup(m)
    if booked:
        link = "https://www.youtube.com/watch?v=" + booked["video"]
        state["posts"].append({**st.post_entry(m), **receipt(booked), "at": datetime.now(timezone.utc).isoformat(),
                               "platform": "youtube", "permalink": link, "media_id": ""})
        st.save(state)
        print(link)
        return 0
    from .publish.youtube import YouTube
    yt = YouTube(os.environ["YT_CLIENT_ID"], os.environ["YT_CLIENT_SECRET"], os.environ["YT_REFRESH_TOKEN"])
    # Reserve before the network call. A lost response must never cause a second upload.
    row = {**st.post_entry(m), "at": datetime.now(timezone.utc).isoformat(),
           "platform": "youtube", "unconfirmed": True, "permalink": "", "media_id": ""}
    state["posts"].append(row)
    st.save(state)
    vid = yt.upload_short(site / m["video"], m["name_ar"], m["caption"], ["حكم القهاوي","كورة","football quiz"])
    row.update(youtube=vid, permalink="https://www.youtube.com/watch?v=" + vid)
    row.pop("unconfirmed")
    st.save(state)
    try:
        yt.set_thumbnail(vid, (site / m["cover"]).read_bytes())
        row["yt_cover"] = True
        st.save(state)
    except Exception:
        logging.exception("Thumbnail failed for %s", vid)
    print(row["permalink"])
    return 0
