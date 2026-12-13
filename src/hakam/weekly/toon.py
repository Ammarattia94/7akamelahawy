"""Toon Ammar «this week's legends»: the week's films as one 16:9 4K YouTube video, posted on Friday.

A storybook we read together: an open book painted by Codex (assets/weekly/ta_book.png) lies on the table. The left
page carries the words (the title page, the contents, each chapter's name, "the end"); the right page carries the
picture: the Toon Ammar intro, the week's covers, each film in full, the outro. Going from one story to the next turns
the page. The films' own intro and outro are trimmed off, so they play once. No blur, no zooms, no moving titles: the
only motion besides the films is the page turning.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from ..render.foley import Foley
from .cut import FPS, H, W, Cut, duration, ease, k, run

ART = Path(__file__).resolve().parents[3] / "assets" / "weekly"
LUCKY = str(ART / "LuckiestGuy-Regular.ttf")
INK, RED, MAT = (46, 31, 22), (206, 72, 38), (252, 247, 236)

# The book, in 1080p layout units: the painting (1536x1024) is fitted to the frame's height and the wood at both
# sides is drawn out to fill 16:9 (its grain runs across, so it continues naturally).
SPINE = 959
LEFT = (298, 84, 909, 918)                 # where the words go (inside the left page)
RIGHT = (1004, 84, 1614, 918)              # where the picture goes (inside the right page)
TURN_L = (255, 56, SPINE, 952)             # the whole pages, for the page turn
TURN_R = (SPINE, 56, 1652, 952)
FILM_H = 780                               # a film on the right page: 9:16, 780 tall (1560 px in 4K)


@dataclass
class Story:
    slug: str
    name: str          # "Pelé"
    sub: str           # "A promise to his father"
    cover: Path
    film: Path
    youtube: str = ""


@lru_cache(1)
def book() -> Image.Image:
    src = Image.open(ART / "ta_book.png").convert("RGB")
    s = H / src.height
    body = src.resize((round(src.width * s), H), Image.Resampling.LANCZOS)
    side = (W - body.width) // 2
    out = Image.new("RGB", (W, H))
    out.paste(body, (side, 0))
    edge = k(40)
    out.paste(body.crop((0, 0, edge, H)).resize((side + 2, H), Image.Resampling.BICUBIC), (0, 0))
    out.paste(body.crop((body.width - edge, 0, body.width, H)).resize((W - side - body.width + 2, H),
                                                                       Image.Resampling.BICUBIC), (side + body.width - 2, 0))
    return out.convert("RGBA")


def font(px: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(LUCKY, px)


def words(im, s, x, y, size, col=INK, width=560, opacity=1.0, edge=False):
    """Luckiest Guy, in capitals, printed on the page: ink, or red with a thin ink edge. Centred at (x, y)."""
    s = s.upper()
    px = k(size)
    f = font(px)
    while px > 12 and f.getlength(s) > k(width):
        px = round(px * 0.93)
        f = font(px)
    layer = Image.new("RGBA", im.size)
    ImageDraw.Draw(layer).text((k(x), k(y)), s, font=f, fill=col, anchor="mm",
                               stroke_width=max(2, px // 20) if edge else 0, stroke_fill=INK)
    if opacity < 1:
        layer.putalpha(layer.getchannel("A").point(lambda v: round(v * opacity)))
    im.alpha_composite(layer)


def flourish(im, x, y, w=220):
    """A small ink rule with a dot, like a storybook's chapter ornament."""
    d = ImageDraw.Draw(im)
    d.line((k(x - w / 2), k(y), k(x - 14), k(y)), INK, k(3))
    d.line((k(x + 14), k(y), k(x + w / 2), k(y)), INK, k(3))
    d.ellipse((k(x - 7), k(y - 7), k(x + 7), k(y + 7)), RED)


def film_box(h: float = FILM_H) -> tuple[int, int, int, int]:
    """(x, y, w, h) in 4K pixels of a 9:16 picture centred on the right page."""
    cx, cy = (RIGHT[0] + RIGHT[2]) / 2, (RIGHT[1] + RIGHT[3]) / 2
    hh = k(h)
    ww = round(hh * 9 / 16) // 2 * 2
    return round(k(cx) - ww / 2), round(k(cy) - hh / 2), ww, hh


def mat(im, box) -> None:
    """A pasted-in picture: a cream border, a thin ink line and a soft shadow on the paper."""
    x, y, w, h = box
    b = k(9)
    sh = Image.new("RGBA", im.size)
    ImageDraw.Draw(sh).rectangle((x - b + k(6), y - b + k(9), x + w + b + k(6), y + h + b + k(9)), (40, 25, 10, 110))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(k(7))))
    d = ImageDraw.Draw(im)
    d.rectangle((x - b, y - b, x + w + b, y + h + b), MAT, INK, k(2))


def chime(f: Foley, t: float, freq: float = 660, vol: float = 0.6) -> None:
    f.put(f.tone(freq, 0.9, 5.0, (1, 0.35, 0.12)), t, vol)


def turn_frame(s0: Image.Image, s1: Image.Image, p: float) -> Image.Image:
    """The right page of spread s0 turns over onto the left; underneath, spread s1. p: 0..1."""
    L, R = [tuple(k(v) for v in b) for b in (TURN_L, TURN_R)]
    im = s1.copy()
    im.paste(s0.crop(L), L[:2])                              # the left page stays until the turning page covers it
    c = math.cos(math.pi * p)
    lift = 1 + 0.035 * math.sin(math.pi * p)                  # the page bows towards us as it turns
    if c > 0:
        page, w0, x_anchor = s0.crop(R), R[2] - R[0], R[0]
    else:
        page, w0, x_anchor = s1.crop(L), L[2] - L[0], L[2]
    w = max(1, round(w0 * abs(c)))
    hh = round((R[3] - R[1]) * lift)
    page = page.convert("RGB").resize((w, hh), Image.Resampling.BILINEAR)
    a = np.asarray(page).astype(np.float32)
    x = np.linspace(0, 1, w)[None, :, None]
    if c < 0:
        x = 1 - x                                            # the free edge is on the far side from the spine
    a *= (1 - 0.32 * (1 - abs(c))) * (1 - 0.18 * x * (1 - abs(c)))   # darker as it stands up, at its free edge
    page = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    y = (R[1] + R[3]) // 2 - hh // 2
    px = x_anchor if c > 0 else x_anchor - w
    # the soft shadow it throws on the page below, just beyond its free edge
    band = round(k(140) * (1 - abs(c)) + k(10))
    shadow = Image.new("RGBA", (band, R[3] - R[1]), (30, 18, 8, 0))
    g = np.linspace(110 * (1 - abs(c)) + 20, 0, band).astype(np.uint8)
    shadow.putalpha(Image.fromarray(np.repeat(g[None, :], R[3] - R[1], 0)))
    if c > 0:
        im.alpha_composite(shadow, (px + w, R[1]))
    else:
        im.alpha_composite(shadow.transpose(Image.Transpose.FLIP_LEFT_RIGHT), (max(0, px - band), R[1]))
    im.paste(page, (px, y))
    return im


class Legends:
    TURN, HOLD = 1.3, 1.0

    def __init__(self, stories: list[Story], work: Path, preset: str = "fast"):
        self.stories = stories
        self.work = work
        self.cut = Cut(work, Image.new("RGB", (W, H), (0, 0, 0)), preset)
        self.intro_mp4, self.outro_mp4 = ART / "toon_intro.mp4", ART / "toon_outro.mp4"
        self.box = film_box()

    def wav(self, name: str, f: Foley) -> Path:
        return f.write(self.work / f"{name}.wav")

    def still(self, src: Path, t: float) -> Image.Image:
        out = self.work / f"still_{src.stem}_{t:.2f}.png"
        run(["-ss", f"{max(0.0, t):.3f}", "-i", str(src), "-frames:v", "1", str(out)])
        return Image.open(out).convert("RGB")

    # ---- the pages ---------------------------------------------------------------------------------------------
    def page(self, left) -> Image.Image:
        im = book().copy()
        left(im)
        mat(im, self.box)
        return im

    def with_picture(self, spread: Image.Image, frame: Image.Image) -> Image.Image:
        x, y, w, h = self.box
        im = spread.copy()
        im.paste(frame.convert("RGB").resize((w, h), Image.Resampling.LANCZOS), (x, y))
        return im

    def title_page(self, im):
        cx = (LEFT[0] + LEFT[2]) / 2
        words(im, "Toon Ammar", cx, 400, 104, RED, edge=True)
        words(im, "Football Stories", cx, 490, 46)
        flourish(im, cx, 560)
        words(im, "This week's storybook", cx, 620, 32)

    def chapter_page(self, i: int):
        s, n = self.stories[i], len(self.stories)

        def draw(im):
            cx = (LEFT[0] + LEFT[2]) / 2
            words(im, f"Chapter {i + 1} of {n}", cx, 300, 40)
            words(im, s.name, cx, 420, 120, RED, edge=True)
            words(im, s.sub, cx, 520, 40)
            flourish(im, cx, 590)
            if i + 1 < n:
                words(im, f"Next: {self.stories[i + 1].name}", cx, 860, 30)
        return draw

    def end_page(self, im):
        cx = (LEFT[0] + LEFT[2]) / 2
        words(im, "The End", cx, 400, 120, RED, edge=True)
        words(im, "See you next Friday!", cx, 500, 44)
        flourish(im, cx, 570)
        words(im, "A new story every day · @toonammar", cx, 640, 28)

    # ---- the parts ---------------------------------------------------------------------------------------------
    def turn(self, s0: Image.Image, s1: Image.Image, name: str, chapter: str = "") -> None:
        seconds = self.TURN + self.HOLD
        f = Foley(seconds)
        chime(f, 0.15, 392, 0.35)                            # clean tones only: no paper noise
        chime(f, self.TURN - 0.1, 523, 0.3)
        self.cut.frames(lambda t: turn_frame(s0, s1, ease(t / self.TURN)), seconds, self.wav(name, f),
                        chapter, fade_in=False, fade_out=False)

    def contents(self):
        """The contents page: the chapters on the left, their covers appear one by one on the right.
        Returns (draw(t), seconds, sound) for the part, so the page turn onto it can be made first."""
        n = len(self.stories)
        cx = (LEFT[0] + LEFT[2]) / 2

        def left(im):
            step = min(130, 600 / n)
            top = 560 - step * n / 2                       # the list sits in the middle of the page
            words(im, "This week", cx, max(150, top - 120), 80, RED, edge=True)
            flourish(im, cx, max(150, top - 120) + 60)
            for i, s in enumerate(self.stories):
                y = top + step * (i + 0.5)
                words(im, f"{i + 1}. {s.name}", cx, y - step * 0.17, min(52, step * 0.42), RED, edge=True)
                words(im, s.sub, cx, y + step * 0.2, min(28, step * 0.24))

        base = book().copy()
        left(base)
        cols = 1 if n == 1 else 2 if n <= 4 else 3
        rows = math.ceil(n / cols)
        cw = min((RIGHT[2] - RIGHT[0] - 60) / cols - 30, ((RIGHT[3] - RIGHT[1] - 60) / rows - 30) * 9 / 16)
        tiles = []
        for i, s in enumerate(self.stories):
            c = Image.open(s.cover).convert("RGB")
            ch = cw * c.height / c.width
            gx = RIGHT[0] + (RIGHT[2] - RIGHT[0]) * ((i % cols) + 0.5) / cols
            gy = RIGHT[1] + (RIGHT[3] - RIGHT[1]) * ((i // cols) + 0.5) / rows
            box = (round(k(gx - cw / 2)), round(k(gy - ch / 2)), k(cw), round(k(ch)))
            tiles.append((box, c.resize(box[2:], Image.Resampling.LANCZOS)))

        def draw(t, upto=None):
            im = base.copy()
            for i, (box, c) in enumerate(tiles):
                o = 1.0 if upto is not None and i < upto else ease((t - 0.4 - i * 0.8) * 2.5)
                if o <= 0:
                    continue
                layer = Image.new("RGBA", im.size)
                mat(layer, box)
                layer.paste(c, box[:2])
                layer.putalpha(layer.getchannel("A").point(lambda v: round(v * o)))
                im.alpha_composite(layer)
            return im

        seconds = 1.6 + 0.8 * n + 2.0
        f = Foley(seconds)
        for i in range(n):
            chime(f, 0.4 + i * 0.8, 523 * (1.122 ** (i % 6)), 0.5)
        return draw, seconds, f

    def clip(self, spread: Image.Image, src: Path, start: float, seconds: float, chapter: str = "",
             fade_in=False, fade_out=False) -> None:
        x, y, w, h = self.box
        self.cut.clip(spread, src, start, seconds, chapter, x=x, w=w, y=y, h=h, fade_in=fade_in, fade_out=fade_out)

    def build(self, out: Path, log=print) -> tuple[Path, Image.Image]:
        cut_in, cut_out = duration(self.intro_mp4), duration(self.outro_mp4)   # every film carries these
        title = self.page(self.title_page)
        intro_len = duration(self.intro_mp4)
        self.clip(title, self.intro_mp4, 0, intro_len, chapter="This week's storybook", fade_in=True)
        last = self.with_picture(title, self.still(self.intro_mp4, intro_len - 0.06))
        draw, seconds, f = self.contents()
        self.turn(last, draw(0), "turn0")
        self.cut.frames(draw, seconds, self.wav("contents", f), fade_in=False, fade_out=False)
        end_contents = cover = draw(seconds)
        prev = end_contents
        for i, s in enumerate(self.stories):
            log(f"story {i + 1}/{len(self.stories)}: {s.name}")
            spread = self.page(self.chapter_page(i))
            seconds = duration(s.film) - cut_in - cut_out
            self.turn(prev, self.with_picture(spread, self.still(s.film, cut_in + 0.02)), f"turn{i + 1}",
                      chapter=f"{s.name}: {s.sub}")
            self.clip(spread, s.film, cut_in, seconds)
            prev = self.with_picture(spread, self.still(s.film, cut_in + seconds - 0.06))
        end = self.page(self.end_page)
        self.turn(prev, self.with_picture(end, self.still(self.outro_mp4, 0.02)), "turn_end")
        end_page = self.cut.parts[-1][0]
        self.clip(end, self.outro_mp4, 0, duration(self.outro_mp4), fade_out=True)
        return self.cut.join(out, end_page=end_page), cover

    def title(self) -> str:
        names = [s.name for s in self.stories]
        lead = ", ".join(names[:-1]) + f" & {names[-1]}" if len(names) > 1 else names[0]
        t = f"This Week's Football Legends: {lead} | Toon Ammar"
        if len(t) > 100:
            t = f"This Week's Football Legends: {names[0]}, {names[1]} & more | Toon Ammar"
        return t[:100]

    def description(self) -> str:
        lines = ["This week on Toon Ammar: every football legend's story in one storybook. 📖⚽",
                 "Grab your coffee ☕ and read along. Every fact is checked: the sources are under each story's own video.",
                 ""]
        chapters = self.cut.chapters("")
        if chapters:
            lines += [chapters, ""]
        for s in self.stories:
            lines.append(f"• {s.name}: {s.sub}" + (f" https://youtube.com/shorts/{s.youtube}" if s.youtube else ""))
        lines += ["", "Who should be next? Tell us in the comments 👇", "Subscribe for a new football legend every day 🎬",
                  "", "Instagram: @toonammar", "#football #footballstories #animation #toonammar"]
        return "\n".join(lines)
