"""One-time YouTube login for the bot.

    python scripts/youtube_login.py [path/to/client_secret.json]

Opens Google's login page in the browser (choose the YouTube channel, then Allow), catches the answer
on a local port, and stores YT_CLIENT_ID, YT_CLIENT_SECRET and YT_REFRESH_TOKEN as GitHub Actions
secrets with the GitHub CLI, plus a copy in toonammar/.env (git-ignored) for the Toon Ammar
publisher on the same channel. Nothing secret is printed.

Scope "youtube" (upload + playlists). After the login it files every hakam video already posted in the
«حكم القهاوي» playlist and every Toon Ammar film in «حكاوي عمار» (each made if missing).
"""
from __future__ import annotations

import base64
import hashlib
import http.server
import json
import secrets
import subprocess
import sys
import threading
import urllib.parse
import webbrowser
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
REPO = "Ammarattia94/7akamelahawy"
SCOPE = "https://www.googleapis.com/auth/youtube"
TOON_ENV = next((d / ".env" for d in (ROOT.parents[1] / "Toons ammar", ROOT.parents[1] / "toonammar", ROOT.parents[1] / "anime-football") if (d / "toon").is_dir()), ROOT.parents[1] / "Toons ammar" / ".env")


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "client_secret.json"
    conf = json.loads(path.read_text(encoding="utf-8"))
    conf = conf.get("installed") or conf.get("web") or conf
    cid, csecret = conf["client_id"], conf["client_secret"]

    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(16)
    got: dict = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if "code" in q or "error" in q:
                got.update({k: v[0] for k, v in q.items()})
                ok = "code" in q and q.get("state", [""])[0] == state
                msg = "تم ✅ — you can close this tab." if ok else "Login failed — go back to the terminal."
                self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.end_headers()
                self.wfile.write(f"<h2 style='font-family:sans-serif'>{msg}</h2>".encode("utf-8"))
            else:
                self.send_response(404); self.end_headers()

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    redirect = f"http://127.0.0.1:{srv.server_port}"
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": cid, "redirect_uri": redirect, "response_type": "code", "scope": SCOPE,
        "access_type": "offline", "prompt": "consent", "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256"})
    t = threading.Thread(target=lambda: [srv.handle_request() for _ in range(20) if not got], daemon=True)
    t.start()
    print("Opening Google login in your browser. Choose the حكاوي عمار YouTube channel and click Allow.")
    print("(If you see 'Google hasn't verified this app': Advanced -> Go to hakam shorts.)")
    webbrowser.open(url)
    t.join(timeout=600)
    srv.server_close()
    if "code" not in got or got.get("state") != state:
        print("Login did not complete:", got.get("error", "no answer"))
        return 1

    r = httpx.post("https://oauth2.googleapis.com/token", data={
        "client_id": cid, "client_secret": csecret, "code": got["code"], "code_verifier": verifier,
        "grant_type": "authorization_code", "redirect_uri": redirect}, timeout=60)
    tok = r.json()
    if r.status_code != 200 or "refresh_token" not in tok:
        print("Google did not return a refresh token:", r.status_code, tok.get("error"), tok.get("error_description"))
        return 1
    sys.path.insert(0, str(ROOT / "src"))
    from hakam.publish.youtube import YouTube
    yt = YouTube(cid, csecret, tok["refresh_token"])
    print("Signed in to the YouTube channel:", yt.channel_title() or "?")
    vals = (("YT_CLIENT_ID", cid), ("YT_CLIENT_SECRET", csecret), ("YT_REFRESH_TOKEN", tok["refresh_token"]))
    if TOON_ENV.parent.exists():                       # saved on this PC first, so a network hiccup loses nothing
        keep = [l for l in (TOON_ENV.read_text(encoding="utf-8").splitlines() if TOON_ENV.exists() else [])
                if not l.startswith("YT_")]
        TOON_ENV.write_text("\n".join(keep + [f"{k}={v}" for k, v in vals]) + "\n", encoding="utf-8")
        print("saved the login on this PC (toonammar/.env)")
    import time
    for name, value in vals:                           # GitHub secrets; this PC's line to GitHub drops often
        for attempt in range(6):
            if subprocess.run(["gh", "secret", "set", name, "--repo", REPO], input=value.encode()).returncode == 0:
                print(f"saved GitHub secret {name}")
                break
            print(f"  GitHub did not answer, trying again ({attempt + 1}/6)...")
            time.sleep(5)
        else:
            print(f"Could not reach GitHub for {name}. The login is kept on this PC; tell Claude to finish it.")
            return 1
    # file everything hakam already posted on YouTube in its playlist
    from hakam.__main__ import PLAYLIST, PLAYLIST_ABOUT
    subprocess.run(["git", "-C", str(ROOT), "pull", "-q"], check=False)
    posts = json.loads((ROOT / "state" / "posted.json").read_text(encoding="utf-8")).get("posts", [])
    vids = [p["youtube"] for p in posts if p.get("youtube")]
    pl = yt.playlist(PLAYLIST, PLAYLIST_ABOUT)
    done = 0
    for v in vids:
        try:
            yt.add_to_playlist(v, pl); done += 1
        except Exception as exc:                       # noqa: BLE001 - a deleted video, say
            print("  skipped", v, str(exc)[:120])
    print(f"Playlist «{PLAYLIST}»: {done} of {len(vids)} videos filed. New ones are added automatically.")
    # and the Toon Ammar films (their history is in the public toonammar repo)
    sys.path.insert(0, str(ROOT / "scripts"))
    from upload_toon import PLAYLIST as TOON, PLAYLIST_ABOUT as TOON_ABOUT, RAW
    toon = httpx.get(f"{RAW}/state/posted.json", timeout=60).json().get("posts", [])
    tvids = [p["youtube"] for p in toon if p.get("youtube")]
    tpl = yt.playlist(TOON, TOON_ABOUT)
    tdone = 0
    for v in tvids:
        try:
            yt.add_to_playlist(v, tpl); tdone += 1
        except Exception as exc:                       # noqa: BLE001
            print("  skipped", v, str(exc)[:120])
    print(f"Playlist «{TOON}»: {tdone} of {len(tvids)} films filed.")
    print("Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
