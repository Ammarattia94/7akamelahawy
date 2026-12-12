"""«مين الغريب؟» reel: four players, three of them played for the same club. Which one didn't?
1080x1920 at 30 fps, about 20 seconds:

  0-2 s      logo, then «جاهز؟»                    shared intro sounds
  2.2-3.1 s  the four players slap down             one card slap each
  then       12 second counter                     ticks, glass clink halfway
  then       time's up                             referee whistle
  last 4 s   the stranger is stamped, the other    card slap + domino + glass
             three get the club's crest, the club
             is named at the bottom
"""
from __future__ import annotations

import functools
from pathlib import Path

from PIL import Image, ImageDraw

from . import ar_text as T
from .card import BRASS, CAIRO, CREAM, INK, RAKKAS, RED, W, ar_num
from .foley import Foley
from .pieces import countdown, fade_out, flash, header, label, player_tile
from .video import FPS, BaseReel, eob, paste_c, seg

COUNT = 12
TITLE = "مين الغريب؟"
SUBTITLE = "٣ منهم لعبوا في نفس النادي.. مين لأ؟"


class OddTimeline:
    LOGO_END, READY_END = 1.0, 2.0

    def __init__(self):
        self.tile_t = (2.2, 2.5, 2.8, 3.1)
        self.count_start = 3.8
        self.hint_at = self.count_start + COUNT / 2
        self.count_end = self.count_start + COUNT
        self.reveal = self.count_end + 0.4
        self.dur = self.reveal + 4.0
        self.frames = int(FPS * self.dur)


class OddReel(BaseReel):
    TILE_W, D = 380, 200
    POS = ((740, 704), (340, 704), (740, 1044), (340, 1044))    # ١ ٢ on top, ٣ ٤ below (right to left)
    RING_C, RING_R = (540, 1360), 112

    def __init__(self, game: dict):
        self.g = game
        self.players = game["players"]
        self.odd = game["odd"]
        self.tl = OddTimeline()
        self.base = header(TITLE, SUBTITLE).copy()

    def intro_line(self) -> str:
        return f"لاقي الغريب في {ar_num(COUNT)} ثانية"

    @functools.lru_cache(maxsize=None)
    def tile(self, k: int, state: str = "plain") -> Image.Image:
        img = player_tile(self.players[k], self.TILE_W, self.D, tag=k + 1)
        if state == "same":                                     # crest badge on the photo
            img = img.copy()
            b = self.crest_badge(92)
            img.alpha_composite(b, (self.TILE_W // 2 - self.D // 2 - 30, self.D - 70))
        elif state == "odd":
            img = img.copy(); d = ImageDraw.Draw(img)
            d.rounded_rectangle([4, self.D // 4, self.TILE_W - 4, img.height - 4], radius=30,
                                outline=RED + (255,), width=9)
        return img

    @functools.lru_cache(maxsize=None)
    def crest_badge(self, s: int) -> Image.Image:
        img = Image.new("RGBA", (s + 8, s + 8), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
        d.ellipse([0, 0, s + 6, s + 6], fill=CREAM + (255,), outline=INK + (255,), width=5)
        from ..games import crest_path
        p = crest_path(self.g["club_id"])
        if p:
            lg = Image.open(p).convert("RGBA"); lg.thumbnail((int(s * 0.7), int(s * 0.7)), Image.LANCZOS)
            img.alpha_composite(lg, ((s + 6 - lg.width) // 2, (s + 6 - lg.height) // 2))
        return img

    @functools.lru_cache(maxsize=None)
    def stamp(self) -> Image.Image:
        tw = T.width(RAKKAS, "الغريب", 76, None) + 60
        img = Image.new("RGBA", (tw + 20, 130), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
        d.rounded_rectangle([10, 10, tw + 10, 120], radius=18, fill=RED + (235,), outline=CREAM + (255,), width=6)
        T.blit(img, (tw // 2 + 10, 62), RAKKAS, "الغريب", 76, None, CREAM, anchor="mm", soff=4)
        return img.rotate(-10, resample=Image.BICUBIC, expand=True)

    @functools.lru_cache(maxsize=None)
    def answer(self) -> Image.Image:
        """«التلاتة لعبوا في» + crest + club name."""
        img = Image.new("RGBA", (900, 230), (0, 0, 0, 0))
        T.blit(img, (450, 40), CAIRO, "التلاتة لعبوا في", 42, 900, CREAM, anchor="mm", soff=3)
        name = self.g["club_ar"]; nw = T.width(RAKKAS, name, 92, None)
        b = self.crest_badge(120); gw = nw + 30 + b.width
        x0 = 450 - gw // 2
        img.alpha_composite(b, (x0 + nw + 30, 150 - b.height // 2))
        T.blit(img, (x0 + nw // 2, 150), RAKKAS, name, 92, None, BRASS, anchor="mm", soff=5)
        return img

    def cover(self) -> Image.Image:
        from .pieces import game_cover
        canvas = Image.new("RGBA", (W, 760), (0, 0, 0, 0))
        for k, (x, y) in enumerate(self.POS):
            im = self.tile(k); canvas.alpha_composite(im, (x - im.width // 2, y - 704 + 200 - im.height // 2))
        return game_cover(TITLE, "٣ منهم لعبوا في نفس النادي", canvas,
                          [("٤ لاعيبة", CREAM, INK), ("واحد غريب", RED, CREAM)], (142, 68, 173), self.players[0])

    def frame(self, t: float) -> Image.Image:
        tl = self.tl
        if t < tl.READY_END - 0.15:
            return self.intro(t).convert("RGB")
        base = self.base.copy()
        rv = t >= tl.reveal
        for k, (x, y) in enumerate(self.POS):
            p = seg(t, tl.tile_t[k], tl.tile_t[k] + 0.3)
            if p <= 0:
                continue
            if rv:
                state = "odd" if k == self.odd else "same"
                img = self.tile(k, state)
            else:
                img = self.tile(k)
            paste_c(base, img, x, y + int(40 * (1 - p)), scale=0.6 + 0.4 * eob(p), opacity=min(1.0, p * 2))
        if not rv:
            if t >= tl.count_start - 0.3:
                countdown(base, *self.RING_C, self.RING_R, t - tl.count_start, COUNT)
                paste_c(base, label("اكتب رقم الغريب في الكومنتس"), W // 2, 1508,
                        opacity=seg(t, tl.count_start - 0.3, tl.count_start))
            if t >= tl.count_end:
                flash(base, seg(t, tl.count_end, tl.count_end + 0.15), 120)
        else:
            rp = t - tl.reveal
            x, y = self.POS[self.odd]
            sp = seg(t, tl.reveal + 0.15, tl.reveal + 0.45)
            if sp > 0:
                paste_c(base, self.stamp(), x, y - 30, scale=1.6 - 0.6 * eob(sp), opacity=sp)
            ap = seg(t, tl.reveal + 0.7, tl.reveal + 1.1)
            if ap > 0:
                paste_c(base, self.answer(), W // 2, 1345, scale=0.9 + 0.1 * eob(ap), opacity=ap)
            hp = seg(t, tl.reveal + 1.4, tl.reveal + 1.8)
            if hp > 0:
                paste_c(base, label("تابعنا لتحدي جديد كل يوم", 34, BRASS, wght=800), W // 2, 1505, opacity=hp)
            flash(base, rp / 0.18)
        x = seg(t, tl.READY_END - 0.15, tl.READY_END)
        if x < 1:
            base = Image.blend(self.intro(t), base, x)
        fade_out(base, seg(t, tl.dur - 0.3, tl.dur))
        return base.convert("RGB")

    def audio(self, path: Path) -> Path:
        tl = self.tl
        seed = sum(int(p.get("tm_id", 1)) for p in self.players) % 100000
        f = Foley(tl.dur, seed)
        f.intro(tl.LOGO_END)
        for k, ct in enumerate(tl.tile_t):
            f.put(f.card_slap(1.0 + 0.1 * k), ct + 0.05, 0.85)
        f.put(f.riffle(), tl.count_start - 0.05, 0.5)
        for k in range(COUNT + 1):
            acc = COUNT - k <= 3
            f.put(f.tick(acc), tl.count_start + k, 0.35 if acc else 0.25)
        f.put(f.glass(1.0), tl.hint_at, 0.4)
        f.put(f.whistle(), tl.count_end + 0.02, 0.45)
        f.put(f.card_slap(1.3), tl.reveal + 0.15, 1.0)
        f.put(f.domino(0.9), tl.reveal + 0.75, 0.75)
        f.put(f.glass(1.02), tl.reveal + 1.0, 0.45)
        return f.write(path)
