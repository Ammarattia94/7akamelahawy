"""Only reviewed club-crest Shorts can fill the two morning slots."""
import json
from hashlib import sha256
from pathlib import Path
from .config import ROOT
from .state import posted_ids
from .cafe_check import normalized
from .publishing_manager import template_id as cafe_template


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def template_id():
    h = sha256(cafe_template("Short-1").encode())
    for name in ("cafe_crests.py", "foley.py"):
        h.update((ROOT / "src/hakam/render" / name).read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def identity(ep):
    return sha256(json.dumps(ep, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def used(state, root=ROOT):
    ids = posted_ids(state)
    names = set()
    for row in state["posts"]:
        ids.update(map(int, row.get("players") or []))
        for field in ("name", "name_ar", "name_en"):
            if row.get(field):
                names.update(normalized(n.casefold()) for n in row[field].split(" / "))
        if row.get("id","").startswith("tm") and row["id"][2:].isdigit():
            ids.add(int(row["id"][2:]))
    for path in (root/"cafe").glob("*/quiz.txt"):
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            fields = line.split("|")
            if len(fields)==4:
                names.update(normalized(n.casefold()) for n in (fields[2],*fields[1].split("/")))
    return ids,names


def pick(state, root=ROOT):
    ids,names = used(state, root)
    directory = root/"morning"
    items = json.loads((directory/"players.json").read_text(encoding="utf8"))
    for ep in items:
        pid = int(ep["tm_id"])
        aliases = (ep["name_ar"],ep["name_en"],*ep.get("aliases",[]))
        if pid in ids or any(normalized(v.casefold()) in names for v in aliases):
            continue
        folder = directory/f"tm{pid}"
        review = folder/"review.json"
        if not review.exists():
            continue
        item = json.loads(review.read_text(encoding="utf8"))
        if (item.get("identity")!=identity(ep) or item.get("template_id")!=template_id()
                or not item.get("video_cover_timestamp_ms") or not ep.get("sources")
                or item.get("mp4") in {p.get("video_hash") for p in state["posts"]}):
            continue
        return folder,ep
    return None


def manifest(folder, ep, slot, site):
    key = folder.name
    video, cover = f"reels/{key}.mp4", f"reels/{key}.jpg"
    item = json.loads((folder/"review.json").read_text(encoding="utf8"))
    if (item["template_id"]!=template_id() or item["identity"]!=identity(ep)
            or item["mp4"]!=digest(site/video) or item["jpg"]!=digest(site/cover)):
        raise ValueError("Café crest video, cover or template differs from review")
    return dict(id=key, tm_id=int(ep["tm_id"]), source="morning/" + key,
                career_slot=slot.isoformat(), clubs=len(ep["clubs"]),
                name_en=ep["name_en"], name_ar=ep["name_ar"], caption=item["caption"],
                difficulty="", photo_verified=True, video=video, cover=cover,
                video_hash=item["mp4"], cover_hash=item["jpg"], assets=item)


def build(folder, ep, slot, site):
    import shutil
    reels = site / "reels"
    reels.mkdir(parents=True, exist_ok=True)
    for file,ext in (("cover.jpg",".jpg"),("short.mp4",".mp4")):
        shutil.copyfile(folder/file, reels/(folder.name+ext))
    (site / "index.html").write_text("<!doctype html><title>Hakam</title>")
    return manifest(folder, ep, slot, site)


def verify(m, folder, ep, slot, site):
    return m.get("career_slot") == slot.isoformat() and m == manifest(folder, ep, slot, site)
