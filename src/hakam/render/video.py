"""Shared Arabic glyphs and compositing for the café board."""
import functools
from PIL import Image
from ..config import ROOT
from . import ar_text as T
from .card import RAKKAS

LOGO = ROOT / "assets" / "Logo-Grass.png"


@functools.lru_cache(maxsize=220)
def glyph(text, px, col, font=RAKKAS, wght=None, rtl=True):
    img, _, _ = T.render(font, text, px, wght, col, rtl)
    return img


def paste_c(base, img, cx, cy, scale=1.0, opacity=1.0, sx=None):
    sy = scale
    sx = scale if sx is None else sx
    if sx != 1.0 or sy != 1.0:
        img = img.resize((max(1, int(img.width * sx)), max(1, int(img.height * sy))), Image.LANCZOS)
    if opacity < 1.0:
        img = img.copy()
        img.putalpha(img.split()[3].point(lambda p: int(p * opacity)))
    base.alpha_composite(img, (int(cx - img.width / 2), int(cy - img.height / 2)))
