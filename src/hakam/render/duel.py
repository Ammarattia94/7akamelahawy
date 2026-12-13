from functools import lru_cache

from PIL import Image, ImageDraw

from ..episode import euros, money_ar
from ..games import pick_pair as pick_pair
from . import pieces as P
from .card import BRASS, CREAM, GREENL, INK, YELLOW, ar_num
from .video import FPS, BaseReel, paste_c

COUNT = 10


class DuelTimeline:
    LOGO_END, READY_END = 1.0, 2.0

    def __init__(self):
        self.card_t = (2.2, 2.75)  # card ١, card ٢
        self.vs_t = 3.3
        self.count_start = 3.9
        self.hint_at = self.count_start + COUNT / 2
        self.count_end = self.count_start + COUNT
        self.reveal = self.count_end + 0.4
        self.dur = self.reveal + 4.0
        self.frames = int(FPS * self.dur)


class DuelReel(BaseReel):
    GAME = "duel"

    def __init__(self, ep_a, ep_b):
        self.eps = (ep_a, ep_b)
        self.vals = [euros(e.get("market_value", "")) for e in self.eps]
        self.win = int(self.vals[1] > self.vals[0])
        self.tl = tl = DuelTimeline()
        self.taps = tl.card_t
        self.hero = tl.count_start + 1
        self.clocks = [(tl.count_start, COUNT)]
        self.dings = [tl.reveal]
        self.setup(self.eps, "مين فيهم قيمته السوقية أعلى؟")

    @lru_cache(8)
    def glass(self, k, answer):
        ep = self.eps[k]
        im = Image.new("RGBA", (397, 634))
        d = ImageDraw.Draw(im)
        edge = YELLOW if answer and k == self.win else CREAM
        P.chalk(d, [(259, 185), (355, 12)], BRASS, 12)
        d.rounded_rectangle((338, 4, 378, 81), 18, BRASS)
        pts = [(9, 92), (383, 92), (338, 579), (55, 579), (9, 92)]
        d.polygon(pts, fill=INK)
        d.polygon([(23, 155), (371, 155), (333, 544), (61, 544)], fill=P.BRASSD)
        P.chalk(d, pts, edge, 9)
        P.chalk(d, [(45, 537), (343, 537)], edge, 7)
        paste_c(im, P.portrait(ep.get("photo"), 264, 280), 196, 300)
        slip = P.tile(356, 88, edge).copy()
        P.lettering(slip, P.name(ep), 178, 42, 40, INK, 326)
        paste_c(im, slip, 196, 478)
        P.lettering(im, ar_num(k + 1), 194, 124, 39, CREAM)
        if answer:
            P.lettering(im, ep.get("market_value_ar") or money_ar(self.vals[k]), 192, 609, 36, edge, 375)
        return im

    def scene(self, t, cover):
        im = self.sheet(cover).copy()
        tl = self.tl
        answer = t >= tl.reveal
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((98, 1130, 943, 1265), 60, GREENL, BRASS, 7)
        P.chalk(d, [(133, 1233), (908, 1231)], BRASS, 4)
        for k, x in enumerate([729, 312]):
            P.arrive(im, self.glass(k, answer), x, 915, t, tl.card_t[k])
        if not cover:
            if answer:
                P.reveal(
                    im, P.name(self.eps[self.win]), "الفرق " + money_ar(abs(self.vals[0] - self.vals[1]))
                )
            elif t >= tl.count_start:
                P.hint(im, "اكتب ١ أو ٢")
                P.countdown(im, t - tl.count_start, COUNT)
        return im
