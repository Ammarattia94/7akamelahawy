"""Shared TikTok delivery for 7akawy Ammar. Default invocation only checks access."""
import json
import os
import re
from urllib.request import Request, urlopen
from urllib.error import HTTPError


def request(url, data, headers):
    req = Request(url, data=data, headers={**headers, "Authorization": "Bearer " + os.environ["BUFFER_API_KEY"]})
    try:
        with urlopen(req, timeout=90) as response:
            limits = response.headers.get_all("RateLimit", [])
            remaining = [int(n) for policy in limits for n in re.findall(r"\br=(\d+)", policy)]
            if remaining:
                print("Smallest remaining request allowance:", min(remaining))
                if min(remaining) < 5:
                    raise RuntimeError("Low quota. Pause until reset.")
            return json.load(response)
    except HTTPError as exc:
        raise RuntimeError(f"Buffer HTTP {exc.code}") from None


def graphql(query):
    result = request("https://api.buffer.com", json.dumps({"query": query}).encode(),
                     {"Content-Type": "application/json"})
    if result.get("errors"):
        for error in result["errors"]:
            print("Buffer:", error["message"][:180].replace(os.environ["BUFFER_API_KEY"], "[redacted]"))
        raise RuntimeError("Buffer API check failed")
    return result["data"]


def connection():
    orgs = graphql("{ account { organizations { id } } }")["account"]["organizations"]
    if len(orgs) != 1:
        raise RuntimeError("Expected one Buffer organization")
    org = orgs[0]["id"]
    query = """{ channels(input: {organizationId: %s, filter: {isLocked: false}}) {
        id name service externalLink isQueuePaused
    } }""" % json.dumps(org)
    channels = graphql(query)["channels"]
    matches = [c for c in channels if c["service"].lower() == "tiktok" and
               (c["name"].lower().lstrip("@") == "toonammar" or
                (c.get("externalLink") or "").lower().rstrip("/").endswith("/@toonammar"))]
    if len(matches) != 1:
        raise RuntimeError(f"Expected @toonammar, found {len(matches)} matches among {len(channels)} channels")
    if matches[0]["isQueuePaused"]:
        raise RuntimeError("TikTok queue paused")
    print("Verified active TikTok channel @toonammar")
    return org, matches[0]["id"]


import base64
import hashlib
import sys
from pathlib import Path


def new_post(before, after, brand):
    seen = {p["id"] for p in before}
    rows = [p for p in after if p["id"] not in seen and p.get("media_id")
            and not p.get("unconfirmed") and
            ((brand == "hakam" and (p.get("kind") == "short" or p.get("career_slot") or p.get("part", "").startswith(("Short-", "Race-"))))
             or (brand == "toon" and p.get("kind") == "film"))]
    if len(rows) > 1:
        raise RuntimeError("Multiple new posts. Check the queue before sending.")
    return rows[0] if rows else None


def deliver(video, caption, offset):
    if not caption.strip() or len(caption)>2200 or not 0 < len(video) <= 100*1024*1024:
        raise ValueError("Review caption or video size before TikTok delivery")
    if type(offset) is not int or offset <= 0:
        raise ValueError("Invalid cover time")
    org, channel = connection()
    def enc(value):
        return base64.b64encode(value.encode()).decode()
    asset = request("https://uploads.buffer.com/uploads", video, {
        "Tus-Resumable":"1.0.0", "Content-Type":"application/offset+octet-stream",
        "Upload-Length":str(len(video)),
        "Upload-Metadata":f"filename {enc('quiz-or-film.mp4')},organizationId {enc(org)}"})
    if asset.get("status") != "ready" or asset.get("type") != "video":
        raise RuntimeError("Buffer video not ready")
    frame = "metadata:{thumbnailOffset:%d}" % offset
    mutation = """mutation {createPost(input:{
        channelId:%s text:%s schedulingType:automatic mode:shareNow
        assets:[{video:{id:%s %s}}]}) {
        ... on PostActionSuccess {post {id status}}
        ... on MutationError {message}
    }}""" % (json.dumps(channel), json.dumps(caption,ensure_ascii=False),json.dumps(asset["id"]),frame)
    result = graphql(mutation)["createPost"]
    if not result.get("post"):
        raise RuntimeError(str(result.get("message","Review Buffer before retrying"))[:200])
    print("Buffer submission",result["post"]["id"],result["post"]["status"])
    return result["post"]


def read(path):
    return Path(path).read_text(encoding="utf-8-sig")


def toon_offset(folder, video):
    """Select a frame from the exact finished film, including the branded intro."""
    path = folder / "social.json"
    if path.is_file():
        frame = json.loads(read(path))
        if frame["video_sha256"] != hashlib.sha256(video).hexdigest():
            raise ValueError("The selected TikTok frame belongs to a different film")
        ms = frame["video_cover_timestamp_ms"]
        if type(ms) is not int or ms <= 0 or ms >= frame["duration_ms"]:
            raise ValueError("TikTok frame outside the film")
        return ms
    # Legacy releases may explicitly specify seconds on the final timeline.
    metadata = json.loads(read(folder / "youtube.json"))
    if not metadata.get("cover_t") or float(metadata["cover_t"]) <= 0:
        raise ValueError("Missing reviewed TikTok cover frame")
    return round(float(metadata["cover_t"]) * 1000)


def toon_delivery(folder, video):
    """Keep the approved film unchanged. Add the selected cover only to its TikTok copy."""
    offset = toon_offset(folder, video)
    meta = folder / "social.json"
    if not meta.exists():
        return video, offset
    selection = json.loads(read(meta))
    cover = selection.get("tiktok_card")
    if not cover:
        return video, offset
    import subprocess
    import tempfile
    card = folder / "tiktok-card.mp4"
    if hashlib.sha256(card.read_bytes()).hexdigest() != cover["sha256"]:
        raise ValueError("TikTok cover changed after review")
    if hashlib.sha256((folder / "instagram.jpg").read_bytes()).hexdigest() != cover["art_sha256"]:
        raise ValueError("Instagram and TikTok covers differ")
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        (d / "story.mp4").write_bytes(video)
        (d / "card.mp4").write_bytes(card.read_bytes())
        (d / "parts.txt").write_text("file story.mp4\nfile card.mp4\n",encoding="ascii")
        subprocess.run(["ffmpeg","-nostdin","-v","error","-f","concat","-safe","1","-i","parts.txt",
                        "-i","story.mp4","-map","0:v:0","-map","1:a:0","-c","copy","-movflags","+faststart","result.mp4"],
                       check=True,cwd=d,timeout=100)
        def duration(f):
            return round(float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration",
                "-of","csv=p=0",f],cwd=d,timeout=15))*1000)
        old, new = duration("story.mp4"), duration("result.mp4")
        if abs(old-selection["duration_ms"])>50 or not 760<=new-old<=870:
            raise ValueError("Check TikTok end card timing")
        return (d/"result.mp4").read_bytes(),old+400


def check_toon_post(post_id, *, wait=False):
    """Read a specific receipt from @toonammar. Never submit or retry a post."""
    import time
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,64}", post_id):
        raise ValueError("Invalid receipt ID")
    org, channel = connection()
    query = """{posts(first:50,input:{organizationId:%s filter:{channelIds:[%s]}}){
        edges{node{id status externalLink}}}}""" % (json.dumps(org), json.dumps(channel))
    for delay in ([15, 30, 60] if wait else [0]):
        if delay:
            time.sleep(delay)
        for edge in graphql(query)["posts"]["edges"]:
            post = edge["node"]
            if post["id"] != post_id:
                continue
            print("Toons TikTok status", post["status"], flush=True)
            if post["status"] == "sent":
                link = post.get("externalLink") or ""
                if re.fullmatch(r"https://(?:www\.)?tiktok\.com/@toonammar/video/[0-9]+/?",link):
                    print("Toons TikTok link",link)
                return post
            if post["status"] in ("failed", "error"):
                raise RuntimeError("Buffer reported failed delivery")
    raise RuntimeError("TikTok receipt unconfirmed. Check in Buffer before any retry.")


def forward(brand):
    if brand not in ("hakam","toon"):
        raise ValueError("Unknown publisher")
    root = Path("toon" if brand=="toon" else ".")
    before = json.loads(read(Path(os.environ["RUNNER_TEMP"])/"before-tiktok.json"))["posts"]
    row = new_post(before,json.loads(read(root/"state/posted.json"))["posts"],brand)
    if not row:
        print("No new eligible Short or film")
        return
    if brand=="hakam":
        m = json.loads(read("out/manifest.json"))
        if not m.get("assets", {}).get("video_cover_timestamp_ms"):
            raise ValueError("Short delivery incomplete: missing approved TikTok cover timestamp")
        if row["id"]!=m["id"] or row.get("part")!=m.get("part"):
            raise ValueError("Release mismatch")
        item = m["assets"]
        video = (Path("site")/m["video"]).read_bytes()
        if hashlib.sha256(video).hexdigest()!=row["video_hash"] or row["video_hash"]!=item["mp4"]:
            raise ValueError("Video hash mismatch")
        caption = item.get("tiktok_caption") or item["caption"]
        org, channel = connection()
        query = """{posts(first:50,input:{organizationId:%s filter:{channelIds:[%s]}}){
            edges{node{id status text externalLink}}}}""" % (json.dumps(org), json.dumps(channel))
        existing = [e["node"] for e in graphql(query)["posts"]["edges"]
                    if e["node"]["text"].strip() == caption.strip()]
        if len(existing) > 1:
            raise RuntimeError("Multiple matches in Buffer. Do not resend.")
        post = existing[0] if existing else deliver(video,caption,item["video_cover_timestamp_ms"])
        row["buffer_id"] = post["id"]
        def remember():
            path = root/"state/posted.json"
            data = json.loads(read(path))
            found = next(p for p in data["posts"] if p["id"] == row["id"])
            found.update(row)
            path.write_text(json.dumps(data, ensure_ascii=False, indent=1)+"\n",encoding="utf-8")
        remember()
        confirmed = check_toon_post(post["id"], wait=True)
        link = confirmed.get("externalLink") or ""
        if not re.fullmatch(r"https://(?:www\.)?tiktok\.com/@toonammar/video/[0-9]+/?",link):
            raise RuntimeError("Missing public @toonammar link. Check the Buffer receipt before retrying.")
        row["tiktok"] = link
        remember()
        return confirmed
    return send_film(root,row["id"])


def fit_delivery(video,offset):
    if len(video)<=100*1024*1024:
        return video
    import tempfile,subprocess
    with tempfile.TemporaryDirectory() as tmp:
        src=Path(tmp)/"source.mp4"
        dst=Path(tmp)/"delivery.mp4"
        src.write_bytes(video)
        def probe(file):
            meta=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(file)]))
            v=next(x for x in meta["streams"] if x["codec_type"]=="video")
            if not any(x["codec_type"]=="audio" for x in meta["streams"]):
                raise ValueError("Audio missing")
            return float(meta["format"]["duration"]),v["width"],v["height"]
        duration,w,h=probe(src)
        budget=int(92*1024*1024*8/duration)-256000
        if budget<3000000 or not 0<offset<duration*1000:
            raise ValueError("Review TikTok copy quality or cover offset")
        subprocess.run(["ffmpeg","-nostdin","-v","error","-i",str(src),"-c:v","libx264","-preset","veryfast","-crf","18","-maxrate",str(budget),"-bufsize",str(budget),"-c:a","copy","-movflags","+faststart",str(dst)],check=True)
        length,x,y=probe(dst)
        if (x,y)!=(w,h) or abs(length-duration)>.08 or offset>=length*1000 or dst.stat().st_size>100*1024*1024:
            raise ValueError("TikTok copy failed verification")
        return dst.read_bytes()


def send_film(root,slug):
    if not re.fullmatch("[A-Za-z0-9_-]+",slug):
        raise ValueError("Unexpected film ID")
    folder = root/"posts"/slug
    caption = read(folder/("tiktok.txt" if (folder/"tiktok.txt").exists() else "instagram.txt")).strip()
    with urlopen("https://api.github.com/repos/Ammarattia94/toonammar/releases/tags/"+slug,timeout=30) as response:
        release = json.load(response)
    asset = next(a for a in release["assets"] if a["name"].endswith(".mp4"))
    if asset["size"] > 350*1024*1024:
        raise ValueError("Large film requires resumable upload")
    with urlopen(asset["browser_download_url"],timeout=90) as response:
        video = response.read(asset["size"]+1)
    if len(video)!=asset["size"]:
        raise RuntimeError("Incomplete film download")
    video, offset = toon_delivery(folder, video)
    video=fit_delivery(video,offset)
    org,ch=connection()
    query="""{posts(first:50,input:{organizationId:%s filter:{channelIds:[%s]}}){
    edges{node{id status text externalLink}}}}""" % (json.dumps(org),json.dumps(ch))
    for edge in graphql(query)["posts"]["edges"]:
        entry=edge["node"]
        if " ".join(entry["text"].split())==" ".join(caption.split()):
            print("Existing delivery",entry["id"],entry["status"])
            return check_toon_post(entry["id"])
    posted = deliver(video,caption,offset)
    return check_toon_post(posted["id"], wait=True)


if __name__=="__main__":
    if len(sys.argv)==1:
        receipt = os.environ.get("TOON_RECEIPT", "").strip()
        if receipt:
            check_toon_post(receipt)
        else:
            connection()
    else:
        forward(sys.argv[1])
