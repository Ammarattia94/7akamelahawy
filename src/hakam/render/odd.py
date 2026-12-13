from functools import lru_cache

from PIL import Image, ImageDraw

from . import pieces as P
from .card import CREAM, INK, RED, YELLOW, ar_num
from .video import FPS, BaseReel, paste_c

COUNT = 12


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
    GAME = "odd"

    def __init__(self, game):
        self.g = game
        self.players = game["players"]
        self.odd = game["odd"]
        self.tl = tl = OddTimeline()
        self.taps = tl.tile_t
        self.clocks = [(tl.count_start, COUNT)]
        self.dings = [tl.reveal]
        self.hero = tl.count_start + 1
        self.setup(self.players, "تلاتة لعبوا في نفس النادي.. مين لأ؟")

    @lru_cache(12)
    def domino(self, k, answer):
        ep = self.players[k]
        slip = P.tile(386, 317, YELLOW if answer and k == self.odd else CREAM).copy()
        d = ImageDraw.Draw(slip)
        flip = k == 2
        x = 332 if flip else 53
        px = 146 if flip else 239
        P.chalk(d, [(2 * x // 3 + px // 3, 14), (2 * x // 3 + px // 3, 302)], INK, 4)
        paste_c(slip, P.portrait(ep.get("photo"), 216, 220), px, 126)
        P.lettering(slip, P.name(ep), px, 275, 36, INK, 257)
        P.lettering(slip, ar_num(k + 1), x, 220, 65, RED, 70, True)
        for i in range(k + 1):
            u = x + (-17 if i % 2 else 17)
            v = 69 + 24 * i
            d.ellipse((u - 9, v - 9, u + 9, v + 9), INK)
        return slip.rotate((1, -1, -4, 2)[k], expand=True, resample=Image.Resampling.BICUBIC)

    def scene(self, t, cover):
        im = self.sheet(cover).copy()
        tl = self.tl
        answer = t >= tl.reveal
        for k, (x, y) in enumerate([(727, 761), (311, 769), (729, 1112), (308, 1106)]):
            P.arrive(im, self.domino(k, answer), x, y, t, tl.tile_t[k])
        if not cover:
            if answer:
                P.reveal(im, P.name(self.players[self.odd]), "التلاتة لعبوا في " + self.g["club_ar"])
            elif t >= tl.count_start:
                P.countdown(im, t - tl.count_start, COUNT)
        return im
