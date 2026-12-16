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
            ((brand == "hakam" and p.get("game") == "cafe" and p.get("part", "").startswith("Short-"))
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
        if row["id"]!=m["id"] or row["part"]!=m["part"]:
            raise ValueError("Release mismatch")
        item = m["assets"]
        video = (Path("site")/m["video"]).read_bytes()
        if hashlib.sha256(video).hexdigest()!=row["video_hash"] or row["video_hash"]!=item["mp4"]:
            raise ValueError("Video hash mismatch")
        return deliver(video,item.get("tiktok_caption") or item["caption"],item["video_cover_timestamp_ms"])
    slug = row["id"]
    if not re.fullmatch("[A-Za-z0-9_-]+",slug):
        raise ValueError("Unexpected film ID")
    folder = root/"posts"/slug
    caption = read(folder/("tiktok.txt" if (folder/"tiktok.txt").exists() else "instagram.txt")).strip()
    with urlopen("https://api.github.com/repos/Ammarattia94/toonammar/releases/tags/"+slug,timeout=30) as response:
        release = json.load(response)
    asset = next(a for a in release["assets"] if a["name"].endswith(".mp4"))
    if asset["size"] > 100*1024*1024:
        raise ValueError("Large film requires resumable upload")
    with urlopen(asset["browser_download_url"],timeout=90) as response:
        video = response.read(100*1024*1024+1)
    if len(video)!=asset["size"]:
        raise RuntimeError("Incomplete film download")
    return deliver(video,caption,toon_offset(folder,video))


if __name__=="__main__":
    if len(sys.argv)==1:
        connection()
    else:
        forward(sys.argv[1])
