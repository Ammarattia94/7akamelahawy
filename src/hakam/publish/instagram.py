"""Publishes Reels to an Instagram Business/Creator account through the official Graph API.

Flow: create a REELS container from a public MP4 URL (GitHub Pages) -> wait while Instagram
downloads and processes the video (status_code FINISHED, usually 30-120 s) -> publish.

Works with both token types:
  * Facebook Login tokens (Page linked to the IG account)  -> graph.facebook.com
  * Instagram Login tokens (start with "IG")                -> graph.instagram.com
"""
from __future__ import annotations

import logging
import time

import httpx

log = logging.getLogger(__name__)


class InstagramError(RuntimeError):
    pass


class Instagram:
    def __init__(self, ig_user_id: str, access_token: str, api_version: str = "", host: str = "",
                 poll_interval: float = 10.0, poll_timeout: float = 900.0, client: httpx.Client | None = None):
        host = host or ("graph.instagram.com" if access_token.startswith("IG") else "graph.facebook.com")
        version = f"/{api_version.strip('/')}" if api_version else ""
        self.base = f"https://{host}{version}"
        self.user = ig_user_id
        self.token = access_token
        self.poll_interval = poll_interval
        self.poll_timeout = poll_timeout
        self.http = client or httpx.Client(timeout=120.0)

    def _call(self, method: str, path: str, **params) -> dict:
        params["access_token"] = self.token
        if method == "GET":
            resp = self.http.get(f"{self.base}/{path}", params=params)
        else:
            resp = self.http.post(f"{self.base}/{path}", data=params)
        try:
            body = resp.json()
        except ValueError:
            body = {}
        if resp.status_code >= 400 or "error" in body:
            err = body.get("error", {})
            raise InstagramError(f"{method} {path} -> {resp.status_code}: {err.get('message') or resp.text[:300]}")
        return body

    def wait_ready(self, container_id: str) -> None:
        deadline = time.monotonic() + self.poll_timeout
        while True:
            info = self._call("GET", container_id, fields="status_code,status")
            status = info.get("status_code")
            if status in ("FINISHED", "PUBLISHED"):
                return
            if status in ("ERROR", "EXPIRED"):
                raise InstagramError(f"container {container_id} status {status}: {info.get('status', '')}")
            if time.monotonic() > deadline:
                raise InstagramError(f"container {container_id} not ready after {self.poll_timeout}s ({status})")
            time.sleep(self.poll_interval)

    def post_reel(self, video_url: str, caption: str, cover_url: str = "", share_to_feed: bool = True) -> str:
        import agency_gate
        caption = agency_gate.normalize(caption)
        params = dict(media_type="REELS", video_url=video_url, caption=caption,
                      share_to_feed="true" if share_to_feed else "false")
        if cover_url:
            params["cover_url"] = cover_url
        cid = self._call("POST", f"{self.user}/media", **params)["id"]
        self.wait_ready(cid)
        media_id = self._call("POST", f"{self.user}/media_publish", creation_id=cid)["id"]
        log.info("published reel %s", media_id)
        return media_id

    def permalink(self, media_id: str) -> str:
        try:
            return self._call("GET", media_id, fields="permalink").get("permalink", "")
        except InstagramError:
            return ""

    def check(self) -> dict:
        return self._call("GET", self.user, fields="id,username")
