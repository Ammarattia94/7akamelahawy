"""One approved Hakam race. No quiz or club queue access."""
import hashlib
import os
import time
from datetime import datetime, timezone
from pathlib import Path
import httpx
from hakam.publish.instagram import Instagram
from hakam.publish.youtube import YouTube, UPLOAD_URL

env = os.environ
due = datetime(2026, 12, 17, 12, tzinfo=timezone.utc)
folder = Path("races/2026-12-18")
title = "سباق هدافي مصر"
caption = "أبرز هدافي منتخب مصر من ١٩٢٠ لحد نوفمبر ٢٠٢٦ حسب الأهداف الموثقة المتاحة. بعض سجلات البدايات غير مكتملة. #حكم_القهاوي #منتخب_مصر"
video = folder / "egypt.mp4"
cover = folder / "egypt.jpg"
for path, digest in [(video,"17b9901c55d78f8f1ed838c01446013fd85e5c1ac002056effd9f4bf9ee64e99"),
                     (cover,"b2c8bd2934b95313fe7c3501aa75bc446a573e747792a316646c9265686c74b1")]:
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise RuntimeError("Unapproved race asset")

ig = Instagram(env["IG_USER_ID"],env["IG_ACCESS_TOKEN"],env.get("IG_API_VERSION",""))
if ig.check()["username"].lower() != "7akamelahawy":
    raise RuntimeError("Wrong Instagram")
root = "https://raw.githubusercontent.com/" + env["GITHUB_REPOSITORY"] + "/" + env["GITHUB_SHA"] + "/"
for path in (video, cover):
    if httpx.get(root+path.as_posix(),timeout=60).content != path.read_bytes():
        raise RuntimeError("Remote asset mismatch")
print("Instagram verified @7akamelahawy",flush=True)
if env["PLATFORM"] == "instagram":
    remaining = due.timestamp()-time.time()
    if not -1800 < remaining < 3600:
        raise SystemExit()
    time.sleep(max(0,remaining-150))
    def duplicate():
        items = ig._call("GET",ig.user+"/media",fields="caption",limit=50)["data"]
        return any(title in item.get("caption","") for item in items)
    if duplicate():
        raise SystemExit()
    cid = ig._call("POST",ig.user+"/media",media_type="REELS",video_url=root+video.as_posix(),
                   caption=title+"\n"+caption,cover_url=root+cover.as_posix(),share_to_feed="true")["id"]
    ig.wait_ready(cid)
    time.sleep(max(0,due.timestamp()-time.time()))
    if not duplicate() and time.time()<due.timestamp()+1800:
        print("Instagram ID",ig._call("POST",ig.user+"/media_publish",creation_id=cid)["id"])
elif env["PLATFORM"] == "youtube":
    yt = YouTube(env["YT_CLIENT_ID"],env["YT_CLIENT_SECRET"],env["YT_REFRESH_TOKEN"])
    headers = yt._auth()
    def get(endpoint, **params):
        r=yt.http.get("https://www.googleapis.com/youtube/v3/"+endpoint,params=params,headers=headers)
        r.raise_for_status()
        return r.json()["items"]
    channel=get("channels",**{"part":"snippet,contentDetails","mine":"true"})[0]
    print("Channel",channel["snippet"]["title"],flush=True)
    if channel["id"] != "UCXu26K2glngpy6YsAj8m18g" or time.time()>=due.timestamp():
        raise RuntimeError("Check channel or time")
    vid="ZvErlO9_U74"
    item=get("videos",part="snippet,status",id=vid)[0]
    status=item["status"]
    if (item["snippet"]["channelId"]!=channel["id"] or item["snippet"]["title"]!=title
        or status["privacyStatus"]!="private" or status.get("publishAt") not in
        ("2026-12-18T12:00:00Z","2026-12-17T12:00:00Z")):
        raise RuntimeError("Unexpected video or schedule")
    print("Before",status["publishAt"],flush=True)
    if datetime.fromisoformat(status["publishAt"])==due:
        print("Verified today",vid,flush=True)
        raise SystemExit()
    status["publishAt"]="2026-12-17T12:00:00Z"
    payload={k:status[k] for k in ("privacyStatus","publishAt","license","embeddable","publicStatsViewable","selfDeclaredMadeForKids") if k in status}
    r=yt.http.put("https://www.googleapis.com/youtube/v3/videos",params={"part":"status"},
                  headers=headers,json={"id":vid,"status":payload})
    if r.status_code!=200:
        print(r.json()["error"]["message"])
        r.raise_for_status()
    print("YouTube ID",vid,r.json()["status"].get("publishAt"),flush=True)
    for _ in range(24):
        item=get("videos",part="status,processingDetails",id=vid)[0]
        st=item["status"]
        print(st.get("publishAt"),st["privacyStatus"],st["uploadStatus"],flush=True)
        if st["privacyStatus"]!="private" or datetime.fromisoformat(st["publishAt"])!=due:
            time.sleep(5)
            continue
        if st["uploadStatus"]=="processed":
            break
        time.sleep(5)
    else:
        raise RuntimeError("Processing pending")
