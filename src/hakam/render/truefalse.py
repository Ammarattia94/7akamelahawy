from functools import lru_cache

from PIL import Image, ImageDraw

from . import pieces as P
from .card import CREAM, GREENL, INK, RED, ar_num
from .video import FPS, BaseReel, paste_c

SECS = 5


class TFTimeline:
    LOGO_END, READY_END = 1.0, 2.0
    IN, ANS = 0.5, 1.6  # card-in time, answer hold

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
    GAME = "tf"

    def __init__(self, rounds):
        self.rounds = rounds
        self.tl = tl = TFTimeline(len(rounds))
        self.taps = [tl.start(k) for k in range(tl.n)]
        self.clocks = [(tl.count_start(k), SECS) for k in range(tl.n)]
        self.dings = [tl.answer(k) for k in range(tl.n)]
        self.hero = tl.count_start(0) + 1
        self.setup([r["player"] for r in rounds], ar_num(tl.n) + " أسئلة.. ٥ ثواني لكل سؤال")

    @lru_cache(12)
    def referee(self, k, answer):
        r = self.rounds[k]
        ep = r["player"]
        panel = P.tile(662, 695).copy()
        paste_c(panel, P.portrait(ep.get("photo"), 334, 390), 191, 223)
        P.lettering(panel, "السؤال", 610, 88, 36, RED, 210, right=True)
        P.lettering(panel, ar_num(k + 1), 580, 175, 114, INK, 144, True)
        paste_c(panel, P.crest(r["club_id"], 167), 504, 333)
        P.chalk(ImageDraw.Draw(panel), [(27, 447), (638, 441)], RED, 4)
        P.lettering(panel, P.name(ep), 614, 508, 51, INK, 574, right=True)
        P.lettering(panel, "لعب في " + r["club_ar"] + "؟", 614, 600, 69, INK, 571, True, True)
        if answer:
            stamp = P.tile(241, 135, GREENL if r["truth"] else RED).copy()
            P.lettering(stamp, "صح" if r["truth"] else "غلط", 120, 64, 88, CREAM, 211, True)
            paste_c(panel, stamp.rotate(7, expand=True, resample=Image.Resampling.BICUBIC), 506, 138)
        return panel

    @lru_cache(1)
    def backing(self):
        return [P.tile(565, 607, c).rotate((8, -9)[j], expand=True) for j, c in enumerate((RED, GREENL))]

    def scene(self, t, cover):
        im = self.sheet(cover).copy()
        tl = self.tl
        k, _ = tl.round_at(t)
        for j, card in enumerate(self.backing()):
            paste_c(im, card, 462 + 102 * j, 940)
        P.arrive(im, self.referee(k, t >= tl.answer(k)), 515, 946, t, tl.start(k))
        if not cover:
            if t >= tl.end:
                P.reveal(im, "جبت كام من " + ar_num(tl.n) + "؟")
            elif t >= tl.count_start(k) and t < tl.answer(k):
                P.countdown(im, t - tl.count_start(k), SECS)
            else:
                P.hint(im, "السؤال " + ar_num(k + 1), 1411)
        return im
