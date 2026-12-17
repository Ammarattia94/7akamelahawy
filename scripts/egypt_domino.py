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
for path, digest in [(video,"6ae06eff5189fd284729b7e53dd97f585a5f2ce5bdc97e667d164a60cd7ba1e6"),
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
elif env["GITHUB_EVENT_NAME"] == "workflow_dispatch":
    yt = YouTube(env["YT_CLIENT_ID"],env["YT_CLIENT_SECRET"],env["YT_REFRESH_TOKEN"])
    headers = yt._auth()
    def get(endpoint, **params):
        r=yt.http.get("https://www.googleapis.com/youtube/v3/"+endpoint,params=params,headers=headers)
        r.raise_for_status()
        return r.json()["items"]
    channel=get("channels",**{"part":"snippet,contentDetails","mine":"true"})[0]
    print("Channel",channel["snippet"]["title"],flush=True)
    if channel["id"]!="UCXu26K2glngpy6YsAj8m18g" or time.time()>=due.timestamp():
        raise RuntimeError("Check channel or time")
    playlist=channel["contentDetails"]["relatedPlaylists"]["uploads"]
    recent=get("playlistItems",part="snippet",playlistId=playlist,maxResults=50)
    if any(title in x["snippet"]["title"] for x in recent):
        raise RuntimeError("Potential duplicate")
    status={"privacyStatus":"private","publishAt":"2026-12-17T12:00:00Z","selfDeclaredMadeForKids":False}
    snippet={"title":title,"description":caption,"defaultLanguage":"ar","categoryId":"17"}
    r=yt.http.post(UPLOAD_URL,params={"part":"snippet,status","uploadType":"resumable"},
        headers={**headers,"X-Upload-Content-Type":"video/mp4","X-Upload-Content-Length":str(video.stat().st_size)},
        json={"snippet":snippet,"status":status})
    r.raise_for_status()
    r=yt.http.put(r.headers["location"],headers={**headers,"Content-Type":"video/mp4"},content=video.read_bytes())
    r.raise_for_status()
    vid=r.json()["id"]
    print("YouTube ID",vid,flush=True)
    for _ in range(45):
        items=get("videos",part="status,processingDetails,contentDetails",id=vid)
        if not items:
            time.sleep(5)
            continue
        item=items[0]
        st=item["status"]
        print(st.get("publishAt"),st["privacyStatus"],st["uploadStatus"],flush=True)
        live = st["privacyStatus"]=="public" and time.time()>=due.timestamp()
        if not live and (st["privacyStatus"]!="private" or datetime.fromisoformat(st["publishAt"])!=due):
            raise RuntimeError("Schedule mismatch")
        print("Definition",item["contentDetails"]["definition"],flush=True)
        if st["uploadStatus"]=="processed" and item["contentDetails"]["definition"]=="hd":
            break
        time.sleep(5)
    else:
        raise RuntimeError("Processing pending")
