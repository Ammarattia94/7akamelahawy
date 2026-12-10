"""One-time: saves your Claude and Telegram tokens as GitHub secrets, then starts a dry run.

Run (from the hakam-bot folder):
    ..\\..\\AKHBAR\\.venv\\Scripts\\python scripts\\setup_tokens.py

Tokens are pasted into this window only (nothing shows while you paste, that's normal).
They are encrypted with the repo's public key and sent straight to GitHub; nothing is saved.
Press Enter on a question to skip it.
"""
from __future__ import annotations

import base64
import getpass
import subprocess
import sys

import httpx
from nacl import encoding, public

OWNER, REPO = "Ammarattia94", "7akamelahawy"
API = f"https://api.github.com/repos/{OWNER}/{REPO}"


def github_token() -> str:
    q = f"protocol=https\nhost=github.com\nusername={OWNER}\n\n"
    out = subprocess.run(["git", "credential", "fill"], input=q, capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    sys.exit("Could not find a GitHub login on this PC.")


def main() -> None:
    gh = httpx.Client(headers={"Authorization": f"Bearer {github_token()}", "Accept": "application/vnd.github+json",
                               "X-GitHub-Api-Version": "2022-11-28"}, timeout=30)
    key = gh.get(f"{API}/actions/secrets/public-key")
    key.raise_for_status()
    box = public.SealedBox(public.PublicKey(key.json()["key"].encode(), encoding.Base64Encoder()))

    print("\nPaste each value and press Enter (nothing shows while you paste, that's normal).\n")
    asks = [("CLAUDE_CODE_OAUTH_TOKEN", "Claude token (same as AKHBAR, starts with sk-ant-oat)"),
            ("TELEGRAM_BOT_TOKEN", "Telegram bot token (same as AKHBAR)"),
            ("TELEGRAM_CHAT_ID", "Telegram chat id (same as AKHBAR)")]
    for name, label in asks:
        value = getpass.getpass(f"  {label}: ").strip()
        if not value:
            print("    skipped")
            continue
        enc = base64.b64encode(box.encrypt(value.encode())).decode()
        r = gh.put(f"{API}/actions/secrets/{name}", json={"encrypted_value": enc, "key_id": key.json()["key_id"]})
        r.raise_for_status()
        print(f"    saved {name}")

    r = gh.post(f"{API}/actions/workflows/post.yml/dispatches", json={"ref": "main", "inputs": {"dry_run": "true"}})
    if r.status_code == 204:
        print(f"\nStarted a test run (dry run, nothing is posted): https://github.com/{OWNER}/{REPO}/actions")
    else:
        print(f"\nCould not start the test run ({r.status_code}); start it from the Actions tab.")


if __name__ == "__main__":
    main()
