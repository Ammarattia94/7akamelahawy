from functools import lru_cache

from PIL import ImageDraw

from . import pieces as P
from .card import BRASS, CREAM, GREENL, INK
from .video import FPS, BaseReel, paste_c

COUNT = 12


class ClubTimeline:
    LOGO_END, READY_END = 1.0, 2.0

    def __init__(self, n_clues: int):
        self.crest_t = 2.2
        self.count_start = 2.9
        self.clues_t = self.count_start          # all clue players land together, not one by one
        self.clue_t = (self.clues_t,) * n_clues
        self.count_end = self.count_start + COUNT
        self.reveal = self.count_end + 0.4
        self.dur = self.reveal + 4.0
        self.frames = int(FPS * self.dur)


class ClubReel(BaseReel):
    GAME = "club"

    def __init__(self, game):
        self.g = game
        self.clues = game["players"][:3]
        self.tl = tl = ClubTimeline(len(self.clues))
        self.taps = (tl.crest_t, tl.clues_t)     # one tap for the three players
        self.clocks = [(tl.count_start, COUNT)]
        self.dings = [tl.reveal]
        self.hero = tl.clue_t[-1] + 0.5
        self.setup(self.clues, "إيه النادي اللي لعبوا فيه كلهم؟")

    @lru_cache(3)
    def pane(self, answer):
        im = P.tile(469, 368, GREENL).copy()
        d = ImageDraw.Draw(im)
        d.rectangle((6, 5, 461, 360), outline=BRASS, width=6)
        if answer:                               # fully opaque until the reveal: no colour or shape leaks
            paste_c(im, P.crest(self.g["club_id"], 298), 235, 182)
        else:
            for i in range(18, 453, 7):
                d.line((i, 14, i - 2, 352), (48, 99, 79), 2)
            P.lettering(im, "؟", 235, 181, 192, CREAM, display=True)
        return im

    @lru_cache(6)
    def clue(self, k):
        ep = self.clues[k]
        im = P.tile(251, 298).copy()
        paste_c(im, P.portrait(ep.get("photo"), 204, 215), 125, 121)
        P.lettering(im, P.name(ep), 125, 261, 34, INK, 230)
        return im

    def scene(self, t, cover):
        im = self.sheet(cover).copy()
        tl = self.tl
        answer = t >= tl.reveal
        P.arrive(im, self.pane(answer), 516, 785, t, tl.crest_t)
        for k, at in enumerate(tl.clue_t):
            x = 517 + round(((len(self.clues) - 1) / 2 - k) * 278)
            P.arrive(im, self.clue(k), x, 1147, t, at)
        if not cover:
            if answer:
                P.reveal(im, self.g["club_ar"])
            elif t >= tl.count_start:
                P.countdown(im, t - tl.count_start, COUNT)
        return im
