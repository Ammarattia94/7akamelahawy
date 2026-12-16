"""Check the artwork actually selected by the public Toons Shorts grid."""
import hashlib
import io
import json
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit

import httpx
from PIL import Image, ImageChops, ImageStat

GRID = "https://www.youtube.com/@ToonsAmmar/shorts"


def grid_sources(page):
    """Read only Shorts tile images. Ignore regular thumbnails and autoplay frames."""
    tiles = {}
    for tag in re.finditer(r'"shortsLockupViewModel"\s*:\s*', page):
        try:
            tile, _ = json.JSONDecoder().raw_decode(page, tag.end())
            vid = tile["entityId"].removeprefix("shorts-shelf-item-")
            if not re.fullmatch(r"[A-Za-z0-9_-]{11}", vid):
                continue
            sources = tile["thumbnailViewModel"]["thumbnailViewModel"]["image"]["sources"]
            for source in sorted(sources, key=lambda s: s.get("width", 0), reverse=True):
                url = urlsplit(source["url"])
                if (url.scheme == "https" and url.netloc == "i.ytimg.com"
                        and url.path.startswith((f"/vi/{vid}/", f"/vi_webp/{vid}/"))
                        and source["height"] > source["width"]):
                    tiles[vid] = source["url"]
                    break
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    return tiles


def matches(art, tile):
    """Require a match both across the full portrait and in the three-line title band."""
    def sample(data):
        with Image.open(io.BytesIO(data)) as im:
            if abs(im.width / im.height - 9/16) > .015:
                raise ValueError("Grid image is not a portrait")
            return im.convert("RGB").resize((72, 128), Image.Resampling.LANCZOS)
    diff = ImageChops.difference(sample(art), sample(tile))
    return (max(ImageStat.Stat(diff).mean) < 7 and
            max(ImageStat.Stat(diff.crop((7, 71, 65, 98))).mean) < 8)


def public_tile(vid):
    with httpx.Client(timeout=12, follow_redirects=False,
                      headers={"Cache-Control":"no-cache", "Accept-Language":"en-US,en;q=0.8"}) as http:
        page = http.get(GRID).raise_for_status()
        url = grid_sources(page.text).get(vid)
        if not url:
            raise LookupError("Short absent from public grid")
        return http.get(url).raise_for_status().content


def check_cover(post, art, send, now=None):
    """Only an observed match completes a cover. Retry a mismatched new upload once."""
    now = now or datetime.now(timezone.utc)
    vid = post["youtube"]
    digest = hashlib.sha256(art).hexdigest()
    sent = post.get("yt_thumbnail_sent_at")
    if sent:
        if post.get("yt_thumbnail_sha256") != digest or post.get("yt_thumbnail_id") != vid:
            return "pending review because the artwork or video ID changed"
        age = (now - datetime.fromisoformat(sent)).total_seconds()
        try:
            matched = matches(art, public_tile(vid))
        except (httpx.HTTPError, LookupError, ValueError, OSError, Image.DecompressionBombError):
            return "pending because the public grid could not be verified"
        if matched:
            post["yt_cover"] = True
            post["yt_grid_verified_at"] = now.isoformat(timespec="seconds")
            return "verified on the public Shorts grid"
        if age < 600 or age > 86400 or post.get("yt_thumbnail_retry_at"):
            return "pending because the public grid shows a different frame"
    send(vid, art)
    post["yt_cover"] = False
    post.pop("yt_grid_verified_at", None)
    stamp = now.isoformat(timespec="seconds")
    if sent:
        post["yt_thumbnail_retry_at"] = stamp
        return "resubmitted once after a grid mismatch, verification pending"
    post.update(yt_thumbnail_sent_at=stamp, yt_thumbnail_sha256=digest, yt_thumbnail_id=vid)
    return "submitted, verification pending on the public Shorts grid"
