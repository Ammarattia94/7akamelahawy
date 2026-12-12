"""Building blocks shared by the newer games (مين الغريب؟، خمّن النادي): header plate, player tile,
countdown ring, one-line labels."""
from __future__ import annotations

import functools
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance

from . import ar_text as T
from .card import (BRASS, BRASSD, CAIRO, CREAM, GREENL, INK, RAKKAS, RED, STEAL, H, W, ar_num, circle_mask,
                   cover_crop, stripes, txt)
from .video import clamp, glyph, paste_c


@functools.lru_cache(maxsize=None)
def header(title: str, subtitle: str) -> Image.Image:
    base = stripes().convert("RGBA"); d = ImageDraw.Draw(base)
    txt(base, (W // 2, 190), "حكم القهاوي  •  صفّارة • شاي • كوتشينة", 34, 800, BRASS, soff=3)
    pw, ph = 800, 190; x0, y0 = W // 2 - pw // 2, 330 - ph // 2
    d.rectangle([x0 - 12, y0 - 12, x0 + pw + 12, y0 + ph + 12], outline=BRASSD, width=7)
    d.rectangle([x0, y0, x0 + pw, y0 + ph], fill=GREENL, outline=BRASS, width=5)
    txt(base, (W // 2, y0 + 78), title, 112, None, BRASS, font=RAKKAS, soff=6)
    txt(base, (W // 2, y0 + 158), subtitle, 38, 900, CREAM, soff=4)
    return base


def ring_photo(src: Image.Image | None, d: int, rim=BRASS) -> Image.Image:
    pad = max(10, d // 18)
    out = Image.new("RGBA", (d + 2 * pad, d + 2 * pad), (0, 0, 0, 0)); dd = ImageDraw.Draw(out)
    dd.ellipse([2, 6, d + 2 * pad - 2, d + 2 * pad + 2], fill=(0, 0, 0, 80))
    dd.ellipse([0, 0, d + 2 * pad - 1, d + 2 * pad - 1], fill=INK + (255,))
    dd.ellipse([4, 4, d + 2 * pad - 5, d + 2 * pad - 5], fill=rim + (255,))
    img = cover_crop(src, d, d) if src is not None else Image.new("RGB", (d, d), GREENL)
    out.paste(img.convert("RGBA"), (pad, pad), circle_mask(d))
    return out


def load_photo(ep: dict) -> Image.Image | None:
    p = ep.get("photo")
    return Image.open(p).convert("RGB") if p and Path(p).exists() else None


def fit_px(font, text, px, wght, max_w, floor):
    while T.width(font, text, px, wght) > max_w and px > floor:
        px -= 2
    return px


def player_tile(ep: dict, w: int, d: int, tag: int | None = None, name_px: int = 50,
                mono: bool = False) -> Image.Image:
    """Round photo + Arabic name on a dark card; optional red number tag (١، ٢ ...).
    mono: black-and-white photo, so a shirt can't give a club away."""
    pad = max(10, d // 18)
    h = d + 2 * pad + 96
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0)); dd = ImageDraw.Draw(img)
    dd.rounded_rectangle([4, d // 4, w - 4, h - 4], radius=30, fill=(8, 40, 30, 235),
                         outline=BRASSD + (255,), width=5)
    ph = load_photo(ep)
    if mono and ph is not None:
        a = ph.convert("RGBA").split()[3]
        ph = ph.convert("L").convert("RGBA"); ph.putalpha(a)
    rp = ring_photo(ph, d)
    img.alpha_composite(rp, (w // 2 - rp.width // 2, 0))
    name = ep.get("name_ar") or ep.get("name_en", "")
    px = fit_px(RAKKAS, name, name_px, None, w - 36, 30)
    T.blit(img, (w // 2, d + 2 * pad + 44), RAKKAS, name, px, None, BRASS, anchor="mm", soff=4)
    if tag is not None:
        tx, ty = w // 2 + d // 2, 30
        dd.ellipse([tx - 32, ty - 32, tx + 32, ty + 32], fill=RED + (255,), outline=CREAM + (255,), width=4)
        T.blit(img, (tx, ty), CAIRO, ar_num(tag), 38, 900, CREAM, anchor="mm", rtl=False, soff=0)
    return img


def dimmed(img: Image.Image) -> Image.Image:
    a = img.split()[3]
    out = ImageEnhance.Brightness(ImageEnhance.Color(img.convert("RGB")).enhance(0.15)).enhance(0.45).convert("RGBA")
    out.putalpha(a)
    return out


@functools.lru_cache(maxsize=None)
def label(text: str, px: int = 40, col=CREAM, font=CAIRO, wght=900, w: int = 900, h: int = 80) -> Image.Image:
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    T.blit(img, (w // 2, h // 2), font, text, px, wght, col, anchor="mm", soff=3)
    return img


def countdown(base, cx, cy, R, el, total, show_number=True, number_px=120):
    """Ring that empties as the seconds run out: green, then brass, red for the last three."""
    el = clamp(el, 0, total); left = total - int(el) if el < total else 0
    col = STEAL if left > 6 else (BRASS if left > 3 else RED)
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    if show_number:
        d.ellipse([cx - R + 14, cy - R + 14, cx + R - 14, cy + R - 14], fill=(6, 28, 21, 200))
    box = [cx - R, cy - R, cx + R, cy + R]
    d.arc(box, 0, 360, fill=(255, 255, 255, 45), width=18)
    frac = 1 - el / total
    if frac > 0:
        d.arc(box, -90, -90 + 360 * frac, fill=col + (255,), width=20)
        ang = math.radians(-90 + 360 * frac)
        hx, hy = cx + R * math.cos(ang), cy + R * math.sin(ang)
        d.ellipse([hx - 15, hy - 15, hx + 15, hy + 15], fill=CREAM + (255,), outline=INK + (255,), width=3)
    base.alpha_composite(ov)
    if show_number:
        sub = el - int(el); pop = 1.0 + 0.14 * (1 - clamp(sub * 4)) if el < total else 1.0
        paste_c(base, glyph(ar_num(left), number_px, CREAM, rtl=False), cx, cy - 6, scale=pop)


def flash(base, p, alpha=150):
    if p < 1:
        base.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, int(alpha * (1 - p)))))


def fade_out(base, p):
    if p > 0:
        base.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, int(255 * p))))


# ---- covers -------------------------------------------------------------------------------------
# The profile grid shows y 240-1680 of a reel cover and the feed y 285-1635: everything lives inside
# y 300-1600, with the game's own colour on the side bars so the grid reads which game is which.
COVER_BOX = (90, 575, 990, 1405)              # x0, y0, x1, y1 for the game's picture


def tone_bg(ep: dict | None) -> Image.Image:
    from PIL import ImageFilter, ImageOps
    from .card import DEEP
    src = load_photo(ep) if ep else None
    if src is None:
        return stripes().convert("RGBA")
    g = cover_crop(src, W // 4, H // 4, top_bias=0.1).convert("L")
    g = ImageOps.autocontrast(g, cutoff=2).filter(ImageFilter.GaussianBlur(9)).resize((W, H), Image.LANCZOS)
    tone = ImageOps.colorize(g, black=DEEP, mid=(20, 78, 58), white=(150, 118, 60)).convert("RGBA")
    tone = Image.blend(tone, stripes().convert("RGBA"), 0.35)
    tone.alpha_composite(Image.new("RGBA", (W, H), DEEP + (110,)))
    return tone


def game_cover(title: str, subtitle: str, content: Image.Image, pills: list[tuple[str, tuple, tuple]],
               accent: tuple, bg_ep: dict | None = None) -> Image.Image:
    from .card import Card
    base = tone_bg(bg_ep); d = ImageDraw.Draw(base)
    d.rectangle([0, 0, 16, H], fill=accent + (255,)); d.rectangle([W - 17, 0, W, H], fill=accent + (255,))
    tpx = fit_px(RAKKAS, title, 180, None, 880, 110)
    txt(base, (W // 2, 390), title, tpx, None, BRASS, font=RAKKAS, soff=8)
    spx = fit_px(CAIRO, subtitle, 50, 900, 900, 34)
    txt(base, (W // 2, 512), subtitle, spx, 900, CREAM, soff=5)
    x0, y0, x1, y1 = COVER_BOX
    bb = content.getbbox() or (0, 0, content.width, content.height)
    content = content.crop(bb)
    k = min((x1 - x0) / content.width, (y1 - y0) / content.height, 1.25)
    content = content.resize((int(content.width * k), int(content.height * k)), Image.LANCZOS)
    base.alpha_composite(content, ((x0 + x1) // 2 - content.width // 2, (y0 + y1) // 2 - content.height // 2))
    imgs = [Card._pill(t, 50, f, c, bh=92, pad=80) for t, f, c in pills]
    gap = 30; total = sum(i.width for i in imgs) + gap * (len(imgs) - 1); x = W // 2 + total // 2
    for im in imgs:                                            # right to left
        x -= im.width
        base.alpha_composite(im, (x, 1478 - im.height // 2))
        x -= gap
    txt(base, (W // 2, 1575), "حكم القهاوي  •  صفّارة • شاي • كوتشينة", 36, 800, BRASS, soff=3)
    return base.convert("RGB")
