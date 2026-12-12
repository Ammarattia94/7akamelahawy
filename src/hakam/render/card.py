"""«من اللاعب؟» card, layout v2: the حكم القهاوي look (green stripes, brass, Cairo/Rakkas) organised
for a phone screen inside Instagram.

Instagram draws over parts of a reel: its top bar (y < 150), the caption/username/audio
(y > 1540) and the like/comment/share column (x > 930 between y 1050 and 1540). Everything
that matters stays out of those zones:

    150-520    header: brand, compact title plate, level badge (flips to the hint)
    560-1150   the clubs, the puzzle itself: a grid of big coins, 3 per row (4 for 10+ clubs),
               snaking right to left first, with the join year under each coin
    1150-1540  the mystery: a round blurred photo with the counter ring around it

Card(ep) works from an episode dict (see episode.py); every asset path in it is absolute.
"""
from __future__ import annotations

import functools
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageOps

from ..config import FONT_DIR
from . import ar_text as T

W, H = 1080, 1920
GREEN = (13, 58, 45); GREEN2 = (11, 52, 40); GREENL = (21, 87, 65); DEEP = (6, 28, 21)
BRASS = (217, 164, 65); BRASSD = (184, 134, 46)
RED = (193, 39, 45); YELLOW = (242, 193, 78); CREAM = (247, 240, 223); INK = (34, 26, 15)
STEAL = (35, 140, 96); GREY = (150, 150, 140)
CAIRO = str(FONT_DIR / "Cairo.ttf"); RAKKAS = str(FONT_DIR / "Rakkas.ttf")

SAFE_TOP, SAFE_BOTTOM = 150, 1540          # Instagram's top bar / caption area
BUTTONS_X, BUTTONS_Y = 930, 1050           # like/comment/share column: x > 930 below y 1050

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


def cover_crop(img: Image.Image, w: int, h: int, top_bias: float = 0.0) -> Image.Image:
    """Fill w x h; top_bias 0 keeps the top (faces sit high in portraits)."""
    iw, ih = img.size; s = max(w / iw, h / ih)
    img = img.resize((int(iw * s) + 1, int(ih * s) + 1), Image.LANCZOS)
    iw, ih = img.size
    y0 = int((ih - h) * top_bias)
    return img.crop(((iw - w) // 2, y0, (iw - w) // 2 + w, y0 + h))


def grid_rows(n: int) -> list[int]:
    """Clubs per row: 3 columns (4 when there are 10-12 clubs), rows balanced, fuller rows first.
    4 -> 2+2, 5 -> 3+2, 7 -> 3+2+2, 10 -> 4+3+3."""
    cols = 3 if n <= 9 else 4
    rows = max(1, math.ceil(n / cols))
    base, extra = divmod(n, rows)
    return [base + (1 if r < extra else 0) for r in range(rows)]


row_split = grid_rows   # older name, kept for callers


def circle_mask(d: int) -> Image.Image:
    m = Image.new("L", (d * 4, d * 4), 0)
    ImageDraw.Draw(m).ellipse([0, 0, d * 4 - 1, d * 4 - 1], fill=255)
    return m.resize((d, d), Image.LANCZOS)


class Card:
    COIN = 160; LOGO = 112
    SPR_W, SPR_H, SCX, SCY = 240, 300, 120, 110       # coin sprite canvas, coin centre inside it

    # header
    BRAND_Y, TITLE_Y, BADGE_Y = 190, 330, 478
    CLUBS_TOP = 560

    def __init__(self, ep: dict):
        self.ep = ep
        self.career = ep["career"]
        n = len(self.career)
        if not 1 <= n <= 12:
            raise ValueError(f"career must have 1-12 clubs, got {n}")
        self.rows = grid_rows(n)
        cols = max(self.rows)
        if len(self.rows) <= 2:
            self.scale, self.row_gap = 1.0, 240
        else:
            self.scale, self.row_gap = (0.86 if cols == 3 else 0.8), 200
        self.step = 290 if cols <= 3 else 210        # 4 across stays left of the like/comment column
        first = self.CLUBS_TOP + int(110 * self.scale)
        if len(self.rows) == 1:
            first += 70
        self.row_y = [first + r * self.row_gap for r in range(len(self.rows))]
        clubs_bottom = self.row_y[-1] + int(140 * self.scale)
        # the round mystery photo fills the space between the clubs and the caption area
        room = SAFE_BOTTOM - 30 - clubs_bottom
        self.D = max(260, min(400, room - 90))           # photo diameter
        self.PCX = W // 2
        self.PCY = clubs_bottom + (room - 40) // 2 + 10
        self.PW = self.PH = self.D                       # kept for callers that size things off the window
        self.RING_R = self.D // 2 + 26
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

    @property
    def clubs_bottom(self) -> int:
        return self.row_y[-1] + int(140 * self.scale)

    # ---- connectors -------------------------------------------------------------------------
    @staticmethod
    def _dot(d, x, y, r, col=BRASS):
        d.ellipse([x - r, y - r, x + r, y + r], fill=col + (255,), outline=INK + (255,), width=2)

    def _line(self, d, p0, p1):
        r = 5; gap = 30
        (x0, y0), (x1, y1) = p0, p1
        n = max(1, int(math.hypot(x1 - x0, y1 - y0) // gap))
        for k in range(1, n):
            t = k / n
            self._dot(d, x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, r)

    def _curve(self, d, p0, p1, side):
        r = 5; gap = 28; bulge = 120 * self.scale
        (x0, y0), (x1, y1) = p0, p1
        cx = (min(x0, x1) - bulge) if side == "left" else (max(x0, x1) + bulge)
        cy = (y0 + y1) / 2
        pts = []
        for k in range(41):
            t = k / 40; mt = 1 - t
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

    def _scaled(self, s: Image.Image) -> Image.Image:
        if self.scale == 1.0:
            return s
        return s.resize((int(self.SPR_W * self.scale), int(self.SPR_H * self.scale)), Image.LANCZOS)

    @functools.lru_cache(maxsize=None)
    def coin_sprite(self, i: int) -> Image.Image:
        """Coin with the crest, a red order number, the join year below and, for a loan,
        a brass ribbon across the bottom of the coin (keeps rows compact)."""
        c = self.career[i]; r = self.COIN // 2
        s = Image.new("RGBA", (self.SPR_W, self.SPR_H), (0, 0, 0, 0)); dd = ImageDraw.Draw(s)
        x, y = self.SCX, self.SCY
        dd.ellipse([x - r + 4, y - r + 8, x + r + 4, y + r + 8], fill=(0, 0, 0, 70))          # soft shadow
        dd.ellipse([x - r, y - r, x + r, y + r], fill=CREAM + (255,), outline=INK + (255,), width=7)
        dd.ellipse([x - r + 7, y - r + 7, x + r - 7, y + r - 7], outline=BRASS + (255,), width=6)
        lg = self.logo(c["crest"], self.LOGO)
        s.alpha_composite(lg, (x - lg.width // 2, y - lg.height // 2 - (6 if c.get("loan") else 0)))
        nb = 24
        bx, by = x + r - 10, y - r + 10
        dd.ellipse([bx - nb, by - nb, bx + nb, by + nb], fill=RED + (255,), outline=CREAM + (255,), width=4)
        txt(s, (bx, by), ar_num(i + 1), 27, 900, CREAM, rtl=False, soff=0)
        if c.get("loan"):
            pw, ph = 100, 34; py = y + r - 14
            dd.rounded_rectangle([x - pw // 2, py - ph // 2, x + pw // 2, py + ph // 2], radius=14,
                                 fill=BRASSD + (255,), outline=INK + (255,), width=3)
            txt(s, (x, py), "إعارة", 23, 800, CREAM, soff=0)
        txt(s, (x, y + r + 34), ar_num(c["year"]), 38, 900, CREAM, rtl=False, soff=4)
        return self._scaled(s)

    @functools.lru_cache(maxsize=None)
    def slot_sprite(self) -> Image.Image:
        """An empty place on the path, before its club is revealed."""
        r = self.COIN // 2
        s = Image.new("RGBA", (self.SPR_W, self.SPR_H), (0, 0, 0, 0)); dd = ImageDraw.Draw(s)
        x, y = self.SCX, self.SCY
        dd.ellipse([x - r, y - r, x + r, y + r], fill=(10, 40, 31, 200), outline=BRASSD + (150,), width=5)
        txt(s, (x, y), "؟", 70, None, (120, 105, 70), font=RAKKAS, soff=0)
        return self._scaled(s)

    def _paste_sprite(self, base, spr, i, pop=1.0):
        cx, cy = self.coin_pos(i)
        sx, sy = self.SCX * self.scale, self.SCY * self.scale
        if pop != 1.0:
            spr = spr.resize((max(1, int(spr.width * pop)), max(1, int(spr.height * pop))), Image.LANCZOS)
            sx, sy = sx * pop, sy * pop
        base.alpha_composite(spr, (int(cx - sx), int(cy - sy)))

    def place_coin(self, base, i, pop=1.0):
        self._paste_sprite(base, self.coin_sprite(i), i, pop)

    def place_slot(self, base, i):
        self._paste_sprite(base, self.slot_sprite(), i)

    # ---- photo ------------------------------------------------------------------------------
    def _photo(self) -> Image.Image | None:
        p = self.ep.get("photo")
        return Image.open(p).convert("RGB") if p and Path(p).exists() else None

    def _ring_frame(self, img: Image.Image, d: int) -> Image.Image:
        """Round photo with the ink + brass rim."""
        pad = 16
        out = Image.new("RGBA", (d + 2 * pad, d + 2 * pad), (0, 0, 0, 0)); dd = ImageDraw.Draw(out)
        dd.ellipse([2, 6, d + 2 * pad - 2, d + 2 * pad + 2], fill=(0, 0, 0, 80))
        dd.ellipse([0, 0, d + 2 * pad - 1, d + 2 * pad - 1], fill=INK + (255,))
        dd.ellipse([5, 5, d + 2 * pad - 6, d + 2 * pad - 6], fill=BRASS + (255,))
        out.paste(img.convert("RGBA"), (pad, pad), circle_mask(d))
        return out

    @functools.lru_cache(maxsize=None)
    def photo_blurred(self) -> Image.Image:
        """The mystery face: a soft brass-and-green duotone silhouette, not a pixel mosaic."""
        d = self.D
        src = self._photo()
        if src is None:
            g = Image.new("L", (d, d), 40)
            ImageDraw.Draw(g).ellipse([d * .28, d * .14, d * .72, d * .58], fill=130)
            ImageDraw.Draw(g).ellipse([d * .05, d * .55, d * .95, d * 1.3], fill=110)
        else:
            g = cover_crop(src, d, d).convert("L")
        g = ImageOps.autocontrast(g, cutoff=2).filter(ImageFilter.GaussianBlur(d / 18))
        tone = ImageOps.colorize(g, black=(8, 34, 26), mid=(46, 92, 70), white=(214, 170, 92))
        return self._ring_frame(tone.filter(ImageFilter.GaussianBlur(d / 40)), d)

    @functools.lru_cache(maxsize=None)
    def photo_reveal(self, d: int = 470) -> Image.Image:
        """The player's own photo, sharp and big. Players without one are skipped before a reel is
        built (config.yaml -> photo); the crest is only a last resort for a reel built by hand."""
        src = self._photo()
        if src is not None:
            img = cover_crop(src, d, d).filter(ImageFilter.UnsharpMask(radius=2, percent=60, threshold=2))
        else:
            img = Image.new("RGB", (d, d), CREAM)
            lg = self.logo(self.career[-1]["crest"], int(d * 0.6))
            img.paste(lg, ((d - lg.width) // 2, (d - lg.height) // 2), lg)
        return self._ring_frame(img, d)

    # ---- badges -----------------------------------------------------------------------------
    @staticmethod
    def _pill(lbl, f, fill, tc, outline=INK, pad=70, bh=74, radius=22):
        tw = T.width(CAIRO, lbl, f, 900); bw = tw + pad
        img = Image.new("RGBA", (bw + 16, bh + 16), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
        d.rounded_rectangle([8, 8, 8 + bw, 8 + bh], radius=radius, fill=fill + (255,), outline=outline + (255,), width=5)
        T.blit(img, (8 + bw // 2, 8 + bh // 2), CAIRO, lbl, f, 900, tc, anchor="mm", soff=0)
        return img

    @functools.lru_cache(maxsize=None)
    def difficulty_badge(self) -> Image.Image:
        diff = self.ep.get("difficulty", "medium")
        return self._pill(f"المستوى: {DIFF_AR[diff]}", 38, DIFF_COL[diff], DIFF_TCOL[diff])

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

    # ---- layers -----------------------------------------------------------------------------
    @functools.lru_cache(maxsize=None)
    def header(self) -> Image.Image:
        """Background + brand + compact title plate (no badge)."""
        base = stripes().convert("RGBA"); d = ImageDraw.Draw(base)
        txt(base, (W // 2, self.BRAND_Y), "حكم القهاوي  •  صفّارة • شاي • كوتشينة", 34, 800, BRASS, soff=3)
        pw, ph = 800, 190; x0, y0 = W // 2 - pw // 2, self.TITLE_Y - ph // 2
        d.rectangle([x0 - 12, y0 - 12, x0 + pw + 12, y0 + ph + 12], outline=BRASSD, width=7)
        d.rectangle([x0, y0, x0 + pw, y0 + ph], fill=GREENL, outline=BRASS, width=5)
        txt(base, (W // 2, y0 + 78), "من اللاعب؟", 118, None, BRASS, font=RAKKAS, soff=6)
        txt(base, (W // 2, y0 + 158), "خمّن اللاعب من مسيرته الكروية", 38, 900, CREAM, soff=4)
        return base

    def _badge(self, base, which="level"):
        b = self.difficulty_badge() if which == "level" else self.hint_badge()
        base.alpha_composite(b, (W // 2 - b.width // 2, self.BADGE_Y - b.height // 2))

    def _photo_layer(self, base):
        win = self.photo_blurred()
        base.alpha_composite(win, (self.PCX - win.width // 2, self.PCY - win.height // 2))

    @functools.lru_cache(maxsize=None)
    def static(self, with_badge: bool = True, slots: bool = True) -> Image.Image:
        """Everything except the coins: header, badge, empty slots, blurred photo."""
        base = self.header().copy()
        if with_badge:
            self._badge(base)
        if slots:
            for i in range(len(self.career)):
                self.place_slot(base, i)
        self._photo_layer(base)
        return base

    def full(self, with_badge: bool = True) -> Image.Image:
        base = self.static(with_badge, slots=False).copy(); d = ImageDraw.Draw(base)
        self.draw_connectors(d, len(self.career) - 1)
        for i in range(len(self.career)):
            self.place_coin(base, i)
        return base

    # ---- cover ------------------------------------------------------------------------------
    # Instagram's profile grid shows only the middle 3:4 of a reel cover (about y 240-1680) and the
    # feed shows 4:5 (y 285-1635), so everything on the cover lives inside y 300-1600.
    COVER_TOP, COVER_BOTTOM = 548, 1418          # the clubs' band, between the subtitle and the pills

    def _cover_bg(self) -> Image.Image:
        """This player's own silhouette, blurred beyond recognition and toned in the brand colours,
        so no two covers look alike in the grid."""
        src = self._photo()
        if src is None:
            return stripes().convert("RGBA")
        g = cover_crop(src, W // 4, H // 4, top_bias=0.1).convert("L")
        g = ImageOps.autocontrast(g, cutoff=2).filter(ImageFilter.GaussianBlur(9)).resize((W, H), Image.LANCZOS)
        tone = ImageOps.colorize(g, black=DEEP, mid=(20, 78, 58), white=(150, 118, 60)).convert("RGBA")
        tone = Image.blend(tone, stripes().convert("RGBA"), 0.35)
        tone.alpha_composite(Image.new("RGBA", (W, H), DEEP + (110,)))       # calm it down behind the text
        return tone

    def _cover_size(self) -> int:
        """Coin diameter: as big as the width allows, and small enough that every row, with its
        order badge above and its year below (about 1.56 x the coin), fits the band."""
        rows = grid_rows(len(self.career)); cols = max(rows)
        by_width = 260 if cols <= 2 else (235 if cols == 3 else 170)    # rows stay inside x 80-1000
        by_height = (self.COVER_BOTTOM - self.COVER_TOP) / ((len(rows) - 1) * 1.66 + 1.56)
        return int(min(by_width, by_height))

    def _cover_positions(self, dc: int, top: int, bottom: int) -> list[tuple[int, int]]:
        rows = grid_rows(len(self.career)); cols = max(rows)
        step = int(dc * 1.32)
        gap = int(dc * 1.66)
        used = (len(rows) - 1) * gap + 1.56 * dc
        y0 = int(top + (bottom - top - used) / 2 + 0.71 * dc)
        pos = []
        for r, k in enumerate(rows):
            xs = [int(W / 2 + ((k - 1) / 2 - j) * step) for j in range(k)]
            if r % 2 == 1:
                xs = xs[::-1]
            pos += [(x, y0 + r * gap) for x in xs]
        return pos

    def cover(self) -> Image.Image:
        """Reel cover: big title, this career's crests big, level + number of clubs, on the player's
        own blurred silhouette. Every element sits inside the profile-grid crop."""
        n = len(self.career)
        dc = self._cover_size()
        k = dc / self.COIN
        base = self._cover_bg()
        diff = self.ep.get("difficulty", "medium")
        col = DIFF_COL[diff]
        d = ImageDraw.Draw(base)
        # side bars in the level colour: the grid reads easy / medium / hard at a glance
        d.rectangle([0, 0, 16, H], fill=col + (255,)); d.rectangle([W - 17, 0, W, H], fill=col + (255,))
        # title
        txt(base, (W // 2, 390), "من اللاعب؟", 190, None, BRASS, font=RAKKAS, soff=8)
        txt(base, (W // 2, 510), "خمّن اللاعب من مسيرته", 52, 900, CREAM, soff=5)
        # the clubs
        pos = self._cover_positions(dc, self.COVER_TOP, self.COVER_BOTTOM)
        rows = grid_rows(n); row_of = [r for r, kk in enumerate(rows) for _ in range(kk)]
        for a in range(n - 1):
            (x0, y0), (x1, y1) = pos[a], pos[a + 1]
            if row_of[a] == row_of[a + 1]:
                m = max(1, int(math.hypot(x1 - x0, y1 - y0) // 34))
                pts = [(x0 + (x1 - x0) * t / m, y0 + (y1 - y0) * t / m) for t in range(1, m)]
            else:
                side = -1 if row_of[a] % 2 == 0 else 1
                cx = (min(x0, x1) - dc * 0.8) if side < 0 else (max(x0, x1) + dc * 0.8)
                pts = [((1 - t) ** 2 * x0 + 2 * (1 - t) * t * cx + t * t * x1,
                        (1 - t) ** 2 * y0 + 2 * (1 - t) * t * (y0 + y1) / 2 + t * t * y1)
                       for t in [i / 14 for i in range(2, 13)]]
            for x, y in pts:
                self._dot(d, x, y, 7)
        for i, (x, y) in enumerate(pos):
            spr = self.coin_sprite(i)
            spr = spr.resize((int(self.SPR_W * k), int(self.SPR_H * k)), Image.LANCZOS) if self.scale == 1.0 else \
                self._unscaled_sprite(i).resize((int(self.SPR_W * k), int(self.SPR_H * k)), Image.LANCZOS)
            base.alpha_composite(spr, (int(x - self.SCX * k), int(y - self.SCY * k)))
        # level + number of clubs
        clubs = "ناديان" if n == 2 else (f"{ar_num(n)} أندية" if n <= 10 else f"{ar_num(n)} ناديًا")
        lv = self._pill(f"المستوى: {DIFF_AR[diff]}", 50, col, DIFF_TCOL[diff], bh=92, pad=80)
        cl = self._pill(clubs, 50, CREAM, INK, bh=92, pad=80)
        gapx = 30; total = lv.width + cl.width + gapx; x = W // 2 - total // 2; y = 1478
        base.alpha_composite(cl, (x, y - cl.height // 2))                    # RTL: level reads first, on the right
        base.alpha_composite(lv, (x + cl.width + gapx, y - lv.height // 2))
        txt(base, (W // 2, 1575), "حكم القهاوي  •  صفّارة • شاي • كوتشينة", 36, 800, BRASS, soff=3)
        return base.convert("RGB")

    def _unscaled_sprite(self, i: int) -> Image.Image:
        """coin_sprite before the grid scale, for the cover (which picks its own size)."""
        keep = self.scale
        try:
            self.scale = 1.0
            return Card.coin_sprite.__wrapped__(self, i)
        finally:
            self.scale = keep
