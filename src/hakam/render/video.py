"""«من اللاعب؟» reel, 1080x1920 at 30 fps, about 15-20 seconds, made for loops and retention:

  1) the empty path is there from the first frame; clubs pop into their slots one by one
  2) a 10 second counter with a progress ring: 0-3 أسطورة · 4-6 جيد · 7-10 عادي
     halfway, the level badge flips to a hint (position + flag)
  3) buzzer, then the reveal: round sharp photo + name banner + market value, all above Instagram's
     caption area (see card.py for the zones Instagram covers)

Sound is synthesised (no music licences needed): a calm, tense music bed under quieter effects.
"""
from __future__ import annotations

import functools
import math
import subprocess
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from . import ar_text as T
from .card import (BRASS, CAIRO, CREAM, DEEP, GREENL, GREY, INK, RAKKAS, STEAL, H, W, Card, ar_num)

FPS = 30
SR = 48000
COUNT_SECS = 10
TIERS = [(4, "أسطورة", BRASS, INK), (7, "جيد", STEAL, CREAM), (COUNT_SECS + 1, "عادي", GREY, INK)]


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
    def __init__(self, n_clubs: int):
        self.n = n_clubs
        self.club0, self.gap, self.pop = 0.35, 0.42 if n_clubs <= 8 else 0.32, 0.38
        self.clubs_end = self.club0 + (n_clubs - 1) * self.gap + self.pop
        self.count_start = self.clubs_end + 0.45
        self.hint_at = self.count_start + COUNT_SECS / 2
        self.count_end = self.count_start + COUNT_SECS
        self.reveal = self.count_end + 0.6
        self.dur = self.reveal + 3.8
        self.frames = int(FPS * self.dur)

    def club_t(self, i):
        return self.club0 + i * self.gap


class Reel:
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
        if t < tl.count_start:                                   # clubs filling their slots
            base = self.base_static.copy(); d = ImageDraw.Draw(base)
            shown = sum(1 for i in range(tl.n) if t >= tl.club_t(i))
            c.draw_connectors(d, shown - 1)
            for i in range(shown):
                tp = seg(t, tl.club_t(i), tl.club_t(i) + tl.pop)
                c.place_coin(base, i, pop=max(0.05, eob(tp)) if tp < 1 else 1.0)
            self.ring(base, 0, BRASS)
            paste_c(base, glyph("؟", q, CREAM), c.PCX, c.PCY)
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

    # ---- sound ------------------------------------------------------------------------------
    BPM = 92
    MUSIC_VOL = 1.0          # the music bed
    SFX_VOL = 0.6            # pops, ticks, buzzer, reveal: quieter so the music carries the reel

    def music(self, n: int) -> np.ndarray:
        """Calm but tense bed, A minor: soft pad + plucked arpeggio + low pulse. It thickens during
        the counter, cuts for the buzzer and resolves to A major on the reveal."""
        tl = self.tl
        out = np.zeros(n, np.float32)
        beat = 60 / self.BPM

        def hz(midi):
            return 440.0 * 2 ** ((midi - 69) / 12)

        def add(sig, t):
            i = int(t * SR)
            if i >= n:
                return
            j = min(n, i + len(sig)); out[i:j] += sig[: j - i]

        def pad(midis, t0, dur, vol):
            m = int(SR * dur); tt = np.arange(m) / SR
            env = np.minimum(1, tt / 0.6) * np.minimum(1, (dur - tt) / 0.5).clip(0)
            sig = np.zeros(m, np.float32)
            for k in midis:
                f = hz(k)
                for det in (-0.12, 0.12):                       # slight chorus
                    ph = 2 * np.pi * f * (1 + det / 100) * tt
                    sig += (np.sin(ph) + 0.25 * np.sin(2 * ph) + 0.08 * np.sin(3 * ph)).astype(np.float32)
            add(sig * env * vol / len(midis), t0)

        def pluck(midi, t0, vol, decay=5.5, dur=1.2):
            m = int(SR * dur); tt = np.arange(m) / SR; f = hz(midi)
            sig = (np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(4 * np.pi * f * tt)) * np.exp(-decay * tt)
            sig *= np.minimum(1, tt / 0.004)
            add((sig * vol).astype(np.float32), t0)

        def thump(t0, vol):
            m = int(SR * 0.35); tt = np.arange(m) / SR
            f = 45 + 70 * np.exp(-tt * 28)
            add((np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt * 9) * vol).astype(np.float32), t0)

        # i - VI - iv - V (Am F Dm E): the E major chord keeps it unresolved until the reveal
        prog = [(57, [57, 60, 64]), (53, [53, 57, 60]), (50, [50, 53, 57]), (52, [52, 56, 59])]
        bar = 4 * beat
        t, k = 0.0, 0
        while t < tl.count_end:
            root, chord = prog[k % 4]
            counting = t >= tl.count_start
            pad([c for c in chord], t, bar + 0.4, 0.07 if counting else 0.055)
            pad([root - 12], t, bar + 0.4, 0.05)
            for b in range(4):
                tb = t + b * beat
                if tb >= tl.count_end:
                    break
                thump(tb, 0.20 if b in (0, 2) else (0.12 if counting else 0.0))
                pluck(root - 24, tb, 0.10, decay=4)
                # arpeggio in eighths; during the counter it climbs an octave higher on the off-beats
                arp = chord + [chord[1] + 12]
                for e in range(2):
                    te = tb + e * beat / 2
                    if te < tl.count_end:
                        note = arp[(b * 2 + e) % 4] + 12 + (12 if counting and e == 1 else 0)
                        pluck(note, te, 0.045 if counting else 0.035)
            t += bar; k += 1
        cut = int(tl.count_end * SR)                     # silence under the buzzer
        fade = int(0.12 * SR)
        out[cut - fade:cut] *= np.linspace(1, 0, fade)
        out[cut:] = 0
        # reveal: A major, warm pad + rising bell arpeggio
        rv = tl.reveal
        pad([57, 61, 64, 69], rv, tl.dur - rv, 0.075)
        pad([45], rv, tl.dur - rv, 0.05)
        thump(rv, 0.24)
        for i, note in enumerate([69, 73, 76, 81, 85]):
            pluck(note, rv + 0.12 + i * 0.14, 0.05, decay=3, dur=2.0)
        fi = int(0.4 * SR)
        out[:fi] *= np.linspace(0, 1, fi)                # soft start
        return out * self.MUSIC_VOL

    def audio(self, path: Path) -> Path:
        tl = self.tl
        n = int(SR * tl.dur); track = np.zeros(n, np.float32)
        rng = np.random.default_rng(7)

        def add(a, t):
            i = int(t * SR); j = min(n, i + len(a))
            if i < n:
                track[i:j] += a[: j - i]

        def tone(freq, dur, vol=0.5, decay=28, square=False):
            tt = np.linspace(0, dur, int(SR * dur), False)
            w = np.sign(np.sin(2 * np.pi * freq * tt)) if square else np.sin(2 * np.pi * freq * tt)
            return (w * np.exp(-decay * tt) * vol).astype(np.float32)

        def crowd(dur=2.4, vol=0.32):
            m = int(SR * dur); nz = rng.standard_normal(m).astype(np.float32)
            nz = np.convolve(nz, np.ones(380) / 380, mode="same")
            env = np.minimum(np.linspace(0, 1, m) * 3, 1) * np.exp(-1.5 * np.linspace(0, dur, m))
            return (nz * env * vol).astype(np.float32)

        for i in range(tl.n):
            add(tone(620 + 40 * min(i, 8), 0.09, 0.45, 26), tl.club_t(i))
        add(np.concatenate([tone(1200, 0.10, 0.55, 14), tone(1600, 0.16, 0.55, 10)]), tl.count_start)
        for k in range(COUNT_SECS + 1):
            add(tone(1350 if k in (4, 7, 10) else 1050, 0.05, 0.5, 55), tl.count_start + k)
        add(np.concatenate([tone(988, 0.08, 0.4, 12), tone(1319, 0.2, 0.4, 9)]), tl.hint_at)
        add(tone(190, 0.55, 0.6, 3.2, square=True) + tone(240, 0.55, 0.5, 3.2), tl.count_end + 0.02)
        add(np.concatenate([tone(784, 0.10, 0.5, 10), tone(1047, 0.10, 0.5, 9), tone(1568, 0.6, 0.55, 5)]), tl.reveal)
        add(crowd(), tl.reveal + 0.05)
        mix = track * self.SFX_VOL + self.music(n)
        mix /= max(1e-6, float(np.abs(mix).max()))
        mix = np.tanh(2.0 * mix) / np.tanh(2.0) * 0.92                # gentle limiter: fuller, no clipping
        pcm = (np.clip(mix, -1, 1) * 32767).astype(np.int16)
        with wave.open(str(path), "wb") as wf:
            wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(SR); wf.writeframes(pcm.tobytes())
        return path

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
