"""Shared 30 fps menu and reel encoder."""

from __future__ import annotations

import functools
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

from ..config import ROOT
from ..games import GAMES as SCHEDULED
from . import ar_text as T
from .card import BRASS, INK, RAKKAS, Card, H, W, ar_num
from .card import CAIRO as CAIRO
from .card import CREAM as CREAM
from .card import stripes as stripes
from .foley import Foley

FPS = 30
SR = 48000
COUNT_SECS = 15
LOGO = ROOT / "assets" / "logo.jpg"


@functools.lru_cache(maxsize=220)
def glyph(text, px, col, font=RAKKAS, wght=None, rtl=True):
    img, _, _ = T.render(font, text, px, wght, col, rtl)
    return img


def paste_c(base, img, cx, cy, scale=1.0, opacity=1.0, sx=None):
    sy = scale
    sx = scale if sx is None else sx
    if sx != 1.0 or sy != 1.0:
        img = img.resize((max(1, int(img.width * sx)), max(1, int(img.height * sy))), Image.LANCZOS)
    if opacity < 1.0:
        img = img.copy()
        img.putalpha(img.split()[3].point(lambda p: int(p * opacity)))
    base.alpha_composite(img, (int(cx - img.width / 2), int(cy - img.height / 2)))


class Timeline:
    """Intro 2 s, then one club every half second, a 15 s counter and the reveal (about 22-28 s)."""

    LOGO_END, READY_END = 1.0, 2.0
    CLUB_GAP = 0.5

    def __init__(self, n_clubs: int):
        self.n = n_clubs
        self.club0, self.pop = 2.15, 0.38
        self.gap = self.CLUB_GAP  # same calm pace for every career
        self.clubs_end = self.club0 + (n_clubs - 1) * self.gap + self.pop
        self.count_start = self.clubs_end + 0.4
        self.hint_at = self.count_start + COUNT_SECS / 2
        self.count_end = self.count_start + COUNT_SECS
        self.reveal = self.count_end + 0.4
        self.dur = self.reveal + 3.3
        self.frames = int(FPS * self.dur)

    def club_t(self, i):
        return self.club0 + i * self.gap


class BaseReel:
    GAMES = {**{k: v["title"] for k, v in SCHEDULED.items()}, "goal": "مين سجّل الجون؟"}
    GAME: str

    @functools.cached_property
    def cues(self):
        from .menu import route

        return route(tuple(self.GAMES), self.GAME, self.episode_id, round(self.tl.LOGO_END * FPS))

    def intro(self, t):
        from .menu import draw

        return draw(self, t)

    def setup(self, episodes, question):
        self.episode_id = "|".join(str(e.get("id", e.get("tm_id", ""))) for e in episodes)
        self.question = question

    @functools.lru_cache(3)
    def sheet(self, cover=False):
        from .pieces import header

        return header(self.GAME, self.GAMES[self.GAME], self.question, cover)

    def frame(self, t):
        if t < self.tl.READY_END:
            return self.intro(t).convert("RGB")
        return self.scene(t, False).convert("RGB")

    def cover(self):
        from .pieces import cover

        return cover(self.scene(self.hero, True), self.question)

    def audio(self, path):
        f = Foley(self.tl.dur)
        f.intro(self.tl.LOGO_END, self.cues)
        for at in self.taps:
            f.put(f.domino(), at, 0.55)
        for start, seconds in self.clocks:
            f.clock(start, seconds)
        for at in self.dings:
            f.put(f.glass(), at, 0.42)
        return f.write(path)

    def render(self, out: Path, ffmpeg: str | None = None, progress=None) -> Path:
        if ffmpeg is None:
            import imageio_ffmpeg

            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        out.parent.mkdir(parents=True, exist_ok=True)
        wav = self.audio(out.with_suffix(".wav"))
        cmd = [
            ffmpeg,
            "-y",
            "-loglevel",
            "error",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{W}x{H}",
            "-r",
            str(FPS),
            "-i",
            "pipe:0",
            "-i",
            str(wav),
            "-c:v",
            "libx264",
            "-profile:v",
            "high",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            "veryfast",
            "-crf",
            "19",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            str(SR),
            "-shortest",
            "-movflags",
            "+faststart",
            str(out),
        ]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        try:
            for i in range(self.tl.frames):
                p.stdin.write(self.frame(i / FPS).tobytes())
                if progress and i % 90 == 0:
                    progress(i, self.tl.frames)
        finally:
            p.stdin.close()
            rc = p.wait()
            wav.unlink(missing_ok=True)
        if rc != 0:
            raise RuntimeError(f"ffmpeg failed ({rc})")
        return out


class Reel(BaseReel):
    GAME = "who"

    def __init__(self, ep):
        self.ep = ep
        self.card = Card(ep)
        self.tl = tl = Timeline(len(ep["career"]))
        self.hero = tl.count_start + 1
        self.taps = [tl.club_t(i) for i in range(tl.n)]
        self.clocks = [(tl.count_start, COUNT_SECS)]
        self.dings = [tl.hint_at, tl.reveal]
        self.setup([ep], "مين لعب للأندية دي بالترتيب؟")

    @functools.lru_cache(3)
    def path_layer(self, n, cover):
        from . import pieces as P

        im = self.sheet(cover).copy()
        d = ImageDraw.Draw(im)
        dc = self.card._cover_size()
        positions = self.card._cover_positions(dc, self.card.COVER_TOP, self.card.COVER_BOTTOM)
        for i in range(1, n):
            x, y = positions[i - 1]
            u, v = positions[i]
            bend = 97 if x > 516 else -97
            points = [(x, y), (u, v)] if y == v else [(x, y), (x + bend, y), (u + bend, v), (u, v)]
            P.chalk(d, points, BRASS, 5, i)
        for i, (x, y) in enumerate(positions):
            if i >= n:
                P.lettering(im, "؟", x, y, 72, BRASS, display=True)
                continue
            item = self.ep["career"][i]
            slip = P.tile(151, 187).copy()
            paste_c(slip, P.crest(item.get("club_id"), 114), 76, 73)
            P.lettering(slip, ar_num(item.get("year", "")), 76, 157, 34, INK)
            if item.get("loan"):
                ImageDraw.Draw(slip).polygon([(0, 3), (33, 3), (0, 35)], P.RED)
            if dc != 151:
                slip = slip.resize((dc, round(dc * 187 / 151)), Image.Resampling.LANCZOS)
            paste_c(
                im,
                slip.rotate((2, -3, 1, -1)[i % 4], expand=True, resample=Image.Resampling.BICUBIC),
                x,
                y,
            )
        return im

    @functools.cached_property
    def answer_photo(self):
        from . import pieces as P

        paper = P.tile(535, 645).copy()
        paste_c(paper, P.portrait(self.ep.get("photo"), 493, 496), 267, 270)
        P.lettering(paper, P.name(self.ep), 267, 577, 72, INK, 493, True)
        return paper.rotate(-3, expand=True, resample=Image.Resampling.BICUBIC)

    def scene(self, t, cover):
        from . import pieces as P

        tl = self.tl
        if t >= tl.reveal:
            im = self.sheet().copy()
            P.arrive(im, self.answer_photo, 528, 913, t, tl.reveal)
            P.reveal(
                im,
                self.ep.get("club_ar") or self.ep.get("club_en", ""),
                self.ep.get("market_value_ar", ""),
            )
            return im
        im = self.path_layer(sum(t >= at for at in self.taps), cover).copy()
        if not cover:
            if t >= tl.hint_at:
                P.hint(im, self.ep.get("position_ar") or self.ep.get("nation_ar", ""))
            elif any(c.get("loan") for c in self.ep["career"]):
                P.hint(im, "العلامة الحمرا إعارة")
            if t >= tl.count_start:
                P.countdown(im, t - tl.count_start, COUNT_SECS)
        return im
