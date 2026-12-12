"""«خمّن النادي» reel: a hidden crest (a plain «؟» shield, no colours, no shape) and players who
played there as clues, in black and white so a shirt can't give the club away. The crest and the
colour photos appear only at the reveal.
1080x1920 at 30 fps, about 20 seconds:

  0-2 s      logo, then «جاهز؟»                    shared intro sounds
  2.2 s      the «؟» shield drops in               domino
  then       12 second counter; a clue player      ticks; a card slap per clue
             every 4 seconds
  then       time's up                             referee whistle
  last 4 s   the crest in colour + the club name   card slap + domino + glass
"""
from __future__ import annotations

import functools
from pathlib import Path

from PIL import Image, ImageDraw

from . import ar_text as T
from ..games import crest_path
from .card import BRASS, BRASSD, CAIRO, CREAM, GREENL, INK, RAKKAS, W, Card, ar_num
from .foley import Foley
from .pieces import countdown, fade_out, flash, header, label, player_tile
from .video import FPS, BaseReel, eob, paste_c, seg

COUNT = 12
TITLE = "خمّن النادي"
SUBTITLE = "اللاعيبة دول لعبوا فيه.. إيه هو؟"


class ClubTimeline:
    LOGO_END, READY_END = 1.0, 2.0

    def __init__(self, n_clues: int):
        self.crest_t = 2.2
        self.count_start = 2.9
        step = COUNT / max(1, n_clues)
        self.clue_t = tuple(self.count_start + i * step for i in range(n_clues))
        self.count_end = self.count_start + COUNT
        self.reveal = self.count_end + 0.4
        self.dur = self.reveal + 4.0
        self.frames = int(FPS * self.dur)


class ClubReel(BaseReel):
    CX, CY, PLATE = 540, 765, 360                 # the mystery crest
    RING_R = 212
    TILE_W, TD = 255, 150
    TILE_Y = 1262

    def __init__(self, game: dict):
        self.g = game
        self.clues = game["players"][:3]
        self.tl = ClubTimeline(len(self.clues))
        self.base = header(TITLE, SUBTITLE).copy()
        self._crest = Image.open(crest_path(game["club_id"])).convert("RGBA")

    def intro_line(self) -> str:
        return f"اعرف النادي في {ar_num(COUNT)} ثانية"

    @functools.lru_cache(maxsize=None)
    def plate(self) -> Image.Image:
        """The dark plate, drawn in the middle of its image so it sits exactly inside the ring."""
        s, m = self.PLATE, 12; img = Image.new("RGBA", (s + 2 * m, s + 2 * m), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
        d.ellipse([m + 3, m + 8, s + m + 3, s + m + 8], fill=(0, 0, 0, 90))
        d.ellipse([m, m, s + m, s + m], fill=INK + (255,))
        d.ellipse([m + 6, m + 6, s + m - 6, s + m - 6], fill=BRASS + (255,))
        d.ellipse([m + 16, m + 16, s + m - 16, s + m - 16], fill=(10, 44, 34, 255))
        return img

    @functools.lru_cache(maxsize=None)
    def mystery(self) -> Image.Image:
        """What shows until the reveal: a cream disc with a plain ink shield and «؟». Nothing of the
        real crest (no colours, no outline), so only the players are the clue."""
        plate = Image.new("RGBA", (self.PLATE - 40, self.PLATE - 40), (0, 0, 0, 0)); d = ImageDraw.Draw(plate)
        S = plate.width; c = S // 2
        d.ellipse([0, 0, S - 1, S - 1], fill=CREAM + (255,))
        sw, top, bot = int(S * 0.29), int(S * 0.2), int(S * 0.84)
        shield = [(c - sw, top), (c + sw, top), (c + sw, int(S * 0.52)), (c, bot), (c - sw, int(S * 0.52))]
        d.polygon(shield, fill=(10, 44, 34, 255), outline=INK + (255,))
        d.line(shield + [shield[0]], fill=INK + (255,), width=9, joint="curve")
        T.blit(plate, (c, int(S * 0.47)), RAKKAS, "؟", 150, None, BRASS, anchor="mm", soff=5)
        return plate

    @functools.lru_cache(maxsize=None)
    def crest(self) -> Image.Image:
        """The real crest on a cream disc: only for the reveal."""
        side = int(self.PLATE * 0.62)
        c = self._crest.copy(); c.thumbnail((side, side), Image.LANCZOS)
        sq = Image.new("RGBA", (side, side), CREAM + (255,))
        sq.alpha_composite(c, ((side - c.width) // 2, (side - c.height) // 2))
        plate = Image.new("RGBA", (self.PLATE - 40, self.PLATE - 40), (0, 0, 0, 0))
        mask = Image.new("L", plate.size, 0)
        ImageDraw.Draw(mask).ellipse([0, 0, plate.width - 1, plate.height - 1], fill=255)
        disc = Image.new("RGBA", plate.size, CREAM + (255,))
        disc.alpha_composite(sq, ((plate.width - side) // 2, (plate.height - side) // 2))
        plate.paste(disc, (0, 0), mask)
        return plate

    def tile_x(self, k: int) -> int:
        n = len(self.clues); gap = 260
        return int(W // 2 + (n - 1) * gap / 2 - k * gap)          # right to left, centred

    @functools.lru_cache(maxsize=None)
    def tile(self, k: int, mono: bool = True) -> Image.Image:
        return player_tile(self.clues[k], self.TILE_W, self.TD, name_px=40, mono=mono)

    @functools.lru_cache(maxsize=None)
    def count_pill(self, n: int) -> Image.Image:
        return Card._pill(ar_num(n), 44, BRASS, INK, pad=60, bh=70)

    @functools.lru_cache(maxsize=None)
    def name_banner(self) -> Image.Image:
        name = self.g["club_ar"]; nf = 96
        while T.width(RAKKAS, name, nf, None) > 700 and nf > 56:
            nf -= 4
        bw = int(T.width(RAKKAS, name, nf, None)) + 120; bh = 140
        img = Image.new("RGBA", (bw + 30, bh + 30), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
        d.rounded_rectangle([7, 7, bw + 22, bh + 22], radius=34, outline=INK + (255,), width=7)
        d.rounded_rectangle([15, 15, bw + 15, bh + 15], radius=28, fill=GREENL + (255,), outline=BRASS + (255,), width=7)
        T.blit(img, (bw // 2 + 15, bh // 2 + 15), RAKKAS, name, nf, None, BRASS, anchor="mm", soff=5)
        return img

    def cover(self) -> Image.Image:
        from .pieces import game_cover
        canvas = Image.new("RGBA", (W, 760), (0, 0, 0, 0))
        pl = self.plate(); canvas.alpha_composite(pl, (W // 2 - pl.width // 2, 0))
        cr = self.mystery()
        canvas.alpha_composite(cr, (W // 2 - cr.width // 2, pl.height // 2 - cr.height // 2))
        for k in range(len(self.clues)):
            im = self.tile(k); canvas.alpha_composite(im, (self.tile_x(k) - im.width // 2, self.PLATE + 50))
        n = len(self.clues)
        return game_cover(TITLE, "اللاعيبة دول لعبوا فيه", canvas,
                          [(f"{ar_num(n)} لاعيبة" if n > 2 else "لاعبين", CREAM, INK), ("إيه النادي؟", (41, 128, 185), CREAM)],
                          (41, 128, 185), self.clues[0])

    def frame(self, t: float) -> Image.Image:
        tl = self.tl
        if t < tl.READY_END - 0.15:
            return self.intro(t).convert("RGB")
        base = self.base.copy()
        cp = seg(t, tl.crest_t, tl.crest_t + 0.35)
        if cp > 0:
            sc = 0.6 + 0.4 * eob(cp)
            paste_c(base, self.plate(), self.CX, self.CY, scale=sc, opacity=min(1.0, cp * 2))
            if t < tl.reveal:
                paste_c(base, self.mystery(), self.CX, self.CY, scale=sc, opacity=min(1.0, cp * 2))
            else:
                rp = seg(t, tl.reveal, tl.reveal + 0.4)
                paste_c(base, self.crest(), self.CX, self.CY, scale=0.85 + 0.15 * eob(rp))
        if t >= tl.count_start - 0.2 and t < tl.reveal:
            countdown(base, self.CX, self.CY, self.RING_R, t - tl.count_start, COUNT, show_number=False)
            left = COUNT - int(min(COUNT, max(0.0, t - tl.count_start)))
            paste_c(base, self.count_pill(left), self.CX, self.CY + self.RING_R)
        if t >= tl.count_start - 0.2:
            paste_c(base, label("لعبوا فيه:", 38, CREAM), W // 2, 1100, opacity=seg(t, tl.count_start - 0.2, tl.count_start))
        for k, ct in enumerate(tl.clue_t):
            p = seg(t, ct, ct + 0.3)
            if p > 0:
                im = self.tile(k)
                if t >= tl.reveal:                                   # colour comes back with the crest
                    im = Image.blend(im, self.tile(k, False), seg(t, tl.reveal, tl.reveal + 0.4))
                paste_c(base, im, self.tile_x(k), self.TILE_Y + int(40 * (1 - p)),
                        scale=0.6 + 0.4 * eob(p), opacity=min(1.0, p * 2))
        if t < tl.reveal:
            if t >= tl.count_start:
                paste_c(base, label("اكتب اسم النادي في الكومنتس"), W // 2, 1470,
                        opacity=seg(t, tl.count_start, tl.count_start + 0.3))
            if t >= tl.count_end:
                flash(base, seg(t, tl.count_end, tl.count_end + 0.15), 120)
        else:
            rp = t - tl.reveal
            nb = seg(t, tl.reveal + 0.35, tl.reveal + 0.7)
            if nb > 0:
                paste_c(base, self.name_banner(), W // 2, self.CY + self.RING_R + 5, scale=0.9 + 0.1 * eob(nb), opacity=nb)
            hp = seg(t, tl.reveal + 1.2, tl.reveal + 1.6)
            if hp > 0:
                paste_c(base, label("تابعنا لتحدي جديد كل يوم", 34, BRASS, wght=800), W // 2, 1470, opacity=hp)
            flash(base, rp / 0.18)
        x = seg(t, tl.READY_END - 0.15, tl.READY_END)
        if x < 1:
            base = Image.blend(self.intro(t), base, x)
        fade_out(base, seg(t, tl.dur - 0.3, tl.dur))
        return base.convert("RGB")

    def audio(self, path: Path) -> Path:
        tl = self.tl
        f = Foley(tl.dur, int(self.g["club_id"]) % 100000)
        f.intro(tl.LOGO_END)
        f.put(f.domino(0.95), tl.crest_t + 0.05, 0.9)
        f.put(f.riffle(), tl.count_start - 0.05, 0.5)
        for ct in tl.clue_t:
            f.put(f.card_slap(1.1), ct + 0.05, 0.8)
        for k in range(COUNT + 1):
            acc = COUNT - k <= 3
            f.put(f.tick(acc), tl.count_start + k, 0.35 if acc else 0.25)
        f.put(f.whistle(), tl.count_end + 0.02, 0.45)
        f.put(f.card_slap(1.3), tl.reveal, 1.0)
        f.put(f.domino(0.9), tl.reveal + 0.08, 0.7)
        f.put(f.glass(1.02), tl.reveal + 0.5, 0.45)
        return f.write(path)
