"""PC side of private review for the animated goal game only."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess as sp
import time

BOT = Path(__file__).resolve().parents[1]
ROOT = BOT / "out" / "goal" / "daily"
REPO = "Ammarattia94/7akamelahawy"
BASE = "repos/" + REPO


def save(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf8")
    tmp.replace(path)


def api(route, data=None):
    cmd = ["gh","api",BASE+route]
    if data is not None:
        cmd.extend(["--input","-"])
    for attempt in range(3):
        try:
            result = sp.run(cmd, input=json.dumps(data).encode() if data is not None else None,
                            stdout=sp.PIPE, check=True, timeout=100)
            break
        except (sp.SubprocessError,OSError):
            if data is not None or attempt==2:
                raise
            time.sleep(3*(attempt+1))
    return json.loads(result.stdout or b"{}")


def fingerprint(folder, *, include_cover=True):
    mp4 = (folder/"reel.mp4").read_bytes()
    caption = (folder/"caption.txt").read_text("utf8").strip()
    info = {"sha":hashlib.sha256(mp4).hexdigest(), "caption":caption}
    if include_cover:
        info["cover_sha"] = hashlib.sha256((folder/"cover.jpg").read_bytes()).hexdigest()
    return info


def submit(folder, label):
    saved = ROOT/"reviews"/(label+".json")
    content = fingerprint(folder)
    tag = "hq-private-"+content["sha"][:20]
    if saved.exists():
        record = json.loads(saved.read_text(encoding="utf8"))
        if any(record.get(k)!=v for k,v in content.items()):
            raise ValueError("Edited after submission")
        rel = api("/releases/"+str(record["id"]))
    else:
        rel = next((x for x in api("/releases?per_page=100") if x["tag_name"]==tag),None)
        if rel is None:
            rel = api("/releases",{"draft":True, "tag_name":tag, "name":"Private review "+label,
                                   "body":json.dumps(dict(content,status="queued"),ensure_ascii=False)})
        record = dict(content,id=rel["id"],folder=str(folder),status="queued",label=label)
    status = json.loads(rel["body"])
    if not rel["draft"] or rel["tag_name"]!=tag or any(status[k]!=v for k,v in content.items()):
        raise ValueError("Private review mismatch")
    save(saved,record)
    for filename, mime in [("cover.jpg", "image/jpeg"), ("reel.mp4", "video/mp4")]:
        if any(a["name"]==filename for a in rel["assets"]):
            continue
        if status["status"] != "queued":
            raise ValueError("Missing review asset")
        url = f"https://uploads.github.com/{BASE}/releases/{rel['id']}/assets?name={filename}"
        sp.run(["gh","api",url,"--method","POST","-H","Content-Type: "+mime,
                "--input",folder/filename,"--silent"],check=True,timeout=240)
    record["status"] = status["status"]
    save(saved,record)
    if record["status"] == "queued":
        api("/actions/workflows/goal-review.yml/dispatches",{"ref":"main"})
    return record


def sync():
    for path in (ROOT/"reviews").glob("*.json"):
        r = json.loads(path.read_text(encoding="utf8"))
        if r["status"] in ("published","retired","needs_check","rejected"):
            continue
        folder = Path(r["folder"])
        rel = api("/releases/"+str(r["id"]))
        status = json.loads(rel["body"])
        if not rel["draft"] or any(status[k]!=v or r[k]!=v for k,v in fingerprint(folder,include_cover="cover_sha" in r).items()):
            raise ValueError("Draft changed since review")
        r["status"] = status["status"]
        save(path,r)
        print(path.stem,r["status"],flush=True)


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["revision"]:
        print(submit(BOT/"out/goal/003","revision-003")["status"])
    else:
        sync()
