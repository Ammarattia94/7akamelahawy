"""«من اللاعب؟» reel, 1080x1920 at 30 fps, about 22-28 seconds (longer careers take longer):

  0-1 s      logo                              a domino slammed, the deck shuffled, a quick tea stir
  1-2 s      «جاهز؟»                           a card slapped on the table
  from 2 s   clubs drop in, one every 0.5 s     a domino clack per club
  then       15 second counter (hint at 7.5 s) soft ticks; card riffle at the start, glass clink at the hint
  then       time's up                         referee whistle (the brand's صفّارة)
  last 3.3 s reveal: photo, name, market value card slap + domino + glass
  no background bed: only table sounds and the whistle

All sound is synthesised in code: no recordings, no licences.
"""
from __future__ import annotations

import functools
import math
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from . import ar_text as T
from ..config import ROOT
from .foley import Foley
from .card import (BRASS, CAIRO, CREAM, DEEP, GREENL, GREY, INK, RAKKAS, STEAL, H, W, Card, ar_num,
                   circle_mask, stripes)

FPS = 30
SR = 48000
COUNT_SECS = 15
TIERS = [(5, "أسطورة", BRASS, INK), (10, "جيد", STEAL, CREAM), (COUNT_SECS + 1, "عادي", GREY, INK)]
ACCENTS = (5, 10, 15)            # ticks where the tier changes
LOGO = ROOT / "assets" / "logo.jpg"


def eob(t, s=1.7):
    t -= 1
    return t * t * ((s + 1) * t + s) + 1


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def seg(t, a, b):
    return clamp((t - a) / (b - a))


@functools.lru_cache(maxsize=None)
def glyph(text, px, col, font=RAKKAS, wght=None, rtl=True):
    img, _, _ = T.render(font, text, px, wght, col, rtl)
    return img


def paste_c(base, img, cx, cy, scale=1.0, opacity=1.0, sx=None):
    sy = scale; sx = scale if sx is None else sx
    if sx != 1.0 or sy != 1.0:
        img = img.resize((max(1, int(img.width * sx)), max(1, int(img.height * sy))), Image.LANCZOS)
    if opacity < 1.0:
        img = img.copy(); img.putalpha(img.split()[3].point(lambda p: int(p * opacity)))
    base.alpha_composite(img, (int(cx - img.width / 2), int(cy - img.height / 2)))


class Timeline:
    """Intro 2 s, then one club every half second, a 15 s counter and the reveal (about 22-28 s)."""
    LOGO_END, READY_END = 1.0, 2.0
    CLUB_GAP = 0.5

    def __init__(self, n_clubs: int):
        self.n = n_clubs
        self.club0, self.pop = 2.15, 0.38
        self.gap = self.CLUB_GAP                                 # same calm pace for every career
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
    """What every حكم القهاوي video shares: the logo + «جاهز؟» intro and the H.264/AAC encode.
    A game subclass sets self.tl (with LOGO_END, dur, frames) and implements frame(t) and audio(path)."""
    INTRO_LINE = ""                                              # the line under «جاهز؟»

    # ---- intro ------------------------------------------------------------------------------
    @functools.lru_cache(maxsize=None)
    def logo_img(self, d: int = 640):
        if LOGO.exists():
            src = Image.open(LOGO).convert("RGB").resize((d, d), Image.LANCZOS)
        else:                                                # no logo file: the name on green
            src = Image.new("RGB", (d, d), GREENL)
            T.blit(src, (d // 2, d // 2), RAKKAS, "حكم القهاوي", 110, None, BRASS, anchor="mm")
        out = Image.new("RGBA", (d + 24, d + 24), (0, 0, 0, 0)); dd = ImageDraw.Draw(out)
        dd.ellipse([0, 0, d + 23, d + 23], fill=BRASS + (255,))
        out.paste(src, (12, 12), circle_mask(d))
        return out

    @functools.lru_cache(maxsize=1)
    def intro_bg(self):
        return stripes().convert("RGBA")

    def intro(self, t: float) -> Image.Image:
        tl = self.tl
        base = self.intro_bg().copy()
        if t < tl.LOGO_END:
            p = seg(t, 0.0, 0.35); out = seg(t, 0.85, 1.0)
            paste_c(base, self.logo_img(), W // 2, 820, scale=(0.55 + 0.45 * eob(p)) * (1 + 0.15 * out),
                    opacity=max(0.0, 1 - out))
        else:
            p = seg(t, 1.0, 1.3)
            paste_c(base, glyph("جاهز؟", 250, BRASS), W // 2, 760, scale=0.5 + 0.5 * eob(p))
            q = seg(t, 1.2, 1.45)
            if q > 0:
                paste_c(base, glyph(self.intro_line(), 64, CREAM, font=CAIRO, wght=900), W // 2, 1010, opacity=q)
        return base

    def intro_line(self) -> str:
        return self.INTRO_LINE

    # ---- encode -----------------------------------------------------------------------------
    def render(self, out: Path, ffmpeg: str | None = None, progress=None) -> Path:
        if ffmpeg is None:
            import imageio_ffmpeg
            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        out.parent.mkdir(parents=True, exist_ok=True)
        wav = self.audio(out.with_suffix(".wav"))
        cmd = [ffmpeg, "-y", "-loglevel", "error",
               "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "pipe:0",
               "-i", str(wav),
               "-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p", "-preset", "medium", "-crf", "19",
               "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-shortest", "-movflags", "+faststart", str(out)]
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
    def intro_line(self) -> str:
        return f"خمّن اللاعب في {ar_num(COUNT_SECS)} {'ثواني' if COUNT_SECS <= 10 else 'ثانية'}"

    def __init__(self, ep: dict):
        self.ep = ep
        self.card = Card(ep)
        self.tl = Timeline(len(ep["career"]))
        c = self.card
        self.base_static = c.static(with_badge=True)
        self.base_full = c.full(with_badge=True)
        self.base_full_nobadge = c.full(with_badge=False)

    # ---- sprites ----------------------------------------------------------------------------
    @functools.lru_cache(maxsize=None)
    def tier_pill(self, name, fill, tc):
        return Card._pill(name, 48, fill, tc, bh=76)

    @functools.lru_cache(maxsize=None)
    def name_banner(self, max_w: int = 780):
        """Name + current club. Fonts shrink until the banner fits max_w (stays clear of the
        like/comment column on the right)."""
        name, club = self.ep["name_ar"], self.ep["club_ar"]
        nf, cf, pad = 84, 48, 30
        while True:
            nw = T.width(RAKKAS, name, nf, None); cw = T.width(CAIRO, club, cf, 900)
            bw = int(max(nw, cw)) + 120
            if bw <= max_w or nf <= 50:
                break
            nf -= 4; cf = max(34, cf - 2)
        bw = min(bw, max_w); bh = 215
        img = Image.new("RGBA", (bw + 2 * pad, bh + 2 * pad), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
        x0 = y0 = pad; cx = x0 + bw // 2
        d.rounded_rectangle([x0 - 8, y0 - 8, x0 + bw + 8, y0 + bh + 8], radius=40, outline=INK + (255,), width=7)
        d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=34, fill=GREENL + (255,), outline=BRASS + (255,), width=8)
        T.blit(img, (cx, y0 + 76), RAKKAS, name, nf, None, BRASS, anchor="mm", soff=5)
        d.line([x0 + 55, y0 + 134, x0 + bw - 55, y0 + 134], fill=BRASS + (255,), width=3)
        T.blit(img, (cx, y0 + 174), CAIRO, club, cf, 900, CREAM, anchor="mm", soff=4)
        return img

    @functools.lru_cache(maxsize=None)
    def fact_pill(self):
        mv = self.ep.get("market_value_ar")
        return Card._pill(f"القيمة السوقية: {mv}", 38, BRASS, INK) if mv else None

    def ring(self, base, frac, col):
        """Counter ring hugging the round photo, with a cream head on the moving end."""
        c = self.card
        R = c.RING_R; box = [c.PCX - R, c.PCY - R, c.PCX + R, c.PCY + R]
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
        d.arc(box, 0, 360, fill=(255, 255, 255, 45), width=16)
        if frac > 0:
            d.arc(box, -90, -90 + 360 * clamp(frac), fill=col + (255,), width=18)
            ang = math.radians(-90 + 360 * clamp(frac))
            hx, hy = c.PCX + R * math.cos(ang), c.PCY + R * math.sin(ang)
            d.ellipse([hx - 15, hy - 15, hx + 15, hy + 15], fill=CREAM + (255,), outline=INK + (255,), width=3)
        base.alpha_composite(ov)

    def badge(self, base, t):
        """Level badge, flipping (squash on x) into the hint badge at hint_at."""
        tl, c = self.tl, self.card
        p = seg(t, tl.hint_at - 0.2, tl.hint_at + 0.2)
        if p <= 0:
            return False                                   # level badge is in the base layer
        if p < 0.5:
            paste_c(base, c.difficulty_badge(), W // 2, c.BADGE_Y, sx=max(0.02, 1 - p * 2), scale=1.0)
        else:
            paste_c(base, c.hint_badge(), W // 2, c.BADGE_Y, sx=max(0.02, (p - 0.5) * 2) if p < 1 else 1.0)
        return True

    # ---- frames -----------------------------------------------------------------------------
    REVEAL_TOP = 528            # the reveal darkens everything below the header + hint
    REVEAL_D = 470              # revealed photo diameter

    def reveal_layout(self):
        """Photo, name banner, value pill, handle: stacked inside y 528-1540."""
        ph = self.REVEAL_D + 32
        y_photo = self.REVEAL_TOP + 26 + ph // 2
        y_name = y_photo + ph // 2 + 18 + 137
        y_fact = y_name + 137 + 52
        y_handle = y_fact + 76
        return y_photo, y_name, y_fact, y_handle

    def frame(self, t: float) -> Image.Image:
        tl, c = self.tl, self.card
        q = int(c.D * 0.62)
        if t < tl.READY_END - 0.15:
            return self.intro(t).convert("RGB")
        if t < tl.count_start:                                   # clubs filling their slots
            base = self.base_static.copy(); d = ImageDraw.Draw(base)
            shown = sum(1 for i in range(tl.n) if t >= tl.club_t(i))
            c.draw_connectors(d, shown - 1)
            for i in range(shown):
                tp = seg(t, tl.club_t(i), tl.club_t(i) + tl.pop)
                c.place_coin(base, i, pop=max(0.05, eob(tp)) if tp < 1 else 1.0)
            self.ring(base, 0, BRASS)
            paste_c(base, glyph("؟", q, CREAM), c.PCX, c.PCY)
            x = seg(t, tl.READY_END - 0.15, tl.READY_END)
            if x < 1:
                base = Image.blend(self.intro(t), base, x)
        elif t < tl.reveal:
            base = (self.base_full_nobadge if t >= tl.hint_at - 0.2 else self.base_full).copy()
            self.badge(base, t)
            num = int(c.D * 0.5)
            if t < tl.count_end:                                 # counter
                el = t - tl.count_start; sec = min(COUNT_SECS, int(el))
                name, fill, tc = next((n, f, k) for lim, n, f, k in TIERS if sec < lim)
                self.ring(base, el / COUNT_SECS, fill)
                sub = el - int(el); pop = 1.0 + 0.14 * (1 - clamp(sub * 4))
                paste_c(base, glyph(ar_num(sec), num, CREAM, rtl=False), c.PCX, c.PCY - c.D * 0.05, scale=pop)
                paste_c(base, self.tier_pill(name, fill, tc), c.PCX, c.PCY + c.RING_R)
            else:                                                # buzzer hold
                self.ring(base, 1.0, GREY)
                paste_c(base, glyph(ar_num(COUNT_SECS), num, CREAM, rtl=False), c.PCX, c.PCY - c.D * 0.05)
                fl = seg(t, tl.count_end, tl.count_end + 0.15)
                if fl < 1:
                    base.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, int(120 * (1 - fl)))))
        else:                                                    # reveal
            base = self.base_full_nobadge.copy()
            paste_c(base, c.hint_badge(), W // 2, c.BADGE_Y)
            rp = t - tl.reveal
            dim = Image.new("RGBA", (W, H - self.REVEAL_TOP), DEEP + (int(232 * seg(t, tl.reveal, tl.reveal + 0.4)),))
            base.alpha_composite(dim, (0, self.REVEAL_TOP))
            y_photo, y_name, y_fact, y_handle = self.reveal_layout()
            fade = seg(t, tl.reveal, tl.reveal + 0.5)
            paste_c(base, c.photo_reveal(self.REVEAL_D), W // 2, y_photo, scale=0.86 + 0.14 * eob(fade), opacity=fade)
            if rp < 0.18:
                base.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, int(150 * (1 - rp / 0.18)))))
            nb = seg(t, tl.reveal + 0.35, tl.reveal + 0.7)
            if nb > 0:
                paste_c(base, self.name_banner(), W // 2, y_name, scale=0.9 + 0.1 * eob(nb), opacity=nb)
            fp = seg(t, tl.reveal + 0.8, tl.reveal + 1.1)
            if fp > 0 and self.fact_pill() is not None:
                paste_c(base, self.fact_pill(), W // 2, y_fact, scale=0.9 + 0.1 * eob(fp), opacity=fp)
            hp = seg(t, tl.reveal + 1.2, tl.reveal + 1.6)
            if hp > 0:
                paste_c(base, self.handle(), W // 2, y_handle, opacity=hp)
        fout = seg(t, tl.dur - 0.3, tl.dur)
        if fout > 0:
            base.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, int(255 * fout))))
        return base.convert("RGB")

    @functools.lru_cache(maxsize=None)
    def handle(self):
        img = Image.new("RGBA", (700, 70), (0, 0, 0, 0))
        T.blit(img, (350, 35), CAIRO, "تابعنا لتحدي جديد كل يوم", 34, 800, BRASS, anchor="mm", soff=3)
        return img

    # ---- sound: domino, cards and tea (see foley.py) -------------------------------------------
    def audio(self, path: Path) -> Path:
        tl = self.tl
        f = Foley(tl.dur, self.ep.get("tm_id", 7))
        f.intro(tl.LOGO_END)
        for i in range(tl.n):                                      # each club: a domino put down
            f.put(f.domino(1.0 + 0.025 * min(i, 8)), tl.club_t(i), 0.9)
        f.put(f.riffle(), tl.count_start - 0.05, 0.5)              # counter starts: shuffle
        for k in range(COUNT_SECS + 1):
            f.put(f.tick(k in ACCENTS), tl.count_start + k, 0.35 if k in ACCENTS else 0.25)
        f.put(f.glass(1.0), tl.hint_at, 0.5)                       # hint: one clink
        f.put(f.whistle(), tl.count_end + 0.02, 0.45)              # time's up
        f.put(f.card_slap(1.3), tl.reveal, 1.0)                    # the answer, slapped down
        f.put(f.domino(0.9), tl.reveal + 0.08, 0.7)
        f.put(f.glass(1.02), tl.reveal + 0.45, 0.45)
        return f.write(path)
