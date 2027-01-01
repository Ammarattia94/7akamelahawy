"""Persist an upload without overwriting changes from another writer."""
import base64
import json
import os
from pathlib import Path
from failure_alert import api


def main():
    before = json.loads((Path(os.environ["RUNNER_TEMP"]) / "before-youtube.json").read_bytes())
    after = Path("state/posted.json").read_bytes()
    if before == json.loads(after):
        return
    path = "contents/state/posted.json"
    remote = api(path + "?ref=main")
    current = json.loads(base64.b64decode(remote["content"]))
    if current == json.loads(after):
        return
    if current != before:
        raise RuntimeError("Concurrent change to posting history. Verify platform receipts before retrying.")
    api(path, {"sha": remote["sha"], "branch": "main",
               "message": "state: posting receipt " + os.environ["GITHUB_RUN_ID"],
               "content": base64.b64encode(after).decode("ascii")}, method="PUT")
    print("Saved platform receipts using the contents API")


if __name__ == "__main__":
    main()
