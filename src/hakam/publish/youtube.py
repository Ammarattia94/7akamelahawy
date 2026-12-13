"""Uploads a reel to YouTube as a Short through the official YouTube Data API v3.

A vertical video under 3 minutes is filed as a Short by YouTube itself. Login is OAuth: a refresh
token made once by scripts/youtube_login.py and stored as a GitHub secret (YT_REFRESH_TOKEN, with
YT_CLIENT_ID and YT_CLIENT_SECRET). Scope: "youtube" since 12 Dec 2026 (upload + playlists; the older
upload-only login still uploads, it just cannot file the video in the playlist).
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

import httpx

log = logging.getLogger(__name__)

TOKEN_URL = "https://oauth2.googleapis.com/token"
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
PLAYLISTS_URL = "https://www.googleapis.com/youtube/v3/playlists"
ITEMS_URL = "https://www.googleapis.com/youtube/v3/playlistItems"
CHANNELS_URL = "https://www.googleapis.com/youtube/v3/channels"
SPORTS = "17"


class YouTubeError(RuntimeError):
    pass


class YouTube:
    def __init__(self, client_id: str, client_secret: str, refresh_token: str, client: httpx.Client | None = None):
        self.client_id, self.client_secret, self.refresh_token = client_id, client_secret, refresh_token
        self.http = client or httpx.Client(timeout=300.0)

    def _access_token(self) -> str:
        r = self.http.post(TOKEN_URL, data={"client_id": self.client_id, "client_secret": self.client_secret,
                                            "refresh_token": self.refresh_token, "grant_type": "refresh_token"})
        if r.status_code != 200:
            # invalid_grant = the login was revoked or expired: run scripts/youtube_login.py again
            raise YouTubeError(f"YouTube login failed ({r.status_code}): {r.text[:300]}")
        return r.json()["access_token"]

    def upload_short(self, video: Path, title: str, description: str, tags: list[str] | None = None,
                     lang: str = "ar") -> str:
        """Resumable upload (two requests: open a session, then send the bytes). Returns the video id."""
        import agency_gate
        title = agency_gate.normalize(title)[:100]
        if not title: raise agency_gate.Hold("Missing YouTube title")
        description = agency_gate.approve("youtube", description[:4900], [Path(video)], title)
        token = self._access_token()
        size = video.stat().st_size
        meta = {
            "snippet": {"title": title[:100], "description": description[:4900], "tags": (tags or [])[:15],
                        "categoryId": SPORTS, "defaultLanguage": lang, "defaultAudioLanguage": lang},
            "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False, "embeddable": True},
        }
        r = self.http.post(UPLOAD_URL, params={"uploadType": "resumable", "part": "snippet,status"},
                           headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8",
                                    "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)},
                           content=json.dumps(meta, ensure_ascii=False).encode("utf-8"))
        if r.status_code != 200 or "location" not in r.headers:
            raise YouTubeError(f"YouTube refused the upload ({r.status_code}): {r.text[:400]}")
        def chunks():                                   # streamed: the Friday long videos are a few GB
            with open(video, "rb") as fh:
                while block := fh.read(8 << 20):
                    yield block

        r = self.http.put(r.headers["location"], headers={"Authorization": f"Bearer {token}", "Content-Type": "video/mp4",
                                                          "Content-Length": str(size)},
                          content=chunks(), timeout=httpx.Timeout(600.0))
        if r.status_code not in (200, 201):
            raise YouTubeError(f"YouTube upload failed ({r.status_code}): {r.text[:400]}")
        body = r.json()
        vid = body["id"]
        privacy = body.get("status", {}).get("privacyStatus")
        if privacy and privacy != "public":
            log.warning("YouTube kept video %s %s (not public)", vid, privacy)
        return vid

    def set_thumbnail(self, video_id: str, jpeg: bytes) -> None:
        """Custom thumbnail (allowed with the upload-only login; the channel must be phone-verified)."""
        r = self.http.post("https://www.googleapis.com/upload/youtube/v3/thumbnails/set", params={"videoId": video_id},
                           headers={**self._auth(), "Content-Type": "image/jpeg"}, content=jpeg)
        if r.status_code not in (200, 201):
            raise YouTubeError(f"YouTube thumbnail ({r.status_code}): {r.text[:300]}")

    def _auth(self) -> dict:
        if not getattr(self, "_tok", None):
            self._tok = self._access_token()
        return {"Authorization": f"Bearer {self._tok}"}

    def channel_title(self) -> str:
        r = self.http.get(CHANNELS_URL, params={"part": "snippet", "mine": "true"}, headers=self._auth())
        if r.status_code != 200:
            raise YouTubeError(f"YouTube channel ({r.status_code}): {r.text[:300]}")
        items = r.json().get("items") or [{}]
        return items[0].get("snippet", {}).get("title", "")

    def playlist(self, title: str, description: str = "") -> str:
        """The id of the channel's playlist with this title; made (public) if it is not there yet."""
        page = None
        while True:
            q = {"part": "snippet", "mine": "true", "maxResults": 50, **({"pageToken": page} if page else {})}
            r = self.http.get(PLAYLISTS_URL, params=q, headers=self._auth())
            if r.status_code != 200:
                raise YouTubeError(f"YouTube playlists ({r.status_code}): {r.text[:300]}")
            body = r.json()
            for it in body.get("items", []):
                if it["snippet"]["title"].strip() == title.strip():
                    return it["id"]
            page = body.get("nextPageToken")
            if not page:
                break
        r = self.http.post(PLAYLISTS_URL, params={"part": "snippet,status"}, headers=self._auth(),
                           json={"snippet": {"title": title, "description": description},
                                 "status": {"privacyStatus": "public"}})
        if r.status_code not in (200, 201):
            raise YouTubeError(f"YouTube could not make the playlist ({r.status_code}): {r.text[:300]}")
        log.info("made YouTube playlist %s", title)
        return r.json()["id"]

    def add_to_playlist(self, video_id: str, playlist_id: str) -> None:
        """Files a video in a playlist; a video that is in it already (filed by hand, say) is left alone."""
        page = ""
        while True:
            have = self.http.get(ITEMS_URL, params={"part": "contentDetails", "playlistId": playlist_id, "maxResults": 50,
                                                    **({"pageToken": page} if page else {})}, headers=self._auth())
            if have.status_code != 200:
                break
            data = have.json()
            if any(i["contentDetails"]["videoId"] == video_id for i in data.get("items", [])):
                return
            page = data.get("nextPageToken", "")
            if not page:
                break
        r = self.http.post(ITEMS_URL, params={"part": "snippet"}, headers=self._auth(),
                           json={"snippet": {"playlistId": playlist_id,
                                             "resourceId": {"kind": "youtube#video", "videoId": video_id}}})
        if r.status_code not in (200, 201):
            raise YouTubeError(f"YouTube playlist add ({r.status_code}): {r.text[:300]}")

    def check(self, full: bool = False) -> None:
        """Confirms the login (costs no API quota). full=True also opens an upload session, the exact
        call an upload starts with, and sends no video, so nothing is created; that one is counted
        against the daily upload quota like an upload, so the weekly check does not use it."""
        token = self._access_token()
        if not full:
            return
        meta = {"snippet": {"title": "check", "categoryId": SPORTS}, "status": {"privacyStatus": "private"}}
        r = self.http.post(UPLOAD_URL, params={"uploadType": "resumable", "part": "snippet,status"},
                           headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8",
                                    "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": "1000000"},
                           content=json.dumps(meta).encode())
        if r.status_code != 200 or "location" not in r.headers:
            raise YouTubeError(f"YouTube would refuse an upload ({r.status_code}): {r.text[:400]}")

    @staticmethod
    def link(video_id: str) -> str:
        return f"https://youtube.com/shorts/{video_id}"
