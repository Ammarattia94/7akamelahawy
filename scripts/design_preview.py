"""Render offline from prepared episodes. No publishing or queue writes."""

import json
import sys
import subprocess

import imageio_ffmpeg as ff
from PIL import Image

from hakam import games
from hakam.config import ROOT
from hakam.render import goal
from hakam.render.video import Reel

out = ROOT / "out" / "design"
out.mkdir(exist_ok=True, parents=True)


def episodes():
    seen = set()
    for folder in ("queue", "library"):
        for p in sorted((ROOT / folder).glob("*/episode.json")):
            ep = json.loads(p.read_text("utf8"))
            if ep["id"] in seen:
                continue
            seen.add(ep["id"])
            for key in ["flag", "photo"]:
                if ep.get(key):
                    ep[key] = str(p.parent / ep[key])
            yield ep


def reels():
    eps = list(episodes())
    yield Reel(next(e for e in eps if 5 <= len(e["career"]) <= 6 and e.get("name_ar")))
    for key, pick in [
        ("duel", games.pick_pair),
        ("odd", games.pick_odd),
        ("club", games.pick_club),
        ("tf", games.pick_truefalse),
    ]:
        game = pick(eps)
        if not game:
            raise ValueError("Missing local material for " + key)
        yield games.reel_for(key, game)
    yield goal.GoalReel("001")


def goal_frame():
    reader = ff.read_frames(str(ROOT / "assets/goals/001.mp4"), pix_fmt="rgb24")
    size = next(reader)["size"]
    for i in range(42):
        pixels = next(reader)
    reader.close()
    return Image.frombytes("RGB", size, pixels).resize((goal.WIDTH, goal.HEIGHT))


def comparison():
    """Each four-second segment contains the menu, then a cut to the active game."""
    cmd = [ff.get_ffmpeg_exe(), "-loglevel", "error", "-y"]
    filters, pins = [], []
    cuts = {"goal": 2.4, "who": 5.9, "duel": 4.6, "odd": 4.6, "club": 11.5, "tf": 3.5}
    for i, (key, hero) in enumerate(cuts.items()):
        cmd += ["-i", str(out / key / "reel.mp4")]
        for j, (start, end) in enumerate([(0, 2.4), (hero, hero + 1.6)]):
            tag = f"{i}{j}"
            filters.extend(
                [
                    f"[{i}:v]trim={start}:{end},setpts=PTS-STARTPTS,setsar=1[v{tag}]",
                    f"[{i}:a]atrim={start}:{end},asetpts=PTS-STARTPTS,afade=t=out:st={end - start - 0.06}:d=0.06[a{tag}]",
                ]
            )
            pins.append(f"[v{tag}][a{tag}]")
    filters.append("".join(pins) + "concat=n=12:v=1:a=1[v][a]")
    subprocess.run(
        cmd
        + [
            "-filter_complex",
            ";".join(filters),
            "-map",
            "[v]",
            "-map",
            "[a]",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
            str(out / "menu-review.mp4"),
        ],
        check=True,
    )


def main():
    if "compare" in sys.argv:
        return comparison()
    sheet = Image.new("RGB", (6 * 252, 6 * 448))
    for y, reel in enumerate(reels()):
        key = reel.GAME
        dest = out / key
        dest.mkdir(exist_ok=True)
        print(key, flush=True)
        if len(sys.argv) > 1:
            if key in sys.argv or "all" in sys.argv:
                if key == "goal":
                    goal.render(ROOT / "assets/goals/001.mp4", dest, episode_id="001")
                else:
                    reel.render(dest / "reel.mp4")
            continue
        frames = [
            reel.intro(f / 30)
            for f in [
                0,
                min(
                    reel.cues[1:-1],
                    key=lambda c: abs(c[0] - 14) + 8 * (c[1] in (reel.cues[0][1], reel.cues[-1][1])),
                )[0],
                42,
            ]
        ]
        if key == "goal":
            shot = goal_frame()
            hero = goal.frame_design()
            hero.paste(shot, (goal.X, goal.Y))
            frames.extend([hero, goal.grid_cover(shot), reel.intro(59 / 30)])
        else:
            t = reel.tl.answer(0) if key == "tf" else reel.tl.reveal
            frames.extend([reel.frame(reel.hero), reel.cover(), reel.frame(t + 0.8)])
        for x, (label, im) in enumerate(
            zip(
                ["start", "browse", "landed", "hero", "cover", "answer" if key != "goal" else "title"],
                frames,
            )
        ):
            im = im.convert("RGB")
            im.save(dest / (label + ".png"), compress_level=1)
            sheet.paste(im.resize((252, 448), Image.Resampling.LANCZOS), (x * 252, y * 448))
    if len(sys.argv) == 1:
        sheet.save(out / "contact.png")
        sheet.resize((1008, 1792)).save(out / "review.jpg", quality=90)


if __name__ == "__main__":
    main()
