"""Upload a Toon Ammar film to the dedicated Toons Ammar channel (run by the "Toon Ammar to YouTube" workflow,
which has the channel's login as secrets).

    python scripts/upload_toon.py <slug>

Reads from the public toonammar repo: the film (release <slug>, first .mp4), the cover
(covers/<slug>.jpg) and posts/<slug>/youtube.json ({"title", "description", "tags"}). Files the video
in the «Toons Ammar | Football Stories» playlist when the login allows it. Prints the video id.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from hakam.publish.youtube import YouTube  # noqa: E402

REPO = "Ammarattia94/toonammar"
RAW = f"https://raw.githubusercontent.com/{REPO}/main"
PLAYLIST = "Toons Ammar | Football Stories"
PLAYLIST_ABOUT = "Football legends, told as cartoons. Every story fact-checked. Grab your coffee and hear the story ☕⚽"


TOONS_CHANNEL = "UC30IQmuflnkrB5jSV-jGbug"


class ToonsYouTube(YouTube):
    def _access_token(self):
        token = super()._access_token()
        response = self.http.get("https://www.googleapis.com/youtube/v3/channels",
                                 params={"part": "id", "mine": "true"},
                                 headers={"Authorization": "Bearer " + token})
        response.raise_for_status()
        if [item["id"] for item in response.json().get("items", [])] != [TOONS_CHANNEL]:
            raise RuntimeError("Toons Ammar channel mismatch. Upload blocked.")
        return token


def login() -> YouTube:
    return ToonsYouTube(os.environ["YT_CLIENT_ID"], os.environ["YT_CLIENT_SECRET"], os.environ["TOONS_YT_REFRESH_TOKEN"])


def find_uploaded(title: str) -> str | None:
    """The id of a video on the channel with exactly this title (the last 50 uploads), else None. Stops a second
    upload when an earlier run uploaded but could not save the id. None also when the login cannot read the channel."""
    try:
        yt = login()
        http = httpx.Client(timeout=60)
        ch = http.get("https://www.googleapis.com/youtube/v3/channels", params={"part": "contentDetails", "mine": "true"},
                      headers=yt._auth()).raise_for_status().json()
        uploads = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        items = http.get("https://www.googleapis.com/youtube/v3/playlistItems",
                         params={"part": "snippet", "playlistId": uploads, "maxResults": 50},
                         headers=yt._auth()).raise_for_status().json().get("items", [])
        for it in items:
            if it["snippet"]["title"].strip() == title.strip():
                return it["snippet"]["resourceId"]["videoId"]
    except Exception as exc:  # noqa: BLE001
        print("::warning::could not search the channel's uploads:", str(exc)[:200])
    return None


def main(slug: str) -> str:
    """Uploads the film; returns the YouTube video id."""
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    gh = {"Authorization": f"Bearer {tok}"} if tok else {}
    http = httpx.Client(timeout=600, follow_redirects=True)
    meta = http.get(f"{RAW}/posts/{slug}/youtube.json").raise_for_status().json()
    rel = http.get(f"https://api.github.com/repos/{REPO}/releases/tags/{slug}", headers=gh).raise_for_status().json()
    asset = next(a for a in rel["assets"] if a["name"].endswith(".mp4"))
    video = Path(tempfile.gettempdir()) / asset["name"]
    with http.stream("GET", asset["browser_download_url"]) as r, open(video, "wb") as f:
        r.raise_for_status()
        for chunk in r.iter_bytes(1 << 20):
            f.write(chunk)
    yt = login()
    vid = yt.upload_short(video, meta["title"], meta["description"], meta.get("tags", []), lang="en")
    print(f"UPLOADED {vid} https://youtu.be/{vid}", flush=True)
    try:
        yt.set_thumbnail(vid, http.get(f"{RAW}/covers/{slug}.jpg").raise_for_status().content)
        print("thumbnail set")
    except Exception as exc:  # noqa: BLE001 - the video stands without it
        print("::warning::thumbnail:", exc)
    try:
        yt.add_to_playlist(vid, yt.playlist(PLAYLIST, PLAYLIST_ABOUT))
        print("filed in playlist", PLAYLIST)
    except Exception as exc:  # noqa: BLE001 - the upload-only login cannot; filed after the new sign-in
        print("::warning::playlist:", exc)
    out = os.environ.get("GITHUB_STEP_SUMMARY")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(f"YouTube: https://youtu.be/{vid}\n")
    return vid


if __name__ == "__main__":
    main(sys.argv[1])
