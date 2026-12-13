"""Post a Toon Ammar film to TikTok @toonammar with the Content Posting API (Direct Post).

    python scripts/upload_tiktok.py <slug> [path/to/film.mp4]
    python scripts/upload_tiktok.py --connect <code>     (once: trade the login code for the refresh token)

Needs TIKTOK_CLIENT_KEY, TIKTOK_CLIENT_SECRET and TIKTOK_REFRESH_TOKEN. Each run trades the refresh token for a
fresh access token; TikTok may hand back a new refresh token, which is printed as ::add-mask:: and written to
$TIKTOK_REFRESH_OUT (when set) so the workflow can store it.

Until TikTok approves the app (the audit), every post is SELF_ONLY (only the owner sees it). Set TIKTOK_PRIVACY to
PUBLIC_TO_EVERYONE after the audit passes.
"""
from __future__ import annotations

import json
import math
import os
import sys
import tempfile
import time
from pathlib import Path

import httpx

REPO = "Ammarattia94/toonammar"
RAW = f"https://raw.githubusercontent.com/{REPO}/main"
API = "https://open.tiktokapis.com/v2"
CHUNK = 10 * 1024 * 1024          # TikTok: chunks of 5-64 MB, the last one takes the rest


def access_token() -> str:
    r = httpx.post(f"{API}/oauth/token/", timeout=60, data={
        "client_key": os.environ["TIKTOK_CLIENT_KEY"], "client_secret": os.environ["TIKTOK_CLIENT_SECRET"],
        "grant_type": "refresh_token", "refresh_token": os.environ["TIKTOK_REFRESH_TOKEN"]})
    j = r.json()
    if "access_token" not in j:
        raise RuntimeError(f"TikTok login failed: {j.get('error')} {j.get('error_description')}")
    new = j.get("refresh_token")
    if new and new != os.environ["TIKTOK_REFRESH_TOKEN"]:
        print(f"::add-mask::{new}", flush=True)
        if os.environ.get("TIKTOK_REFRESH_OUT"):
            Path(os.environ["TIKTOK_REFRESH_OUT"]).write_text(new, encoding="utf-8")
    return j["access_token"]


def call(tok: str, path: str, body: dict) -> dict:
    r = httpx.post(f"{API}{path}", json=body, timeout=60,
                   headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json; charset=UTF-8"})
    j = r.json()
    if j.get("error", {}).get("code") not in ("ok", None):
        raise RuntimeError(f"TikTok {path}: {j['error'].get('code')} {j['error'].get('message')}")
    return j.get("data", {})


def caption_for(slug: str, http: httpx.Client) -> str:
    """The Instagram caption, cut to TikTok's 2200 characters."""
    return http.get(f"{RAW}/posts/{slug}/instagram.txt").raise_for_status().text.strip()[:2200]


def fetch_film(slug: str, http: httpx.Client) -> Path:
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    gh = {"Authorization": f"Bearer {tok}"} if tok else {}
    rel = http.get(f"https://api.github.com/repos/{REPO}/releases/tags/{slug}", headers=gh).raise_for_status().json()
    asset = next(a for a in rel["assets"] if a["name"].endswith(".mp4"))
    video = Path(tempfile.gettempdir()) / f"tiktok_{asset['name']}"
    with http.stream("GET", asset["browser_download_url"]) as r, open(video, "wb") as f:
        r.raise_for_status()
        for chunk in r.iter_bytes(1 << 20):
            f.write(chunk)
    return video


def post(video: Path, caption: str, cover_ms: int = 0) -> dict:
    """Uploads and publishes; returns {"publish_id", "status", "post_id"?}."""
    tok = access_token()
    info = call(tok, "/post/publish/creator_info/query/", {})
    print(f"Posting to TikTok account: {info.get('creator_nickname')} (@{info.get('creator_username')})", flush=True)
    privacy = os.environ.get("TIKTOK_PRIVACY", "SELF_ONLY")
    if privacy not in info.get("privacy_level_options", []):
        privacy = "SELF_ONLY"
    print(f"Privacy: {privacy}   comments, duet, stitch: allowed", flush=True)
    size = video.stat().st_size
    count = max(1, size // CHUNK)               # the last chunk takes the remainder
    chunk = size if count == 1 else CHUNK
    init = call(tok, "/post/publish/video/init/", {
        "post_info": {"title": caption, "privacy_level": privacy, "disable_duet": False, "disable_comment": False,
                      "disable_stitch": False, "video_cover_timestamp_ms": cover_ms},
        "source_info": {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": chunk, "total_chunk_count": count}})
    pid, url = init["publish_id"], init["upload_url"]
    with open(video, "rb") as f:
        for i in range(count):
            start = i * chunk
            end = size - 1 if i == count - 1 else start + chunk - 1
            f.seek(start)
            data = f.read(end - start + 1)
            for attempt in range(4):
                try:
                    r = httpx.put(url, content=data, timeout=600, headers={
                        "Content-Type": "video/mp4", "Content-Length": str(len(data)),
                        "Content-Range": f"bytes {start}-{end}/{size}"})
                    if r.status_code in (200, 201, 206):
                        break
                    err = f"HTTP {r.status_code} {r.text[:200]}"
                except httpx.HTTPError as exc:
                    err = str(exc)
                time.sleep(5 * (attempt + 1))
            else:
                raise RuntimeError(f"TikTok upload of chunk {i + 1}/{count} failed: {err}")
            print(f"chunk {i + 1}/{count} sent", flush=True)
    status = {}
    for _ in range(60):                         # TikTok processes the video, then publishes it
        time.sleep(10)
        status = call(tok, "/post/publish/status/fetch/", {"publish_id": pid})
        print(f"TikTok status: {status.get('status')}", flush=True)
        if status.get("status") in ("PUBLISH_COMPLETE", "FAILED"):
            break
    if status.get("status") == "FAILED":
        raise RuntimeError(f"TikTok could not publish: {status.get('fail_reason')}")
    ids = status.get("publicaly_available_post_id") or []
    return {"publish_id": pid, "status": status.get("status"), "privacy": privacy,
            **({"post_id": str(ids[0])} if ids else {})}


def connect(code: str) -> None:
    """Trades the code from the callback page for tokens; prints the account and the refresh token to store."""
    j = httpx.post(f"{API}/oauth/token/", timeout=60, data={
        "client_key": os.environ["TIKTOK_CLIENT_KEY"], "client_secret": os.environ["TIKTOK_CLIENT_SECRET"],
        "code": code, "grant_type": "authorization_code",
        "redirect_uri": "https://ammarattia94.github.io/toonammar/tiktok/callback.html"}).json()
    if "access_token" not in j:
        raise RuntimeError(f"TikTok login failed: {j.get('error')} {j.get('error_description')}")
    user = httpx.get(f"{API}/user/info/", params={"fields": "open_id,display_name,avatar_url"}, timeout=60,
                     headers={"Authorization": f"Bearer {j['access_token']}"}).json()["data"]["user"]
    print(f"Connected: {user.get('display_name')}  (scopes: {j.get('scope')})", flush=True)
    if os.environ.get("TIKTOK_REFRESH_OUT"):
        Path(os.environ["TIKTOK_REFRESH_OUT"]).write_text(j["refresh_token"], encoding="utf-8")
        print("Login saved.", flush=True)


def main(slug: str, path: str | None = None) -> dict:
    http = httpx.Client(timeout=600, follow_redirects=True)
    video = Path(path) if path else fetch_film(slug, http)
    try:
        cover_ms = int(float(http.get(f"{RAW}/posts/{slug}/youtube.json").json().get("cover_t", 0)) * 1000)
    except Exception:  # noqa: BLE001
        cover_ms = 0
    res = post(video, caption_for(slug, http), cover_ms)
    print("TIKTOK", json.dumps(res), flush=True)
    return res


if __name__ == "__main__":
    if sys.argv[1] == "--connect":
        sys.exit(connect(sys.argv[2]))
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
