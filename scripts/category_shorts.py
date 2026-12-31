"""Render the four selected games once, directly from the reviewed batch."""

import json, os, sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "src"), str(root / "scripts/cafe_render")]
from quiz_history import checked
from hakam.render import first_frame as art
from hakam.cafe_check import check_release


def games(src):
    data, choices = checked(src)
    check_release(data, root)
    batch = json.loads((src / "batch.json").read_bytes()) if (src / "batch.json").exists() else {}
    copy = (
        json.loads((src / "first-frame.json").read_bytes()) if (src / "first-frame.json").exists() else {}
    )
    for n, (r, q) in enumerate(choices, 1):
        row = data[r][q + 1]
        meta = {}
        if batch:
            item = batch["rounds"][r]["items"][q]
            if "".join(item["line"].split()) != "".join(row.split()):
                raise ValueError("Stale first-frame copy")
            meta = {k: item[k] for k in ("comment", "portraits", "context") if k in item}
        meta.update(copy.get(str(4 * r + q + 1), {}))
        g = art.question(data, r, q, meta)
        g.update(number=4 * r + q + 1, original=row)
        yield n, g


def run(src, out, preview=False):
    out.mkdir(exist_ok=True, parents=True)
    for n, g in games(src):
        path = out / f"Short-{n}.mp4"
        if preview:
            art.frame(g, 0).save(out / f"first-{n}.jpg")
            art.frame(g, g["d"] * 30 + 18).save(out / f"answer-{n}.jpg")
        else:
            art.render(g, path)
        print(n, "ready", flush=True)


if __name__ == "__main__":
    src = Path(os.environ.get("HAKAM_WORK", root / "scripts/cafe_render/hakam")).resolve()
    out = Path(os.environ.get("HAKAM_SHORTS", root / "out/category-shorts")).resolve()
    run(src, out, "test" in sys.argv)
