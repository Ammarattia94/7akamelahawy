"""Surfaces, lettering and marks shared by the menu, games and covers."""

import math
import random
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageOps

from ..games import crest_path
from .card import (
    BRASS,
    BRASSD,
    CAIRO,
    CREAM,
    GREENL,
    INK,
    RED,
    YELLOW,
    ar_num,
    cover_crop,
    stripes,
)
from .video import glyph, paste_c

COVER_BOX = (90, 575, 930, 1405)
TITLE, MENU, ANSWER, QUESTION, LABEL, NOTE = 118, 82, 72, 50, 42, 32


def ease(p):
    p = max(0.0, min(1.0, p))
    return p * p * (3 - 2 * p)


OUTLINE = (6, 26, 19)


@lru_cache(512)
def letters(text, size, col, display=False):
    """Clear lettering: Cairo Black everywhere (Rakkas made «حك» read as «صك»). Light letters on the green get a
    dark ink outline and a soft shadow so they read on a phone; dark letters on paper stay clean."""
    g = glyph(str(text), round(size * (0.92 if display else 1)), col, CAIRO, 900)
    if sum(col[:3]) < 420:
        return g
    pad = max(4, round(size * 0.12))
    a = Image.new("L", (g.width + 2 * pad, g.height + 2 * pad))
    a.paste(g.getchannel("A"), (pad, pad))
    grow = a.filter(ImageFilter.MaxFilter(max(3, round(size * 0.075)) | 1))
    out = Image.new("RGBA", a.size, OUTLINE + (0,))
    shadow = Image.new("RGBA", a.size, OUTLINE + (0,))
    shadow.putalpha(grow.filter(ImageFilter.GaussianBlur(max(2, size * 0.05))).point(lambda v: v * 3 // 5))
    out.alpha_composite(shadow, (0, max(2, round(size * 0.04))))
    ink = Image.new("RGBA", a.size, OUTLINE + (0,))
    ink.putalpha(grow.filter(ImageFilter.GaussianBlur(0.8)))
    out.alpha_composite(ink)
    out.alpha_composite(g, (pad, pad))
    return out


def lettering(im, text, x, y, size=LABEL, col=CREAM, width=822, display=False, right=False, opacity=1):
    if not text:
        return
    g = letters(str(text), size, tuple(col), display)
    scale = min(1, width / g.width)
    paste_c(im, g, x - (g.width * scale / 2 if right else 0), y, scale, opacity)


def chalk(d, points, col=CREAM, width=4, seed=7):
    rng = random.Random(seed)
    path = [points[0]]
    for (x, y), (u, v) in zip(points, points[1:]):
        n = max(1, int(math.hypot(u - x, v - y) / 11))
        for i in range(1, n):
            path.append(
                (
                    round(x + (u - x) * i / n) + rng.choice([-1, 0, 0, 1]),
                    round(y + (v - y) * i / n) + rng.choice([-1, 0, 0, 1]),
                )
            )
        path.append((u, v))
    d.line(path, fill=col, width=width, joint="curve")


@lru_cache(24)
def tile(w, h, col=CREAM):
    rng = random.Random(w * 10000 + h)
    im = Image.new("RGBA", (w, h), col)
    d = ImageDraw.Draw(im)
    for _ in range(w * h // 55):
        x, y = rng.randrange(w), rng.randrange(h)
        c = rng.choice((-14, -8, 9))
        d.line((x, y, x + rng.randrange(4), y), tuple(max(0, min(255, v + c)) for v in col))
    for x in range(w):
        d.line((x, 0, x, rng.randrange(3)), (0, 0, 0, 0))
        d.line((x, h - 1, x, h - 1 - rng.randrange(4)), (0, 0, 0, 0))
    return im


@lru_cache(1)
def board():
    im = stripes().convert("RGBA")
    d = ImageDraw.Draw(im)
    rng = random.Random(1974)
    for inset, col, w in [(41, INK, 24), (49, BRASSD, 13), (62, BRASS, 3), (75, GREENL, 9)]:
        d.rounded_rectangle(
            (inset, 134 + inset, 1080 - inset, 1565 + 85 - inset), 23, outline=col, width=w
        )
    for _ in range(32000):
        x, y = rng.randrange(1080), rng.randrange(1920)
        c = rng.choice([-9, 5, 12, 21])
        if x in range(42, 56) or x in range(1025, 1039):
            c = -70
        d.line(
            (x, y, x + rng.randrange(1, 5), y),
            tuple(max(0, min(255, v + c)) for v in im.getpixel((x, y))[:3]),
        )
    # Two tarnished hanging straps above the enamel lip.
    for x in (227, 824):
        d.polygon([(x - 14, 0), (x + 9, 0), (x + 15, 204), (x - 9, 204)], INK)
        chalk(d, [(x - 5, 0), (x, 200)], BRASSD, 10)
        d.rectangle((x - 23, 174, x + 23, 219), BRASSD, INK, 3)
        d.rectangle((x - 12, 188, x + 11, 205), INK)
        d.line((x - 16, 179, x + 16, 179), BRASS, 3)
    for x in (86, 992):
        for y in (221, 1554):
            d.ellipse((x - 8, y - 8, x + 8, y + 8), BRASSD)
            d.line((x - 4, y + 5, x + 4, y - 5), INK, 3)
    return im


@lru_cache(36)
def icon(kind, col=BRASS):
    im = Image.new("RGBA", (100, 100))
    d = ImageDraw.Draw(im)

    def line(*pts):
        chalk(d, pts, col, 5)

    if kind == "who":
        line((18, 25), (61, 11), (84, 74), (42, 90), (18, 25))
        line((30, 56), (72, 42))
        for x, y in [(38, 32), (57, 39), (49, 63), (57, 67), (67, 71)]:
            d.ellipse((x - 4, y - 4, x + 4, y + 4), col)
    elif kind == "duel":
        line((19, 70), (10, 24), (53, 13), (57, 24))
        line((36, 28), (81, 20), (90, 80), (44, 88), (36, 28))
        d.polygon([(60, 34), (77, 51), (66, 73), (50, 56)], col)
    elif kind == "odd":
        line((21, 22), (76, 22), (68, 79), (31, 79), (21, 22))
        line((11, 85), (86, 85))
        d.polygon([(28, 44), (70, 43), (64, 73), (35, 73)], col)
        line((53, 42), (80, 6))
    elif kind == "club":
        line((13, 18), (49, 10), (85, 19), (80, 60), (68, 76), (50, 89), (28, 74), (18, 58), (13, 18))
        line((21, 55), (67, 17))
        line((29, 69), (83, 25))
    elif kind == "tf":
        line(
            (15, 39),
            (30, 25),
            (49, 30),
            (87, 14),
            (90, 33),
            (60, 55),
            (57, 72),
            (41, 84),
            (22, 80),
            (11, 63),
            (15, 39),
        )
        d.ellipse((24, 43, 46, 66), outline=col, width=5)
        line((59, 27), (64, 39))
    else:
        d.ellipse((10, 10, 90, 90), outline=col, width=5)
        d.polygon([(49, 31), (68, 44), (60, 65), (38, 65), (31, 42)], col)
        for a, b in [
            ((49, 31), (48, 10)),
            ((68, 44), (88, 37)),
            ((60, 65), (73, 82)),
            ((38, 65), (27, 81)),
            ((31, 42), (11, 36)),
        ]:
            line(a, b)
    return im


def header(game, title, question, cover=False):
    im = board().copy()
    y = 486 if cover else 340
    paste_c(im, icon(game), 173, y)
    lettering(im, title, 932, y, TITLE, CREAM, 675, True, True)
    if not cover or game != "goal":
        chalk(ImageDraw.Draw(im), [(105, y + 98), (952, y + 92)], BRASS, 5)
    if not cover:
        lettering(im, question, 924, 508, QUESTION, CREAM, 810, right=True)
    else:
        lettering(im, "حكم القهاوي", 928, 303, ANSWER, BRASS, display=True, right=True)
    return im


def hint(im, text, y=1297):
    lettering(im, text, 520, y, LABEL, YELLOW, 779)


def countdown(im, elapsed, total):
    left = max(0, total - max(0, elapsed))
    d = ImageDraw.Draw(im)
    chalk(d, [(125, 1426), (754, 1423)], GREENL, 16)
    if left:
        chalk(d, [(754 - round(629 * left / total), 1426), (754, 1423)], BRASS if left > 3 else RED, 13)
    for n in range(total + 1):
        x = 754 - round(629 * n / total)
        d.line((x, 1411, x - 1, 1439), CREAM, 2)
    lettering(im, ar_num(math.ceil(left)), 849, 1422, 94, CREAM, 130, True)


@lru_cache(12)
def answer_slip(text, detail):
    slip = tile(817, 182).copy()
    lettering(slip, text, 408, 68 if detail else 91, ANSWER, INK, 758, True)
    lettering(slip, detail, 410, 139, LABEL, RED, 760)
    return slip.rotate(1, expand=True, resample=Image.Resampling.BICUBIC)


def reveal(im, text, detail=""):
    paste_c(im, answer_slip(text, detail), 519, 1411)


def cover(im, question):
    slip = tile(810, 115, YELLOW).copy()
    lettering(slip, question, 405, 56, QUESTION, INK, 764)
    paste_c(im, slip, 518, 1416)
    return im.convert("RGB")


def name(ep):
    return ep.get("name_ar") or ep.get("name_en", "")


@lru_cache(30)
def portrait(path, w, h):
    if not path or not Path(path).exists():
        im = Image.new("RGBA", (w, h), GREENL)
        lettering(im, "؟", w / 2, h / 2, ANSWER, CREAM, display=True)
        return im
    with Image.open(path) as src:
        img = cover_crop(src.convert("RGB"), w, h, top_bias=0.35)
    return ImageOps.colorize(img.convert("L"), INK, CREAM).convert("RGBA")


@lru_cache(80)
def crest(cid, size, frost=False):
    path = crest_path(cid)
    if not path:
        return icon("club", INK).resize((size, size))
    with Image.open(path) as src:
        img = ImageOps.contain(src.convert("RGBA"), (size, size))
    if frost:
        img = img.resize((7, 7)).resize(img.size).filter(ImageFilter.GaussianBlur(27))
    return img


def arrive(im, obj, x, y, t, start, angle=0):
    p = ease((t - start) * 4)
    if p:
        if angle:
            obj = obj.rotate(angle, expand=True, resample=Image.Resampling.BICUBIC)
        paste_c(im, obj, x, y + round(28 * (1 - p)), opacity=p)
