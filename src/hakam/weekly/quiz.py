"""«اختبار الأسبوع»: the week's حكم القهاوي reels as one 16:9 4K YouTube video, posted on Friday.

The café shutter rolls up on the menu board, the week's rounds are listed, then each round (one game) gets a title
card and its questions in the order they were posted, each reel at full height in the middle of the board: the rounds
on the left with this one lit, the round and the question number on the right. The board and the shutter are painted
by Codex (assets/weekly); the board's felt is recoloured to the reels' own green so the board, the reels and the logo
are one green.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from ..games import GAMES
from ..render import pieces as P
from ..render.card import BRASS, CREAM, GREEN, GREEN2, YELLOW, ar_num
from ..render.foley import Foley
from ..render.video import paste_c
from .cut import FPS, H, RW, RX, W, Cut, duration, ease, fill, k

ART = Path(__file__).resolve().parents[3] / "assets" / "weekly"
ORDER = ["who", "duel", "odd", "club", "tf"]
MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
SKIP = 2.0          # each reel opens on the café menu choosing its game: the long video skips it


@dataclass
class Question:
    game: str
    video: Path
    name: str = ""          # the answer, for the description only
    id: str = ""            # the reel's posted.json id (a weekly video never repeats one)


def title_of(game: str) -> str:
    return GAMES[game]["title"] if game in GAMES else "مين سجّل الجون؟"


def questions_ar(n: int) -> str:
    if n == 1:
        return "سؤال واحد"
    if n == 2:
        return "سؤالين"
    return f"{ar_num(n)} {'أسئلة' if n <= 10 else 'سؤال'}"


def date_ar(d: date) -> str:
    """«الجمعة ١٨ ديسمبر»: the weekday and the date (the video is normally posted on a Friday)."""
    days = ("الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد")
    return f"{days[d.weekday()]} {ar_num(d.day)} {MONTHS[d.month - 1]}"


@lru_cache(256)
def _letters(s: str, size: int, col: tuple, width: int, display: bool) -> Image.Image:
    g = P.letters(str(s), k(size), tuple(col), display)
    if g.width > k(width):
        g = g.resize((k(width), round(g.height * k(width) / g.width)), Image.Resampling.LANCZOS)
    return g


def text(im, s, x, y, size, col=CREAM, width=1600, display=False, opacity=1.0):
    """The reels' own clear lettering (Cairo Black, dark outline), centred at (x, y) in 1080p units."""
    if opacity > 0:
        paste_c(im, _letters(s, size, tuple(col), width, display), k(x), k(y), 1, opacity)


def match_green(im: Image.Image) -> Image.Image:
    """Repaint the Codex board's felt in the reels' bottle-green stripes; the brass frame and chips stay."""
    a = np.asarray(im.convert("RGB")).astype(np.float32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    felt = np.clip((g - r - 25) / 25, 0, 1) * np.clip((g - b * 0.6 - 15) / 20, 0, 1)
    band = round(80 * RW / 1080)
    yy, xx = np.mgrid[0:a.shape[0], 0:a.shape[1]]
    dark = ((xx - yy) // band) % 2 == 0
    target = np.where(dark[..., None], np.array(GREEN2, np.float32), np.array(GREEN, np.float32))
    src = np.median(a[felt > 0.9], 0)
    out = a * (1 - felt[..., None]) + (target + (a - src) * 0.7) * felt[..., None]
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).convert("RGBA")


class Quiz:
    def __init__(self, questions: list[Question], friday: date, work: Path, preset: str = "fast"):
        self.qs = sorted(questions, key=lambda q: ORDER.index(q.game) if q.game in ORDER else 99)  # stable: post order
        self.rounds = [g for g in ORDER if any(q.game == g for q in self.qs)]
        self.friday = friday
        self.board = match_green(Image.open(ART / "hk_board.png").convert("RGBA").resize((W, H), Image.Resampling.LANCZOS))
        self.shutter = fill(Image.open(ART / "hk_shutter.png").convert("RGBA"))
        self.logo_img = Image.open(ART / "logo_cut.png").convert("RGBA")
        self.cut = Cut(work, self.board, preset)
        self.work = work

    def logo(self, size):
        lg = self.logo_img
        return lg.resize((k(size), round(lg.height * k(size) / lg.width)), Image.Resampling.LANCZOS)

    def wav(self, name: str, f: Foley) -> Path:
        return f.write(self.work / f"{name}.wav")

    # ---- the parts ---------------------------------------------------------------------------------------------
    def intro_frame(self, t: float, base: Image.Image) -> Image.Image:
        im = base.copy()
        if t >= 1.6:                                  # the title, lettered from right to left
            g = Image.new("RGBA", (W, H))
            text(g, "اختبار الأسبوع", 960, 330, 140, CREAM, 1300, display=True)
            p = ease((t - 1.9) / 1.4)
            mask = Image.new("L", (W, H), 0)
            ImageDraw.Draw(mask).rectangle((W - round(W * p), 0, W, H), 255)
            im.alpha_composite(Image.composite(g, Image.new("RGBA", (W, H)), mask))
            text(im, f"{questions_ar(len(self.qs))} من القهوة · {date_ar(self.friday)}", 960, 460, 50,
                 YELLOW, 1200, opacity=ease((t - 3.2) * 2.5))
        step = min(92, 420 / max(1, len(self.rounds) - 1))
        for i, g_ in enumerate(self.rounds):          # the week's rounds, like the menu
            o = ease((t - 4.3 - i * 0.4) * 3)
            if o:
                y = 560 + i * step if len(self.rounds) <= 5 else 545 + i * step
                text(im, title_of(g_), 1030, y, 60, CREAM, 380, opacity=o)
                paste_c(im, P.icon(g_), k(1280), k(y), 0.62 * 2, o)
                text(im, f"الجولة {ar_num(i + 1)}", 700, y, 42, YELLOW, 220, opacity=o)
        if t < 1.8:
            im.alpha_composite(self.shutter, (0, round(-H * ease((t - 0.1) / 1.6))))
        return im

    def intro(self):
        seconds = 5.6 + 0.4 * len(self.rounds)
        f = Foley(seconds)
        for i in range(14):                           # the shutter rolls up: a run of soft ticks
            f.put(f.tick(), 0.15 + i * 0.08, 0.5)
        f.put(f.glass(1.0), 1.75)
        for i in range(len(self.rounds)):
            f.put(f.domino(1 + i * 0.06), 4.3 + i * 0.4)
        base = self.board.copy()
        paste_c(base, self.logo(150), k(960), k(150))
        self.cut.frames(lambda t: self.intro_frame(t, base), seconds, self.wav("intro", f))
        return self.intro_frame(seconds, base)          # the cover's picture

    def round_card(self, n: int, game: str, count: int):
        f = Foley(3.0)
        f.put(f.whistle(), 0.25, 0.7)
        f.put(f.glass(0.9), 0.7)

        def draw(t):
            im = self.board.copy()
            text(im, f"الجولة {ar_num(n)}", 960, 300, 72, YELLOW, 800, opacity=ease((t - 0.1) * 3))
            paste_c(im, P.icon(game), k(960), k(450), 1.4 * 2, ease((t - 0.3) * 3))
            text(im, title_of(game), 960, 620, 150, CREAM, 1500, display=True, opacity=ease((t - 0.45) * 3))
            text(im, questions_ar(count), 960, 810, 56, CREAM, 900, opacity=ease((t - 0.9) * 3))
            return im

        self.cut.frames(draw, 3.0, self.wav(f"round{n}", f), chapter=f"الجولة {ar_num(n)}: {title_of(game)}")

    def panel(self, n: int, game: str, q_no: int) -> Image.Image:
        """Right: where we are. Left: the rounds, this one lit. Middle (left empty): the question at full height."""
        im = self.board.copy()
        d = ImageDraw.Draw(im)
        d.rectangle((RX - k(6), 0, RX + RW + k(5), H), outline=BRASS, width=k(6))
        paste_c(im, self.logo(120), k(1615), k(170))
        paste_c(im, P.icon(game), k(1615), k(370), 1.1 * 2)
        text(im, f"الجولة {ar_num(n)}", 1615, 490, 54, YELLOW, 500)
        text(im, title_of(game), 1615, 585, 76, CREAM, 520)
        text(im, f"سؤال {ar_num(q_no)} من {ar_num(len(self.qs))}", 1615, 700, 48, CREAM, 500)
        text(im, "الجولات", 305, 300, 56, YELLOW, 400)
        step = min(100, 520 / max(1, len(self.rounds)))
        for i, g_ in enumerate(self.rounds):
            y = 400 + i * step
            on = g_ == game
            text(im, title_of(g_), 280, y, 52 if on else 46, YELLOW if on else CREAM, 440, opacity=1 if on else 0.8)
            paste_c(im, P.icon(g_, YELLOW if on else BRASS), k(490), k(y), 1.0, 1 if on else 0.8)
        return im

    def end(self):
        f = Foley(5.0)
        f.put(f.glass(1.1, 0.9), 0.3)

        def draw(t):
            im = self.board.copy()
            paste_c(im, self.logo(170), k(960), k(230), 1, ease(t * 3))
            text(im, "خلص اختبار الأسبوع", 960, 470, 120, CREAM, 1500, display=True, opacity=ease((t - 0.2) * 3))
            text(im, "أصعب سؤال كان رقم كام؟ قولنا في الكومنتس", 960, 640, 60, YELLOW, 1500, opacity=ease((t - 0.8) * 3))
            text(im, "واشترك عشان اختبار الجمعة الجاية", 960, 760, 54, CREAM, 1500, opacity=ease((t - 1.4) * 3))
            return im

        self.cut.frames(draw, 5.0, self.wav("end", f))

    # ---- the whole video ---------------------------------------------------------------------------------------
    def build(self, out: Path, log=print) -> tuple[Path, Image.Image]:
        cover = self.intro()
        q_no = 0
        for n, game in enumerate(self.rounds, 1):
            mine = [q for q in self.qs if q.game == game]
            self.round_card(n, game, len(mine))
            for q in mine:
                q_no += 1
                log(f"question {q_no}/{len(self.qs)} ({game})")
                seconds = max(3.0, duration(q.video) - SKIP)
                self.cut.clip(self.panel(n, game, q_no), q.video, SKIP, seconds)
        self.end()
        return self.cut.join(out), cover

    def description(self) -> str:
        chapters = self.cut.chapters("")
        lines = [f"اختبار الأسبوع من حكم القهاوي ☕ {questions_ar(len(self.qs))} كورة في فيديو واحد: "
                 "كل ألعاب الأسبوع من القهوة. وقّف الفيديو قبل ما الإجابة تبان، وعدّ إجاباتك الصح!",
                 "", "قولنا جبت كام من " + ar_num(len(self.qs)) + " في الكومنتس 👇"]
        if chapters:
            lines += ["", chapters]
        lines += ["", "كل يوم ٥ أسئلة جديدة في الشورتس، وكل جمعة اختبار الأسبوع.",
                  "", "#حكم_القهاوي #كورة #كرة_القدم #football #footballquiz"]
        return "\n".join(lines)

    def title(self) -> str:
        return f"اختبار الأسبوع ☕ {questions_ar(len(self.qs))} كورة من حكم القهاوي | {date_ar(self.friday)}"
