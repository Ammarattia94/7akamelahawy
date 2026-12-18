"""Build a dated café manifest from reviewed long and short exports. No upload."""
import argparse
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import subprocess
from PIL import Image

from hakam.cafe_check import check_release, normalized
from hakam.config import ROOT, load_config


def quiz(path):
    blocks = [b.splitlines() for b in path.read_text(encoding="utf-8-sig").strip().split("\n\n")]
    if [len(b)-1 for b in blocks] != [4, 4, 4, 4, 4, 1]:
        raise ValueError(f"Expect 5 rounds and one bonus in {path}")
    return blocks


def facts(blocks):
    for block in blocks:
        for line in block[1:]:
            prompt, options, answer, explanation = line.split("|")
            if not all(map(normalized, (prompt, options, answer, explanation))):
                raise ValueError("Empty question field")
            yield "q:" + normalized(prompt)
            yield "why:" + normalized(explanation)
            if options != "صح/غلط":
                yield "choices:" + "/".join(sorted(map(normalized, options.split("/"))))


def inspect(path, long):
    meta = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_streams",
                                              "-show_format", "-of", "json", str(path)]))
    streams = {s["codec_type"]: s for s in meta["streams"]}
    v = streams["video"]
    if not streams.get("audio") or (v["width"] > v["height"]) != long:
        raise ValueError(f"Check audio or orientation in {path}")
    duration = float(meta["format"]["duration"])
    if not (480 <= duration <= 720 if long else 24 < duration <= 60):
        raise ValueError(f"Check duration of {path}")
    with Image.open(path.with_suffix(".jpg")) as cover:
        if cover.size != (v["width"], v["height"]):
            raise ValueError("Cover dimensions differ from video")
        cover.verify()


def check_social_cover(path, topic, prompt, hints=False):
    import io
    from PIL import ImageChops, ImageStat
    from hakam.render.grid_cover import grid_cover
    from hakam.render.topic_menu import FRAMES
    ms = round(1000 * FRAMES / 30) + 500
    ref = grid_cover(topic, prompt, hints)
    frame = subprocess.check_output(["ffmpeg","-v","error","-ss",str(ms/1000),
        "-i",str(path),"-frames:v","1","-f","image2pipe","-vcodec","png","-"])
    for source in (path.with_suffix(".jpg"), io.BytesIO(frame)):
        with Image.open(source) as im:
            if im.size != ref.size:
                raise ValueError(f"Wrong social cover size for {path}")
            for y1,y2 in [(280,340),(340,600),(600,793),(793,940),(940,1000)]:
                box = (15,y1,705,y2)
                diff = ImageChops.difference(im.convert("RGB").crop(box),ref.crop(box))
                if max(ImageStat.Stat(diff).mean)>7:
                    raise ValueError(f"Review centered cover and TikTok frame for {path}")
    return ms


def package(folder, episode, questions, title, caption):
    date.fromisoformat(folder.name)
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", episode):
        raise ValueError("Invalid episode ID")
    data = quiz(folder / "quiz.txt")
    check_release(data, ROOT)
    from hakam.cafe_check import check_bonus, inspect_rounds
    inspect_rounds(data)
    check_bonus(data)
    if not (folder / "SOURCES.md").read_text(encoding="utf8").strip():
        raise ValueError("Missing sources")
    prior = set()
    seen = set()
    for path in folder.parent.glob("*/release.json"):
        if path.parent == folder:
            continue
        old = json.loads(path.read_text(encoding="utf8"))
        if old["episode"] == episode:
            raise ValueError("Episode already used")
        prior.update(x["mp4"] for x in old["items"].values())
        seen.update(facts(quiz(path.parent / "quiz.txt")))
        for item in old["items"].values():
            if item.get("revised_question"):
                seen.update(facts([["revision", item["revised_question"]]]))
    for key in facts(data):
        if key in seen:
            raise ValueError("Repeated material " + key)
        seen.add(key)
    timers = json.loads((folder/"timers.json").read_text())
    from hakam.render.topic_menu import player_hints, HINT_SECONDS
    expected = [30*(sum(HINT_SECONDS) if player_hints(block[0].split("|")[1]) else 12)
                for block in data for _ in block[1:]]
    if len(timers)!=21 or any(k!=i or b-a!=expected[i-1] for i,(k,a,b) in enumerate(timers,1)):
        raise ValueError("Check player hint and standard timers")
    if len(questions)!=4 or any(not 1<=q<=21 for q in questions) or len({(q-1)//4 for q in questions})!=4:
        raise ValueError("Choose four questions from separate rounds")
    parts = ["Full", "Short-1", "Short-2", "Short-3", "Short-4"]
    schedule = load_config()["schedule"]
    slots = dict(zip([s for s in schedule["slots"] if schedule["games"][s] not in ("who", "crests")], parts, strict=True))
    result = dict(episode=episode,slots=slots,items={})
    for i,part in enumerate(parts):
        item = dict(title=title,caption=caption)
        if i:
            r,q = divmod(questions[i-1]-1,4)
            topic,mode = data[r][0].split("|")
            prompt = data[r][q+1].split("|")[0]
            duration = "٢٠" if player_hints(mode) else "١٥"
            item = dict(title=f"{topic} | {prompt}",caption=f"{mode} ⚽ {prompt}\nمعاك {duration} ثانية! اكتب إجابتك قبل الصفارة.\n#حكم_القهاوي #كورة")
        if not item["title"].strip() or len(item["title"]) > 92 or not item["caption"].strip():
            raise ValueError("Check metadata for " + part)
        inspect(folder / (part+".mp4"), i==0)
        if i:
            item["video_cover_timestamp_ms"] = check_social_cover(folder/(part+".mp4"), topic, prompt, player_hints(mode))
        for ext in ("mp4","jpg"):
            item[ext]=hashlib.sha256((folder/f"{part}.{ext}").read_bytes()).hexdigest()
        if item["mp4"] in prior:
            raise ValueError("Reused video " + part)
        prior.add(item["mp4"])
        from hakam.publishing_manager import template_id
        item["template_id"]=template_id(part)
        result["items"][part]=item
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("day",type=date.fromisoformat)
    ap.add_argument("episode")
    ap.add_argument("--questions",nargs=4,type=int,required=True)
    ap.add_argument("--title",required=True)
    ap.add_argument("--description",type=Path,required=True)
    args=ap.parse_args()
    folder=ROOT/"cafe"/args.day.isoformat()
    result=package(folder,args.episode,args.questions,args.title,args.description.read_text(encoding="utf-8-sig"))
    with (folder/"release.json").open("x",encoding="utf8") as f:
        json.dump(result,f,ensure_ascii=False,indent=2)
