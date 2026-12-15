"""The painted menu. Frame numbers here are also the foley cue sheet."""

import hashlib
from functools import lru_cache

from PIL import Image, ImageDraw

from .card import BRASS, CREAM, INK, RED, YELLOW
from .pieces import board, chalk, icon, lettering, tile
from .video import LOGO, paste_c


def route(keys, game, episode, landing=30):
    n = len(keys)
    target = keys.index(game)
    extra = int.from_bytes(hashlib.blake2s(str(episode).encode(), digest_size=4).digest(), "big") % n
    steps = n - 1 + extra
    # Reserve the last six frames for the final step, even on the longest route.
    times = [round((landing - 6) * (i / (steps - 1)) ** 1.26) for i in range(steps)] + [landing]
    return tuple((f, (target - steps + i) % n) for i, f in enumerate(times))


@lru_cache(2)
def sign(logo_path=LOGO):
    im = board().copy()
    d = ImageDraw.Draw(im)
    lettering(im, "حكم القهاوي", 939, 323, 132, CREAM, 582, True, True)
    lettering(im, "اللعب على المشاريب", 933, 436, 35, BRASS, 575, right=True)
    if logo_path.exists():
        with Image.open(logo_path) as src:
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


@lru_cache(1)
def cursor():
    obj = tile(122, 107, BRASS).copy()
    d = ImageDraw.Draw(obj)
    d.line((6, 6, 116, 6), YELLOW, 3)
    paste_c(obj, icon("odd", INK), 61, 53, 0.88)
    return obj.rotate(-4, expand=True, resample=Image.Resampling.BICUBIC)
