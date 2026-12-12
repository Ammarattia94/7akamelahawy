"""One-time YouTube login for the bot.

    python scripts/youtube_login.py [path/to/client_secret.json]

Opens Google's login page in the browser (choose the YouTube channel, then Allow), catches the answer
on a local port, and stores YT_CLIENT_ID, YT_CLIENT_SECRET and YT_REFRESH_TOKEN as GitHub Actions
secrets with the GitHub CLI. Nothing secret is printed or written to disk.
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
SCOPE = "https://www.googleapis.com/auth/youtube.upload"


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
    print("Opening Google login in your browser. Choose the حكم القهاوي YouTube channel and click Allow.")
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
    # a quick check that the token can see a channel is not possible with the upload-only scope; the first
    # upload is the real test.
    for name, value in (("YT_CLIENT_ID", cid), ("YT_CLIENT_SECRET", csecret), ("YT_REFRESH_TOKEN", tok["refresh_token"])):
        subprocess.run(["gh", "secret", "set", name, "--repo", REPO], input=value.encode(), check=True)
        print(f"saved GitHub secret {name}")
    print("Done. The bot will now upload each reel to YouTube Shorts too.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
