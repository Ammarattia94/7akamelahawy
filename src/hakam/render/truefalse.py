"""«صح ولا غلط؟» reel: three quick statements «X لعب في Y؟», five seconds each.
1080x1920 at 30 fps, about 25 seconds:

  0-2 s        logo, then «جاهز؟»                  shared intro sounds
  each round   player + club slap down             card slap + domino
               5 second counter                    ticks
               «صح» or «غلط» stamped               glass clink (صح) / low domino (غلط)
  end          score line + follow                 card slap + glass
"""
from __future__ import annotations

import functools
from pathlib import Path

from PIL import Image, ImageDraw

from . import ar_text as T
from ..games import crest_path
from .card import BRASS, CAIRO, CREAM, INK, RAKKAS, RED, STEAL, W, Card, ar_num
from .foley import Foley
from .pieces import countdown, fade_out, fit_px, flash, header, label, load_photo, ring_photo
from .video import FPS, BaseReel, eob, paste_c, seg

SECS = 5
TITLE = "صح ولا غلط؟"
SUBTITLE = "٣ أسئلة.. ٥ ثواني لكل سؤال"


class TFTimeline:
    LOGO_END, READY_END = 1.0, 2.0
    IN, ANS = 0.5, 1.6                     # card-in time, answer hold

    def __init__(self, n: int):
        self.n = n
        self.round_len = self.IN + SECS + 0.3 + self.ANS
        self.r0 = 2.2
        self.dur = self.r0 + n * self.round_len + 2.4
        self.frames = int(FPS * self.dur)

    def round_at(self, t):
        k = int((t - self.r0) // self.round_len)
        return max(0, min(self.n - 1, k)), t - self.r0 - max(0, min(self.n - 1, k)) * self.round_len

    def start(self, k):
        return self.r0 + k * self.round_len

    def count_start(self, k):
        return self.start(k) + self.IN

    def answer(self, k):
        return self.count_start(k) + SECS + 0.3

    @property
    def end(self):
        return self.r0 + self.n * self.round_len


class TrueFalseReel(BaseReel):
    PX, PY, D = 540, 745, 300
    RING_C, RING_R = (540, 1300), 96

    def __init__(self, rounds: list[dict]):
        self.rounds = rounds
        self.tl = TFTimeline(len(rounds))
        self.base = header(TITLE, SUBTITLE).copy()

    def intro_line(self) -> str:
        return "٣ أسئلة.. صح ولا غلط؟"

    @functools.lru_cache(maxsize=None)
    def photo(self, k):
        return ring_photo(load_photo(self.rounds[k]["player"]), self.D)

    @functools.lru_cache(maxsize=None)
    def name(self, k):
        n = self.rounds[k]["player"].get("name_ar", ""); px = fit_px(RAKKAS, n, 76, None, 780, 44)
        return label(n, px, BRASS, font=RAKKAS, wght=None, w=860, h=110)

    @functools.lru_cache(maxsize=None)
    def claim(self, k):
        """«لعب في» + crest + club, on a cream strip."""
        r = self.rounds[k]; club = r["club_ar"]
        cf = fit_px(RAKKAS, club, 78, None, 420, 44)
        tw = T.width(CAIRO, "لعب في", 50, 900); cw = T.width(RAKKAS, club, cf, None)
        lg = None
        if crest_path(r["club_id"]):
            lg = Image.open(crest_path(r["club_id"])).convert("RGBA"); lg.thumbnail((96, 96), Image.LANCZOS)
        gap = 26; lw = (lg.width + gap) if lg else 0
        bw = int(tw + gap + cw + lw + 90); bh = 140
        img = Image.new("RGBA", (bw + 16, bh + 16), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
        d.rounded_rectangle([8, 8, bw + 8, bh + 8], radius=30, fill=CREAM + (255,), outline=INK + (255,), width=6)
        x = bw + 8 - 45                                        # right to left: لعب في، club, crest
        T.blit(img, (int(x - tw / 2), bh // 2 + 8), CAIRO, "لعب في", 50, 900, INK, anchor="mm", soff=0)
        x -= tw + gap
        T.blit(img, (int(x - cw / 2), bh // 2 + 8), RAKKAS, club + "؟", cf, None, (20, 70, 52), anchor="mm", soff=0)
        x -= cw + gap
        if lg:
            img.alpha_composite(lg, (int(x - lg.width), bh // 2 + 8 - lg.height // 2))
        return img

    @functools.lru_cache(maxsize=None)
    def stamp(self, truth: bool):
        word, col = ("صح", STEAL) if truth else ("غلط", RED)
        tw = T.width(RAKKAS, word, 130, None) + 120
        img = Image.new("RGBA", (tw + 24, 210), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
        d.rounded_rectangle([12, 12, tw + 12, 198], radius=36, fill=col + (245,), outline=CREAM + (255,), width=8)
        T.blit(img, (tw // 2 + 12, 100), RAKKAS, word, 130, None, CREAM, anchor="mm", soff=5)
        return img.rotate(-6, resample=Image.BICUBIC, expand=True)

    @functools.lru_cache(maxsize=None)
    def round_pill(self, k):
        return Card._pill(f"السؤال {ar_num(k + 1)} من {ar_num(self.tl.n)}", 36, BRASS, INK, pad=60, bh=64)

    def cover(self) -> Image.Image:
        from .pieces import game_cover
        canvas = Image.new("RGBA", (W, 720), (0, 0, 0, 0))
        ph = self.photo(0); canvas.alpha_composite(ph, (W // 2 - ph.width // 2, 0))
        nm = self.name(0); canvas.alpha_composite(nm, (W // 2 - nm.width // 2, ph.height + 5))
        cl = self.claim(0); canvas.alpha_composite(cl, (W // 2 - cl.width // 2, ph.height + 120))
        return game_cover(TITLE, "٣ أسئلة.. جاوب بسرعة", canvas,
                          [("صح؟", STEAL, CREAM), ("غلط؟", RED, CREAM)], (26, 188, 156), self.rounds[0]["player"])

    def frame(self, t: float) -> Image.Image:
        tl = self.tl
        if t < tl.READY_END - 0.15:
            return self.intro(t).convert("RGB")
        base = self.base.copy()
        if t < tl.end:
            k, rt = tl.round_at(t)
            p = seg(t, tl.start(k), tl.start(k) + 0.35)
            out = seg(t, tl.start(k) + tl.round_len - 0.25, tl.start(k) + tl.round_len) if k < tl.n - 1 else 0
            op = min(1.0, p * 2) * (1 - out)
            paste_c(base, self.round_pill(k), W // 2, 530, opacity=op)
            paste_c(base, self.photo(k), self.PX, self.PY + int(40 * (1 - p)), scale=0.6 + 0.4 * eob(p), opacity=op)
            paste_c(base, self.name(k), W // 2, 950, opacity=op)
            cp = seg(t, tl.start(k) + 0.2, tl.start(k) + 0.5)
            if cp > 0:
                paste_c(base, self.claim(k), W // 2, 1095, scale=0.8 + 0.2 * eob(cp), opacity=min(cp, 1 - out))
            if t < tl.answer(k):
                if t >= tl.count_start(k):
                    countdown(base, *self.RING_C, self.RING_R, t - tl.count_start(k), SECS, number_px=100)
                paste_c(base, label("صح ولا غلط؟ اكتب في الكومنتس", 38), W // 2, 1480, opacity=op)
            else:
                sp = seg(t, tl.answer(k), tl.answer(k) + 0.3)
                paste_c(base, self.stamp(self.rounds[k]["truth"]), *self.RING_C, scale=1.5 - 0.5 * eob(sp),
                        opacity=min(sp, 1 - out))
                flash(base, (t - tl.answer(k)) / 0.15, 110)
        else:                                                    # outro
            p = seg(t, tl.end, tl.end + 0.4)
            paste_c(base, label("جبت كام من ٣؟", 96, BRASS, font=RAKKAS, wght=None, w=900, h=160), W // 2, 800,
                    scale=0.8 + 0.2 * eob(p), opacity=p)
            paste_c(base, label("قولنا في الكومنتس", 48), W // 2, 960, opacity=seg(t, tl.end + 0.3, tl.end + 0.7))
            paste_c(base, label("تابعنا لتحدي جديد كل يوم", 34, BRASS, wght=800), W // 2, 1470,
                    opacity=seg(t, tl.end + 0.6, tl.end + 1.0))
        x = seg(t, tl.READY_END - 0.15, tl.READY_END)
        if x < 1:
            base = Image.blend(self.intro(t), base, x)
        fade_out(base, seg(t, tl.dur - 0.3, tl.dur))
        return base.convert("RGB")

    def audio(self, path: Path) -> Path:
        tl = self.tl
        f = Foley(tl.dur, sum(int(r["player"].get("tm_id", 1)) for r in self.rounds) % 100000)
        f.intro(tl.LOGO_END)
        for k, r in enumerate(self.rounds):
            f.put(f.card_slap(1.1), tl.start(k) + 0.05, 0.85)
            f.put(f.domino(1.0), tl.start(k) + 0.25, 0.7)
            for s in range(SECS + 1):
                f.put(f.tick(s >= SECS - 2), tl.count_start(k) + s, 0.32 if s >= SECS - 2 else 0.25)
            f.put(f.whistle(0.35), tl.answer(k) - 0.28, 0.35)
            if r["truth"]:
                f.put(f.glass(1.05), tl.answer(k) + 0.02, 0.6)
            else:
                f.put(f.domino(0.75), tl.answer(k) + 0.02, 0.9)
        f.put(f.card_slap(1.3), tl.end, 1.0)
        f.put(f.glass(1.02), tl.end + 0.4, 0.45)
        return f.write(path)
