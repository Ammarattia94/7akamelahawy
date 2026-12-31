"""Question-first Hakam Short. Input identities come from the approved episode."""

from pathlib import Path
import numpy as np
import httpx
import math, subprocess, tempfile, json
from PIL import Image, ImageDraw, ImageFont
from ..config import ROOT as H
from .portraits import discover, photo, note, locate
from .topic_menu import player_hints

SIZE = (1080, 1920)
COVER_MS = 1600
from hakam.render.pieces import board, chalk, icon
from hakam.render.card import CAIRO, RAKKAS, ar_num
from hakam.render.foley import Foley
from hakam.render.menu import cursor
from hakam.render.video import paste_c
from hakam.render.cafe_crests import badge
from hakam.render.topic_menu import hint_marks
from math import sin, cos, pi
from functools import lru_cache

gold = (255, 206, 93)
white = (255, 245, 214)
bronze = (214, 162, 71)
ink = (4, 45, 34)
dark = (4, 29, 22)
mint = (168, 207, 175)
logo = (
    Image.open(H / "assets/Logo-Grass.png").convert("RGBA").resize((108, 108), Image.Resampling.LANCZOS)
)
mask = Image.new("L", logo.size, 0)
ImageDraw.Draw(mask).ellipse((0, 0, 107, 107), fill=255)
logo.putalpha(mask)
bg = board().copy()
FPS = 30


@lru_cache(None)
def font(sz, face):
    f = ImageFont.truetype(face, sz)
    if face == CAIRO:
        try:
            f.set_variation_by_axes([900])
        except Exception:
            pass
    return f


@lru_cache(600)
def glyph(s, sz, c, mx, face):
    for n in range(sz, 25, -2):
        f = font(n, face)
        box = f.getbbox(s, direction="rtl")
        if box[2] - box[0] <= mx:
            break
    else:
        raise ValueError("Reflow Arabic line: " + s)
    l, t, r, b = box
    im = Image.new("RGBA", (r - l + 8, b - t + 8))
    ImageDraw.Draw(im).text((4 - l, 4 - t), s, font=f, fill=c, direction="rtl")
    return im.crop(im.getbbox())


def write(im, s, y, sz=62, c=white, mx=792, x=523, face=CAIRO, scale=1):
    g = glyph(s, sz, c, mx, face)
    assert (
        x - g.width * scale / 2 >= 89
        and x + g.width * scale / 2 <= 952
        and y + g.height * scale / 2 <= 1541
        and y - g.height * scale / 2 >= 218
    ), (s, x, y, g.size)
    paste_c(im, g, x, y, scale)
    return g.width


def line(im, pts, c=bronze, w=3):
    chalk(ImageDraw.Draw(im), pts, c, w, 19)


def circ(im, x, y, w, h, amount=1, c=gold, weight=5):
    if amount <= 0:
        return
    p = []
    for a in range(1 + int(amount * 105)):
        t = 2 * pi * a / 98 - 0.83
        p.append((round(x + w * cos(t)), round(y + h * sin(t) - 6 * cos(t))))
    if len(p) > 1:
        line(im, p, c, weight)


def ease(t):
    t = max(0, min(t, 1))
    return t * t * (3 - 2 * t)


def clock(im, t, d):
    left = d - t
    x = 130 + round(775 * left / d)
    ImageDraw.Draw(im).rounded_rectangle((128, 1490, 907, 1503), 7, (49, 89, 70))
    if x > 132:
        ImageDraw.Draw(im).rounded_rectangle((130, 1490, x, 1503), 6, gold)
    if d == 20:
        hint_marks(im, 130, 1496, 775, left)
    pulse = math.sin(pi * min(1, (t % 1) * 3)) * (0.10 if left <= 3 else 0.045)
    write(im, ar_num(math.ceil(left)), 1382, 114, gold, 224, 520, scale=1 + pulse)
    line(im, [(305, 1380), (409, 1380)], bronze, 2)
    line(im, [(630, 1380), (734, 1380)], bronze, 2)
    paste_c(im, icon("odd", white), x, 1462, 0.61)


def header(im, g, t):
    # Keep topic & game in view from frame one. The tea lands right, then left.
    paste_c(im, logo, 821, 299)
    write(im, "حكم القهاوي", 300, 105, white, 468, 491, RAKKAS)
    line(im, [(124, 382), (919, 379)], bronze, 4)
    line(im, [(523, 406), (524, 512)], bronze, 3)
    line(im, [(122, 532), (924, 529)], bronze, 3)
    for i, (txt, x, tea) in enumerate(((g["cat"], 698, 912), (g["mode"], 278, 467))):
        try:
            w = write(im, txt, 455, 48, white, 268, x)
        except ValueError:
            rows = split(txt)
            if len(rows) != 2:
                raise
            w = max(write(im, row, 436 + j * 37, 34, white, 255, x) for j, row in enumerate(rows))
        u = t - 0.76 * i
        if u >= 0:
            paste_c(
                im,
                cursor(),
                tea,
                454 + 17 * (1 - ease(u / 0.20)),
                0.56 + 0.07 * math.sin(pi * min(1, u / 0.26)),
                min(1, u * 9 + 0.15),
            )
            circ(im, x, 457, w / 2 + 16, 46, ease((u - 0.17) / 0.5), gold, 4)


def card(im, x, y, w, s, sz=61):
    d = ImageDraw.Draw(im)
    for dy, c in [(6, dark), (0, bronze)]:
        d.rounded_rectangle((x - w // 2, y - 63 + dy, x + w // 2, y + 63 + dy), 20, c)
    d.rounded_rectangle((x - w // 2 + 4, y - 59, x + w // 2 - 4, y + 59), 17, white)
    write(im, s, y, sz, ink, w - 32, x)


def draw_crest(im, player, k):
    write(im, "مين لعب للتلاتة دول؟", 646, 76, gold)
    for i, (cid, club, year) in enumerate(player["clubs"]):
        x = 786 - i * 266
        if i < k:
            assert (H / f"assets/crests/{cid}.png").exists()
            badge(im, cid, x, 904, 225)
            write(im, club, 1090, 48, white, 240, x)
            write(im, ar_num(year), 1175, 48, gold, 201, x)
        else:
            circ(im, x, 904, 102, 102, 1, mint, 3)
            write(im, "؟", 904, 97, mint, 160, x)
    for x in (653, 387):
        line(im, [(x + 16, 902), (x - 16, 902)], gold)
        line(im, [(x - 4, 890), (x - 17, 902), (x - 4, 914)], gold)


def choice_board(im, g):
    ids = g["photos"]
    if g.get("context"):
        write(im, g["context"], 593, 46, mint)
    if len(ids) == 4:
        write(im, g["headline"][0], 676, 65, white)
        write(im, g["headline"][1], 758, 74, gold)
        for j, s in enumerate(g["options"]):
            x = (727, 311)[j % 2]
            y = 898 + 251 * (j // 2)
            photo(im, ids[j], x, y, 176)
            write(im, s, y + 125, 49, white, 393, x)
    elif len(ids) == 2:
        for j, s in enumerate(g["headline"]):
            write(im, s, 703 + 96 * j, 75, gold if j else white)
        for j, s in enumerate(g["options"]):
            x = (730, 316)[j]
            photo(im, ids[j], x, 1028, 294)
            write(im, s, 1242, 57, white, 383, x)
    elif len(ids) == 1:
        photo(im, ids[0], 522, 788, 310)
        write(im, g["headline"][0], 1013, 73, white)
        write(im, g["headline"][1], 1105, 77, gold)
        for j, s in enumerate(g["options"]):
            card(im, (730, 316)[j], 1242, 390, s, 74)
    else:
        for j, s in enumerate(g["headline"]):
            write(im, s, 736 + 110 * j, 77, gold if j else white)
        for j, s in enumerate(g["options"]):
            card(
                im, (730, 316)[j % 2], (1044 + 179 * (j // 2)) if len(g["options"]) == 4 else 1104, 390, s
            )


def clue_board(im, g, k):
    write(im, g["headline"][0], 643, 79, gold)
    for j, s in enumerate(g["clues"][:k]):
        write(im, s, 820 + 168 * j, 63, white, 800)
    for j in range(2):
        if j < k - 1:
            line(im, [(421, 905 + j * 168), (609, 905 + j * 168)], bronze, 2)
    if k < 3 and g["d"] == 20:
        for j in range(3):
            x = 454 + j * 65
            if j < k:
                ImageDraw.Draw(im).ellipse((x - 10, 1220, x + 10, 1240), gold)
            else:
                circ(im, x, 1230, 10, 10, 1, mint, 3)


def reveal(im, g, t):
    text = g["answer"]
    ids = g["photos"]
    if ids and (len(ids) > 1 or "options" not in g):
        idx = g["options"].index(text) if len(ids) > 1 else 0
        photo(im, ids[idx], 525, 688, 249)
        write(im, g["reveal"], 850, 43, mint)
        w = write(im, text, 957, 91, gold, 728)
        circ(im, 525, 957, w / 2 + 39, 75, ease(t / 0.36), white, 4)
    else:
        write(im, g["reveal"], 657, 58, mint)
        w = write(im, text, 841, 108, gold, 725)
        circ(im, 525, 842, w / 2 + 43, 118, ease(t / 0.36), white, 5)
    for j, s in enumerate(g["why"]):
        write(im, s, 1066 + j * 92, 60, white)
    line(im, [(167, 1282), (881, 1284)], bronze, 3)
    write(im, g["comment"], 1397, 62, gold)


def split(s):
    words = s.split()
    if len(words) < 2:
        return [s]
    i = min(range(1, len(words)), key=lambda k: abs(len(" ".join(words[:k])) - len(" ".join(words[k:]))))
    return [" ".join(words[:i]), " ".join(words[i:])]


def portraits(names):
    if not names:
        return []
    # Never bias the options with an incomplete set, or substitute a different player.
    try:
        ids = [discover(n) for n in names]
    except (ImportError, OSError, RuntimeError, KeyError) as e:
        print("Portrait lookup unavailable:", type(e).__name__)
        return []
    except httpx.HTTPError as e:
        print("Commons lookup failed:", type(e).__name__)
        return []
    if any(k is None for k in ids) or len(set(ids)) != len(names):
        print("No complete set of verified photos:", names, flush=True)
        return []
    return ids


def career(ep):
    clubs = [x[1] for x in ep["clubs"]]
    if len(clubs) != 3:
        raise ValueError("Three clubs required")
    return dict(
        cat="مسيرة نجم",
        mode="خمّن اللاعب",
        player=ep,
        answer=ep["name_ar"],
        d=20,
        photos=portraits([ep["name_en"]]),
        reveal=ep["clue"],
        why=[clubs[0] + "، " + clubs[1], "وبعدهم " + clubs[2]],
        comment=ep.get("comment") or f"عرفته من {clubs[0]} ولا {clubs[1]}؟",
    )


def question(data, r, q, edit=None):
    edit = edit or {}
    topic, mode = data[r][0].split("|")
    prompt, opts, answer, why = data[r][q + 1].split("|")
    opts = opts.split("/")
    mystery = player_hints(mode)
    bonus = answer not in opts and not mystery
    names = edit.get("portraits", [])
    g = dict(
        cat=topic,
        mode=mode,
        answer=answer,
        reveal=edit.get("reveal") or "الإجابة الصح",
        why=split(why),
        comment=edit.get("comment"),
        d=20 if mystery else 15,
    )
    if mystery or bonus:
        if not names and "اللاعب" in mode:
            names = [answer]
        if "النادي" in mode:
            names = []
        if len(names) > 1:
            raise ValueError("Mystery portraits only belong to the answer")
        g.update(
            headline=[mode if mystery else prompt],
            clues=[prompt, *opts] if mystery else opts,
            photos=portraits(names),
        )
        if not g["comment"]:
            g["comment"] = "عرفت " + answer + " من أول تلميح؟"
    else:
        if not names and all(locate(s) for s in opts):
            names = opts
        if not names and ("محمد صلاح" in prompt or prompt.startswith("صلاح ")):
            names = ["محمد صلاح"]
        if names and len(names) not in (1, len(opts)):
            raise ValueError("Incomplete player labels")
        if len(names) == 1 and opts != ["صح", "غلط"]:
            raise ValueError("Do not single out an option")
        if len(names) == len(opts) and any(
            locate(label) and locate(label) != locate(name) for label, name in zip(opts, names)
        ):
            raise ValueError("Player and label disagree")
        headline = split(prompt)
        if len(headline) == 1:
            headline.append(mode)
        g.update(
            options=opts, context=edit.get("context", ""), headline=headline, photos=portraits(names)
        )
        if not g["comment"]:
            g["comment"] = "كنت مختار " + next(x for x in opts if x != answer) + " ولا " + answer + "؟"
    # Custom copy for reviewed, hand-edited cards. Never replace options or the answer.
    for key in ("headline", "cat", "why", "clues"):
        if key in edit:
            g[key] = edit[key]
    if "options" in g and len(g["headline"]) != 2:
        raise ValueError("Use two short lines")
    if len(g["why"]) > 2 or ("clues" in g and len(g["clues"]) != (3 if mystery else 2)):
        raise ValueError("Check card lengths")
    return g


def frame(g, f):
    t = f / 30
    d = g["d"]
    key = json.dumps(g, sort_keys=True)
    if len(cache) > 12:
        cache.clear()
    if t >= d:
        im = bg.copy()
        header(im, g, 4)
        reveal(im, g, t - d)
        return im.convert("RGB")
    k = 1 + (f >= 150) + (f >= 300) if d == 20 else 2
    if t >= 1.5 and (key, k) in cache:
        im = cache[key, k].copy()
    else:
        im = bg.copy()
        header(im, g, t)
        if "player" in g:
            draw_crest(im, g["player"], k)
        elif "options" in g:
            choice_board(im, g)
        else:
            clue_board(im, g, k)
        if t >= 1.5:
            cache[key, k] = im.copy()
    if "clues" in g and k < 3 and d == 20:
        wait = (k * 5) - t
        write(
            im,
            "التلميح الجاي كمان " + ar_num(math.ceil(wait)) + " ثواني"
            if wait > 2
            else ("التلميح الجاي كمان ثانيتين" if wait > 1 else "التلميح الجاي كمان ثانية"),
            1064 if k == 1 else 1148,
            39,
            mint,
        )
    clock(im, t, d)
    return im.convert("RGB")


cache = {}


def sound(g, path):
    d = g["d"]
    fx = Foley(d + 5)
    fx.put(fx.domino(), 0, 0.66)
    for i in [0, 0.766667]:
        fx.put(fx.glass(1 if i == 0 else 1.13), i + 0.17, 0.35)
        rng = np.random.default_rng(47)
        x = fx.tt(0.36)
        a = rng.normal(0, 0.08, len(x))
        fx.put((a - np.roll(a, 1)) * np.sin(pi * x / 0.36) ** 2, i + 0.18, 0.5)
    if d == 20:
        for s in [5, 10]:
            fx.put(fx.domino(), s, 0.57)
    fx.clock(0, d)
    fx.put(fx.glass(), d + 0.29, 0.44)
    return fx.write(path)


def render(g, target):
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as td:
        work = Path(td) / target.name
        encode(g, work, sound(g, Path(td) / "fx.wav"))
        cover(g).save(work.with_suffix(".jpg"), quality=95)
        work.with_suffix(".json").write_text(json.dumps(g, ensure_ascii=False, indent=2), encoding="utf8")
        for ext in (".mp4", ".jpg", ".json"):
            work.with_suffix(ext).replace(target.with_suffix(ext))


def encode(g, target, wav):
    cache.clear()
    d = g["d"]
    for tick in (0, 48, 150, 300, d * 30 + 15):
        frame(g, tick)
    proc = subprocess.Popen(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "rawvideo",
            "-pixel_format",
            "rgb24",
            "-video_size",
            "1080x1920",
            "-framerate",
            "30",
            "-i",
            "pipe:0",
            "-i",
            str(wav),
            "-c:v",
            "libx264",
            "-threads",
            "6",
            "-crf",
            "16",
            "-preset",
            "veryfast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-metadata",
            "comment=" + (note(g["photos"]) or "Original Hakam quiz artwork"),
            "-movflags",
            "+faststart",
            str(target),
        ],
        stdin=subprocess.PIPE,
    )
    f = 0
    with proc:
        while f < (d + 5) * 30:
            count = 1 if f < 45 or d * 30 <= f < d * 30 + 12 else (3 if f < d * 30 else (d + 5) * 30 - f)
            data = frame(g, f).tobytes()
            for _ in range(count):
                proc.stdin.write(data)
            f += count
    if proc.returncode:
        raise RuntimeError("Short encoding failed")


def cover(g):
    d = g["d"]
    im = bg.copy()
    header(im, g, 2)
    if "player" in g:
        draw_crest(im, g["player"], 1)
    elif "options" in g:
        choice_board(im, g)
    else:
        write(im, g["headline"][0], 712, 90, gold)
        write(im, g["clues"][0], 920, 73, white)
        circ(im, 522, 1160, 84, 83, 1, gold, 4)
        write(im, "؟", 1160, 100, white)
    write(im, "معاك " + ar_num(d) + " ثانية", 1400, 64, gold)
    return im.convert("RGB")
