"""Render and inspect a morning café quiz. Release requires a separate visual review."""

import argparse
import json
from hakam.config import ROOT
from hakam.career_slot import digest, identity, template_id, used
from hakam import state
from hakam.render import cafe_crests as art
from hakam.render.card import ar_num

BASE = ROOT / "morning"


def inspect(ep, folder):
    from hakam.render.first_frame_check import inspect as inspect_short

    game, credits = inspect_short(folder / "short.mp4", folder / "cover.jpg", folder)
    if game.get("player") != ep or game["d"] != 20 or game["answer"] != ep["name_ar"]:
        raise ValueError("Crest Short differs from the selected player")
    print(ep["name_en"], "first frame, cover, timed crests, sound and reveal checked", flush=True)
    return credits


def package(ep, folder):
    _, club, year = ep["clubs"][0]
    title = f"خمّن اللاعب من الشعارات | لعبت مع {club} سنة {ar_num(year)}"
    item = dict(
        identity=identity(ep),
        template_id=template_id(),
        mp4=digest(folder / "short.mp4"),
        jpg=digest(folder / "cover.jpg"),
        video_cover_timestamp_ms=art.COVER_MS,
        title=title,
        caption=title + " ⚽\n٣ شعارات و٢٠ ثانية.. عرفته من أنهي شعار؟\n#حكم_القهاوي #خمن_اللاعب #كورة",
    )
    from hakam.render.portraits import note

    credits = note(json.loads((folder / "short.json").read_bytes())["photos"])
    item["format"] = "first-frame-v1"
    if credits:
        item["caption"] += "\n\n" + credits
    (folder / "review.json").write_text(
        json.dumps(item, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["render", "inspect", "approve"])
    parser.add_argument("ids", type=int, nargs="+")
    args = parser.parse_args()
    rows = json.loads((BASE / "players.json").read_text(encoding="utf8"))
    ids, names = used(state.load())
    from hakam.cafe_check import normalized

    if len({r["tm_id"] for r in rows}) != len(rows) or len({r["name_ar"] for r in rows}) != len(rows):
        raise ValueError("Duplicate player")
    for pid in args.ids:
        ep = next(r for r in rows if r["tm_id"] == pid)
        if pid in ids or any(
            normalized(x.casefold()) in names
            for x in [ep["name_ar"], ep["name_en"], *ep.get("aliases", [])]
        ):
            raise ValueError(f"Previously featured {pid}")
        years = [c[2] for c in ep["clubs"]]
        if (
            len(set(years)) != 3
            or years != sorted(years)
            or len({c[0] for c in ep["clubs"]}) != 3
            or not ep["sources"]
        ):
            raise ValueError("Check crest order and sources")
        folder = BASE / f"tm{pid}"
        if args.action == "render":
            art.render(ep, folder)
        inspect(ep, folder)
        if args.action == "approve":
            package(ep, folder)


if __name__ == "__main__":
    main()
