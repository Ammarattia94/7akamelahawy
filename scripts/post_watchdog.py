"""One check per invocation, shared by the GitHub clock and the PC backup.

Only dispatch the existing non-forced workflow. Never interrupt an active
publisher. The publisher re-reads the live history under the hakam lock.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from functools import lru_cache
import httpx
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from hakam import recovery
from hakam.config import load_config
from hakam.__main__ import open_slot, is_due

REPO = "Ammarattia94/7akamelahawy"
TTL = 300


@lru_cache(maxsize=1)
def local_client():
    token = subprocess.check_output(["gh", "auth", "token", "--hostname", "github.com"],
                                    timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return httpx.Client(base_url="https://api.github.com/repos/" + REPO + "/",
                        headers={"Authorization": "Bearer " + token.decode().strip()},
                        timeout=httpx.Timeout(15, connect=4))


def gh(*args):
    # Retry only reads. If dispatch times out its result is unknown.
    reads = args[0] == "api"
    if os.name == "nt" and reads:
        prefix = "repos/" + REPO + "/"
        assert args[1].startswith(prefix)
        headers = {"Accept": "application/vnd.github.raw+json"} if "-H" in args else {}
        for attempt in range(5):
            try:
                response = local_client().get(args[1][len(prefix):], headers=headers)
                response.raise_for_status()
                return response.text
            except httpx.HTTPError:
                if attempt == 4:
                    raise
                time.sleep(1)
    for attempt in range(3 if reads else 1):
        try:
            res = subprocess.run(["gh", *args], capture_output=True, timeout=12 if reads else 35,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired:
            if reads and attempt < 2:
                continue
            raise
        if not res.returncode:
            return res.stdout.decode("utf-8").strip()
        if reads and attempt < 2:
            time.sleep(2)
            continue
        raise RuntimeError(res.stderr.decode("utf-8", "replace")[:350])


def api(path):
    return json.loads(gh("api", "repos/" + REPO + "/" + path))


def blocking(runs, now, fetch=api):
    for run in runs:
        if run["status"] == "completed":
            continue
        age = (now - datetime.fromisoformat(run["created_at"])).total_seconds()
        if run["status"] != "queued" or age < TTL:
            return True
        # A 500 may leave a run with zero jobs, which even cancel returns 409 for.
        # Never cancel a run based on age. Ignore only confirmed empty queues.
        jobs = fetch("actions/runs/%s/jobs?per_page=1" % run["id"])
        if jobs.get("total_count") != 0 or jobs.get("jobs") != []:
            return True
        print(f"::warning::Ignoring empty queue record {run['id']} ({int(age)}s)")
    return False


def dispatch(slot):
    if os.name == "nt":
        inputs = {"dry_run": "false", "force": "false", "attempt": "1",
                  "expected_slot": slot.strftime("%Y-%m-%dT%H:%M")}
        r = local_client().post("actions/workflows/post.yml/dispatches",
                               json={"ref": "main", "inputs": inputs, "return_run_details": True})
        r.raise_for_status()
        return "Dispatch acknowledged: " + str(r.status_code)
    return gh("workflow", "run", "post.yml", "-R", REPO, "--ref", "main",
              "-f", "dry_run=false", "-f", "force=false", "-f", "attempt=1",
              "-f", "expected_slot=" + slot.strftime("%Y-%m-%dT%H:%M"))


def check(now, backup, dry, ledger, fetch=api, start=dispatch, live_history=False):
    cfg = load_config()
    slot = open_slot(cfg, now)
    if not slot:
        return "closed"
    elapsed = (now - slot).total_seconds()
    if backup and elapsed < TTL:
        return "primary grace period"
    # Read fresh GitHub history on the PC, never the PC's stale copy.
    history = json.loads(gh("api", "repos/" + REPO + "/contents/state/posted.json?ref=main",
                             "-H", "Accept: application/vnd.github.raw+json")) if backup or live_history else json.loads(
                                 (ROOT / "state/posted.json").read_bytes())
    if not is_due(history, cfg, now):
        return "served or outside window"
    from hakam.__main__ import career_slot, career_pick
    if career_slot(cfg, slot):
        if not career_pick(cfg, history):
            return "no reviewed morning release"
    elif not recovery.release(cfg, slot, history):
        return "already recorded or no reviewed release"
    key = slot.isoformat()
    last = json.loads(ledger.read_bytes()) if ledger.exists() else {}
    if last.get("slot") != key:
        last = {"slot": key}
    if now.timestamp() - last.get("attempt", 0) < TTL:
        return "waiting for dispatch acknowledgement"
    runs = fetch("actions/workflows/post.yml/runs?per_page=30")["workflow_runs"]
    if blocking(runs, now, fetch):
        return "publisher busy"
    if dry:
        return "would dispatch " + key
    last["attempt"] = now.timestamp()
    ledger.parent.mkdir(exist_ok=True, parents=True)
    ledger.write_text(json.dumps(last), encoding="utf-8")
    # Even a timeout or 500 may have created a run. Re-check before any retry.
    print("Starting Hakam slot", key, flush=True)
    print(start(slot), flush=True)
    return "dispatched " + key


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--backup", action="store_true")
    parser.add_argument("--live-history", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    now = datetime.now(timezone.utc)
    ledger = ROOT / "out" / "watchdog" / ("backup.json" if args.backup else "primary.json")
    try:
        result = check(now, args.backup, args.dry_run, ledger, live_history=args.live_history)
    except Exception as exc:
        result = f"::error::Posting check failed: {exc}"
    print(now.isoformat(), result, flush=True)
    if args.backup and not args.dry_run:
        ledger.parent.mkdir(exist_ok=True, parents=True)
        with (ledger.parent / "backup.log").open("a", encoding="utf-8") as log:
            print(now.isoformat(), result, file=log)
    if result.startswith("::error::"):
        if not args.backup and not args.dry_run:
            from hakam.notify import send_text
            flag = Path(os.environ.get("RUNNER_TEMP", "out")) / "hakam-watch-alert"
            if not flag.exists() or time.time() - flag.stat().st_mtime >= 1200:
                when = now.astimezone(ZoneInfo("Africa/Cairo")).strftime("%H:%M")
                if send_text(f"Hakam • {when} Cairo. GitHub could not confirm the publishing check. "
                             "The watcher will recheck the queue and posting history before retrying."):
                    flag.touch()
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
