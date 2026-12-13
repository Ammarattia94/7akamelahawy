"""The painted menu. Frame numbers here are also the foley cue sheet."""

import hashlib
import math
from functools import lru_cache

from PIL import Image, ImageDraw

from .card import BRASS, CREAM, INK, RED, YELLOW
from .pieces import MENU, TITLE, board, chalk, ease, icon, lettering, tile
from .video import LOGO, glyph, paste_c


def route(keys, game, episode, landing=30):
    n = len(keys)
    target = keys.index(game)
    extra = int.from_bytes(hashlib.blake2s(str(episode).encode(), digest_size=4).digest(), "big") % n
    steps = n - 1 + extra
    # Reserve the last six frames for the final step, even on the longest route.
    times = [round((landing - 6) * (i / (steps - 1)) ** 1.26) for i in range(steps)] + [landing]
    return tuple((f, (target - steps + i) % n) for i, f in enumerate(times))


def row(i):
    return 589 + 142 * i


@lru_cache(1)
def sign():
    im = board().copy()
    d = ImageDraw.Draw(im)
    lettering(im, "حكم القهاوي", 939, 323, 132, CREAM, 582, True, True)
    lettering(im, "خناقات الكورة بتتقفل هنا", 933, 436, 35, BRASS, 575, right=True)
    if LOGO.exists():
        with Image.open(LOGO) as src:
            logo = src.convert("RGBA").resize((144, 144), Image.Resampling.LANCZOS)
        mask = Image.new("L", logo.size)
        ImageDraw.Draw(mask).ellipse((1, 1, 142, 142), fill=255)
        logo.putalpha(mask)
        paste_c(im, logo, 213, 339)
    chalk(d, [(110, 499), (950, 490)], BRASS, 5)
    chalk(d, [(110, 507), (694, 500)], BRASS, 2)
    slip = tile(293, 78, CREAM).copy()
    lettering(slip, "منيو القهوة", 146, 37, 41, RED, 260)
    paste_c(im, slip.rotate(3, expand=True, resample=Image.Resampling.BICUBIC), 270, 1457)
    lettering(im, "هنلعب إيه؟", 920, 1457, 62, CREAM, 410, True, True)
    return im


@lru_cache(7)
def list_layer(items, omit=None):
    im = sign().copy()
    d = ImageDraw.Draw(im)
    for i, (key, title) in enumerate(items):
        y = row(i)
        paste_c(im, icon(key).resize((78, 78), Image.Resampling.LANCZOS), 180, y)
        if i != omit:
            lettering(im, title, 785, y, MENU, CREAM, 494, True, True)
        for x in range(248, 785 - min(494, glyph(title, MENU, CREAM).width) - 18, 18):
            d.line((x, y + 17, x + 5, y + 16 + i % 2), BRASS, 3)
        chalk(d, [(119, y + 70), (950, y + 66)], (37, 86, 65), 2, i)
    return im


@lru_cache(1)
def cursor():
    obj = tile(122, 107, BRASS).copy()
    d = ImageDraw.Draw(obj)
    d.line((6, 6, 116, 6), YELLOW, 3)
    paste_c(obj, icon("odd", INK), 61, 53, 0.88)
    return obj.rotate(-4, expand=True, resample=Image.Resampling.BICUBIC)


def loop(im, y, p, width):
    pts = []
    for i in range(1 + round(104 * p)):
        a = 2 * math.pi * i / 96 - 0.85
        x = 790 - width / 2 + (width / 2 + 38) * math.cos(a) + 4 * math.sin(3 * a)
        pts.append((round(x), round(y + 62 * math.sin(a) - 0.028 * (x - 526) + 2 * math.cos(5 * a))))
    if len(pts) > 1:
        chalk(ImageDraw.Draw(im), pts, YELLOW, 6)


def draw(reel, t):
    f = round(t * 30)
    cues = reel.cues
    end, j = cues[-1]
    items = tuple(reel.GAMES.items())
    y = row(j)
    p = ease((f - end - 14) / 12)
    im = list_layer(items, j if f >= end else None).copy()
    if f < end:
        k = max(i for i, (at, _) in enumerate(cues) if at <= f)
        a, first = cues[k]
        b, last = cues[k + 1]
        u = ease((f - a) / max(1, b - a))
        if first > last:
            paste_c(im, cursor(), 891 + 63 * u, row(first), opacity=1 - u)
            paste_c(im, cursor(), 954 - 63 * u, row(last), opacity=u)
        else:
            paste_c(im, cursor(), 891, row(first) + 142 * u)
        return im
    dim = ease((f - end) / 6) * 0.59
    im = Image.blend(im, board(), dim)
    if p:
        im = Image.blend(im, board(), ease(p * 2))
    if p < 1:
        paste_c(im, cursor(), 891, y + [0, 6, 3, 0][min(f - end, 3)], opacity=1 - ease(p * 2))
        layer = Image.new("RGBA", (1080, 1920))
        loop(layer, y, ease((f - end) / 9), min(494, glyph(items[j][1], MENU, CREAM).width))
        paste_c(im, layer, 540, 960, opacity=1 - ease(p * 2))
    if p:
        paste_c(im, icon(reel.GAME), 173, 340, opacity=p)
        line = Image.new("RGBA", (1080, 1920))
        chalk(ImageDraw.Draw(line), [(105, 438), (952, 432)], BRASS, 5)
        paste_c(im, line, 540, 960, opacity=ease((f - end - 25) / 2))
    # Render at the destination size once and scale down during the move.
    g = glyph(items[j][1], TITLE, CREAM)
    s = (1 - p) * min(MENU / TITLE, 494 / g.width) + p * min(1, 675 / g.width)
    paste_c(im, g, 785 + 147 * p - g.width * s / 2, y + (340 - y) * p, s)
    return im
