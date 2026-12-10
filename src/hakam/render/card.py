"""«من اللاعب؟» card: the حكم القهاوي look (green stripes, brass sign, Cairo/Rakkas) with a club
path that lays itself out for 1-12 clubs (snake rows, right to left first).

Card(ep) works from an episode dict (see episode.py); every asset path in it is absolute.
"""
from __future__ import annotations

import functools
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from ..config import FONT_DIR
from . import ar_text as T

W, H = 1080, 1920
GREEN = (13, 58, 45); GREEN2 = (11, 52, 40); GREENL = (21, 87, 65); DEEP = (6, 28, 21)
BRASS = (217, 164, 65); BRASSD = (184, 134, 46)
RED = (193, 39, 45); YELLOW = (242, 193, 78); CREAM = (247, 240, 223); INK = (34, 26, 15)
STEAL = (35, 140, 96); GREY = (150, 150, 140)
CAIRO = str(FONT_DIR / "Cairo.ttf"); RAKKAS = str(FONT_DIR / "Rakkas.ttf")

ARDIG = "٠١٢٣٤٥٦٧٨٩"
DIFF_AR = {"easy": "سهل", "medium": "متوسط", "hard": "صعب"}
DIFF_COL = {"easy": STEAL, "medium": YELLOW, "hard": RED}
DIFF_TCOL = {"easy": CREAM, "medium": INK, "hard": CREAM}


def ar_num(n) -> str:
    return "".join(ARDIG[int(c)] if c.isdigit() else c for c in str(n))


def txt(base, xy, s, px, w=700, col=CREAM, anchor="mm", rtl=True, font=CAIRO, soff=5):
    return T.blit(base, xy, font, s, px, w, col, rtl=rtl, anchor=anchor, soff=soff)


@functools.lru_cache(maxsize=1)
def stripes() -> Image.Image:
    img = Image.new("RGB", (W, H), GREEN); d = ImageDraw.Draw(img); band = 80
    for i in range(-H, W + H, band * 2):
        d.polygon([(i, 0), (i + band, 0), (i + band + H, H), (i + H, H)], fill=GREEN2)
    v = Image.new("L", (W, H), 0)
    ImageDraw.Draw(v).ellipse([-W * 0.35, -H * 0.2, W * 1.35, H * 1.2], fill=255)
    v = v.filter(ImageFilter.GaussianBlur(220))
    return Image.composite(img, Image.new("RGB", (W, H), DEEP), v)


def cover_crop(img: Image.Image, w: int, h: int) -> Image.Image:
    iw, ih = img.size; s = max(w / iw, h / ih)
    img = img.resize((int(iw * s) + 1, int(ih * s) + 1), Image.LANCZOS)
    iw, ih = img.size
    return img.crop(((iw - w) // 2, 0, (iw - w) // 2 + w, h))   # keep the top: faces sit high


def row_split(n: int) -> list[int]:
    """Clubs per row: up to 4 in one row, then balanced rows (5 -> 3+2, 7 -> 4+3, 9 -> 3+3+3)."""
    rows = max(1, math.ceil(n / 4))
    base, extra = divmod(n, rows)
    return [base + (1 if r < extra else 0) for r in range(rows)]


class Card:
    # coin sprite geometry (unscaled)
    COIN = 160; LOGO = 108
    SPR_W, SPR_H, SCX, SCY = 260, 360, 130, 150

    def __init__(self, ep: dict):
        self.ep = ep
        self.career = ep["career"]
        n = len(self.career)
        if not 1 <= n <= 12:
            raise ValueError(f"career must have 1-12 clubs, got {n}")
        self.rows = row_split(n)
        if len(self.rows) == 1:
            self.PW, self.PH, self.PCY = 400, 470, 990
            self.row_y, self.scale, self.step = [1500], 1.0, 250
        elif len(self.rows) == 2:
            self.PW, self.PH, self.PCY = 400, 470, 1000
            self.row_y, self.scale, self.step = [1345, 1610], 1.0, 250
        else:
            self.PW, self.PH, self.PCY = 340, 400, 965
            self.row_y, self.scale, self.step = [1290, 1475, 1660], 0.72, 215
        self.PCX = W // 2
        self._pos = self._layout()

    # ---- layout -----------------------------------------------------------------------------
    def _layout(self) -> list[tuple[int, int]]:
        pos = []
        for r, k in enumerate(self.rows):
            xs = [int(W / 2 + ((k - 1) / 2 - j) * self.step) for j in range(k)]   # right -> left
            if r % 2 == 1:
                xs = xs[::-1]                                                      # snake back
            pos += [(x, self.row_y[r]) for x in xs]
        return pos

    def coin_pos(self, i: int) -> tuple[int, int]:
        return self._pos[i]

    def _row_of(self, i: int) -> int:
        acc = 0
        for r, k in enumerate(self.rows):
            acc += k
            if i < acc:
                return r
        return len(self.rows) - 1

    # ---- connectors -------------------------------------------------------------------------
    @staticmethod
    def _dot(d, x, y, r, col=BRASS):
        d.ellipse([x - r, y - r, x + r, y + r], fill=col + (255,), outline=INK + (255,), width=2)

    def _line(self, d, p0, p1):
        r = max(4, int(6 * self.scale)); gap = 34 * self.scale
        (x0, y0), (x1, y1) = p0, p1
        n = max(1, int(math.hypot(x1 - x0, y1 - y0) // gap))
        for k in range(1, n):
            t = k / n
            self._dot(d, x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, r)

    def _curve(self, d, p0, p1, side):
        r = max(4, int(6 * self.scale)); gap = 30 * self.scale; bulge = 150 * self.scale
        (x0, y0), (x1, y1) = p0, p1
        cx = (min(x0, x1) - bulge) if side == "left" else (max(x0, x1) + bulge)
        cy = (y0 + y1) / 2
        pts = []
        for k in range(27):
            t = k / 26; mt = 1 - t
            pts.append((mt * mt * x0 + 2 * mt * t * cx + t * t * x1, mt * mt * y0 + 2 * mt * t * cy + t * t * y1))
        acc, last = 0.0, pts[0]
        for x, y in pts[1:]:
            acc += math.hypot(x - last[0], y - last[1])
            if acc >= gap:
                self._dot(d, x, y, r); acc = 0.0
            last = (x, y)

    def draw_connectors(self, d, upto: int):
        """Draw the path between coin a and a+1 whenever a+1 <= upto."""
        for a in range(min(upto, len(self.career) - 1)):
            b = a + 1
            ra, rb = self._row_of(a), self._row_of(b)
            if ra == rb:
                self._line(d, self.coin_pos(a), self.coin_pos(b))
            else:
                self._curve(d, self.coin_pos(a), self.coin_pos(b), "left" if ra % 2 == 0 else "right")

    # ---- coins ------------------------------------------------------------------------------
    @functools.lru_cache(maxsize=None)
    def logo(self, path: str, box: int) -> Image.Image:
        im = Image.open(path).convert("RGBA")
        im.thumbnail((box, box), Image.LANCZOS)
        return im

    @functools.lru_cache(maxsize=None)
    def coin_sprite(self, i: int) -> Image.Image:
        c = self.career[i]; r = self.COIN // 2
        s = Image.new("RGBA", (self.SPR_W, self.SPR_H), (0, 0, 0, 0)); dd = ImageDraw.Draw(s)
        x, y = self.SCX, self.SCY
        dd.ellipse([x - r, y - r, x + r, y + r], fill=CREAM + (255,), outline=INK + (255,), width=7)
        dd.ellipse([x - r + 7, y - r + 7, x + r - 7, y + r - 7], outline=BRASS + (255,), width=6)
        lg = self.logo(c["crest"], self.LOGO)
        s.alpha_composite(lg, (x - lg.width // 2, y - lg.height // 2))
        nb = 25
        dd.ellipse([x + r - nb - 4, y - r - 4, x + r + nb - 4, y - r - 4 + 2 * nb],
                   fill=RED + (255,), outline=CREAM + (255,), width=4)
        txt(s, (x + r - 4, y - r - 4 + nb), ar_num(i + 1), 28, 900, CREAM, rtl=False, soff=0)
        txt(s, (x, y + r + 36), ar_num(c["year"]), 36, 900, CREAM, rtl=False, soff=4)
        if c.get("loan"):
            pw, ph = 110, 42; py = y + r + 78
            dd.rounded_rectangle([x - pw // 2, py - ph // 2, x + pw // 2, py + ph // 2], radius=16,
                                 fill=BRASSD + (255,), outline=INK + (255,), width=4)
            txt(s, (x, py), "إعارة", 25, 800, CREAM, soff=0)
        if self.scale != 1.0:
            s = s.resize((int(self.SPR_W * self.scale), int(self.SPR_H * self.scale)), Image.LANCZOS)
        return s

    def place_coin(self, base, i, pop=1.0):
        spr = self.coin_sprite(i); cx, cy = self.coin_pos(i)
        sx, sy = self.SCX * self.scale, self.SCY * self.scale
        if pop != 1.0:
            spr = spr.resize((max(1, int(spr.width * pop)), max(1, int(spr.height * pop))), Image.LANCZOS)
            sx, sy = sx * pop, sy * pop
        base.alpha_composite(spr, (int(cx - sx), int(cy - sy)))

    # ---- photo window -----------------------------------------------------------------------
    def _frame(self, photo: Image.Image) -> Image.Image:
        PW, PH = self.PW, self.PH
        win = Image.new("RGBA", (PW + 80, PH + 80), (0, 0, 0, 0)); dw = ImageDraw.Draw(win)
        m = Image.new("L", (PW, PH), 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, PW, PH], radius=40, fill=255)
        win.paste(photo.convert("RGBA"), (40, 40), m)
        dw.rounded_rectangle([40, 40, 40 + PW, 40 + PH], radius=40, outline=BRASS + (255,), width=13)
        dw.rounded_rectangle([26, 26, 54 + PW, 54 + PH], radius=46, outline=INK + (255,), width=7)
        return win

    def _placeholder(self) -> Image.Image:
        """No usable photo: a dark smoky panel (the question mark sits on top)."""
        g = Image.new("RGB", (self.PW, self.PH), (24, 40, 34))
        ImageDraw.Draw(g).ellipse([self.PW * .2, self.PH * .12, self.PW * .8, self.PH * .55], fill=(70, 82, 74))
        ImageDraw.Draw(g).ellipse([self.PW * .02, self.PH * .5, self.PW * .98, self.PH * 1.3], fill=(62, 74, 66))
        return g.filter(ImageFilter.GaussianBlur(30))

    @functools.lru_cache(maxsize=None)
    def photo_blurred(self) -> Image.Image:
        if not self.ep.get("photo"):
            return self._frame(self._placeholder())
        photo = cover_crop(Image.open(self.ep["photo"]).convert("RGB"), self.PW, self.PH)
        photo = photo.filter(ImageFilter.GaussianBlur(26))
        small = photo.resize((self.PW // 22, self.PH // 22), Image.BILINEAR)
        photo = Image.blend(photo, small.resize((self.PW, self.PH), Image.NEAREST), 0.45)
        return self._frame(photo.point(lambda p: int(p * 0.82)))

    @functools.lru_cache(maxsize=None)
    def photo_reveal(self) -> Image.Image:
        """The player's own photo, sharp. Players without one are skipped before a reel is built
        (config.yaml -> photo); the crest is only a last resort for a reel built by hand."""
        if self.ep.get("photo"):
            return self._frame(cover_crop(Image.open(self.ep["photo"]).convert("RGB"), self.PW, self.PH))
        panel = Image.new("RGB", (self.PW, self.PH), CREAM)
        lg = self.logo(self.career[-1]["crest"], int(min(self.PW, self.PH) * 0.62))
        panel.paste(lg, ((self.PW - lg.width) // 2, (self.PH - lg.height) // 2), lg)
        return self._frame(panel)

    # ---- badges -----------------------------------------------------------------------------
    @functools.lru_cache(maxsize=None)
    def difficulty_badge(self) -> Image.Image:
        diff = self.ep.get("difficulty", "medium")
        lbl = f"المستوى: {DIFF_AR[diff]}"
        return self._pill(lbl, 38, DIFF_COL[diff], DIFF_TCOL[diff])

    @functools.lru_cache(maxsize=None)
    def hint_badge(self) -> Image.Image:
        """Halfway hint: position + nationality flag."""
        lbl = f"تلميح: {self.ep.get('position_ar') or 'لاعب كرة'}"
        f = 38; tw = T.width(CAIRO, lbl, f, 900)
        flag = None
        if self.ep.get("flag") and Path(self.ep["flag"]).exists():
            flag = Image.open(self.ep["flag"]).convert("RGBA")
            flag.thumbnail((64, 44), Image.LANCZOS)
        fw = flag.width + 22 if flag else 0
        bw, bh = tw + 70 + fw, 74
        img = Image.new("RGBA", (bw + 16, bh + 16), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
        d.rounded_rectangle([8, 8, 8 + bw, 8 + bh], radius=22, fill=CREAM + (255,), outline=INK + (255,), width=5)
        T.blit(img, (8 + 35 + fw + tw // 2, 8 + bh // 2), CAIRO, lbl, f, 900, INK, anchor="mm", shadow=None)
        if flag:
            fx, fy = 8 + 30, 8 + (bh - flag.height) // 2
            d.rectangle([fx - 3, fy - 3, fx + flag.width + 2, fy + flag.height + 2], fill=INK + (255,))
            img.alpha_composite(flag, (fx, fy))
        return img

    @staticmethod
    def _pill(lbl, f, fill, tc, outline=INK, pad=70, bh=74, radius=22):
        tw = T.width(CAIRO, lbl, f, 900); bw = tw + pad
        img = Image.new("RGBA", (bw + 16, bh + 16), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
        d.rounded_rectangle([8, 8, 8 + bw, 8 + bh], radius=radius, fill=fill + (255,), outline=outline + (255,), width=5)
        T.blit(img, (8 + bw // 2, 8 + bh // 2), CAIRO, lbl, f, 900, tc, anchor="mm", soff=0)
        return img

    BADGE_Y = 690

    # ---- static layer -----------------------------------------------------------------------
    @functools.lru_cache(maxsize=None)
    def static(self, with_badge: bool = True) -> Image.Image:
        base = stripes().convert("RGBA"); d = ImageDraw.Draw(base)
        txt(base, (W // 2, 110), "حكم القهاوي", 42, 900, BRASS, soff=4)
        sw, sh = 880, 430; scy = 400; x0, y0 = W // 2 - sw // 2, scy - sh // 2
        d.rectangle([x0 - 14, y0 - 14, x0 + sw + 14, y0 + sh + 14], outline=BRASSD, width=8)
        d.rectangle([x0, y0, x0 + sw, y0 + sh], fill=GREENL, outline=BRASS, width=6)
        txt(base, (W // 2, y0 + 62), "صفّارة  •  شاي  •  كوتشينة", 36, 700, BRASS, soff=3)
        txt(base, (W // 2, y0 + 218), "من اللاعب؟", 150, None, BRASS, font=RAKKAS, soff=7)
        txt(base, (W // 2, y0 + 372), "خمّن اللاعب من مسيرته الكروية", 44, 900, CREAM, soff=4)
        if with_badge:
            b = self.difficulty_badge()
            base.alpha_composite(b, (W // 2 - b.width // 2, self.BADGE_Y - b.height // 2))
        win = self.photo_blurred()
        base.alpha_composite(win, (self.PCX - win.width // 2, self.PCY - win.height // 2))
        return base

    def full(self, with_badge: bool = True) -> Image.Image:
        base = self.static(with_badge).copy(); d = ImageDraw.Draw(base)
        self.draw_connectors(d, len(self.career) - 1)
        for i in range(len(self.career)):
            self.place_coin(base, i)
        return base

    def cover(self) -> Image.Image:
        """Thumbnail / Reels cover: the whole puzzle with a big question mark."""
        base = self.full()
        txt(base, (self.PCX, self.PCY), "؟", 260, None, CREAM, font=RAKKAS, soff=8)
        return base.convert("RGB")
