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
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from hakam import recovery
from hakam.config import load_config
from hakam.__main__ import open_slot, is_due

REPO = "Ammarattia94/7akamelahawy"
TTL = 300


def gh(*args):
    res = subprocess.run(["gh", *args], capture_output=True, timeout=45)
    if res.returncode:
        raise RuntimeError(res.stderr.decode("utf-8", "replace")[:350])
    return res.stdout.decode("utf-8").strip()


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
    return gh("workflow", "run", "post.yml", "-R", REPO, "--ref", "main",
              "-f", "dry_run=false", "-f", "force=false", "-f", "attempt=1",
              "-f", "expected_slot=" + slot.strftime("%Y-%m-%dT%H:%M"))


def check(now, backup, dry, ledger, fetch=api, start=dispatch):
    cfg = load_config()
    slot = open_slot(cfg, now)
    if not slot:
        return "closed"
    elapsed = (now - slot).total_seconds()
    if backup and elapsed < TTL:
        return "primary grace period"
    # Read fresh GitHub history on the PC, never the PC's stale copy.
    history = json.loads(gh("api", "repos/" + REPO + "/contents/state/posted.json?ref=main",
                             "-H", "Accept: application/vnd.github.raw+json")) if backup else json.loads(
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
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    now = datetime.now(timezone.utc)
    ledger = ROOT / "out" / "watchdog" / ("backup.json" if args.backup else "primary.json")
    try:
        result = check(now, args.backup, args.dry_run, ledger)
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
