"""Brand constants, image helpers and career layout."""

from __future__ import annotations

import functools
import math

from PIL import Image, ImageDraw, ImageFilter

from ..config import FONT_DIR
from . import ar_text as T

W, H = 1080, 1920
GREEN = (13, 58, 45)
GREEN2 = (11, 52, 40)
GREENL = (21, 87, 65)
DEEP = (6, 28, 21)
BRASS = (217, 164, 65)
BRASSD = (184, 134, 46)
RED = (193, 39, 45)
YELLOW = (242, 193, 78)
CREAM = (247, 240, 223)
INK = (34, 26, 15)
STEAL = (35, 140, 96)
GREY = (150, 150, 140)
CAIRO = str(FONT_DIR / "Cairo.ttf")
RAKKAS = str(FONT_DIR / "Rakkas.ttf")

SAFE_TOP, SAFE_BOTTOM = 220, 1540  # Instagram's top bar / caption area
BUTTONS_X, BUTTONS_Y = 930, 1050  # like/comment/share column: x > 930 below y 1050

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
    img = Image.new("RGB", (W, H), GREEN)
    d = ImageDraw.Draw(img)
    band = 80
    for i in range(-H, W + H, band * 2):
        d.polygon([(i, 0), (i + band, 0), (i + band + H, H), (i + H, H)], fill=GREEN2)
    v = Image.new("L", (W, H), 0)
    ImageDraw.Draw(v).ellipse([-W * 0.35, -H * 0.2, W * 1.35, H * 1.2], fill=255)
    v = v.filter(ImageFilter.GaussianBlur(220))
    return Image.composite(img, Image.new("RGB", (W, H), DEEP), v)


def cover_crop(img: Image.Image, w: int, h: int, top_bias: float = 0.0) -> Image.Image:
    """Fill w x h; top_bias 0 keeps the top (faces sit high in portraits)."""
    iw, ih = img.size
    s = max(w / iw, h / ih)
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


row_split = grid_rows  # older name, kept for callers


def circle_mask(d: int) -> Image.Image:
    m = Image.new("L", (d * 4, d * 4), 0)
    ImageDraw.Draw(m).ellipse([0, 0, d * 4 - 1, d * 4 - 1], fill=255)
    return m.resize((d, d), Image.LANCZOS)


class Card:
    COIN = 160
    LOGO = 112
    SPR_W, SPR_H, SCX, SCY = 240, 300, 120, 110  # coin sprite canvas, coin centre inside it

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
        self.step = 290 if cols <= 3 else 210  # 4 across stays left of the like/comment column
        first = self.CLUBS_TOP + int(110 * self.scale)
        if len(self.rows) == 1:
            first += 70
        self.row_y = [first + r * self.row_gap for r in range(len(self.rows))]
        clubs_bottom = self.row_y[-1] + int(140 * self.scale)
        # the round mystery photo fills the space between the clubs and the caption area
        room = SAFE_BOTTOM - 30 - clubs_bottom
        self.D = max(260, min(400, room - 90))  # photo diameter
        self.PCX = W // 2
        self.PCY = clubs_bottom + (room - 40) // 2 + 10
        self.PW = self.PH = self.D  # kept for callers that size things off the window
        self.RING_R = self.D // 2 + 26
        self._pos = self._layout()

    # ---- layout -----------------------------------------------------------------------------
    def _layout(self) -> list[tuple[int, int]]:
        pos = []
        for r, k in enumerate(self.rows):
            xs = [int(W / 2 + ((k - 1) / 2 - j) * self.step) for j in range(k)]  # right -> left
            if r % 2 == 1:
                xs = xs[::-1]  # snake back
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

    COVER_TOP, COVER_BOTTOM = 595, 1295

    def _cover_size(self):
        return 180 if len(self.rows) < 3 else 151

    def _cover_positions(self, dc, top, bottom):
        positions = []
        for r, length in enumerate(self.rows):
            step = min(dc + 136, 810 / length)
            y = round((top + bottom) / 2 - 10 + (r - (len(self.rows) - 1) / 2) * (dc + 67))
            for j in range(length):
                x = 516 + (-1) ** r * round(((length - 1) / 2 - j) * step)
                positions.append((x, y))
        return positions

    def cover(self):
        from .video import Reel

        return Reel(self.ep).cover()
