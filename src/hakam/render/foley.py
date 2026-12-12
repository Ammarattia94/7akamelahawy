"""Table sounds for every حكم القهاوي game, synthesised in code (no recordings, no licences):
dominoes, cards, a tea glass and the referee's whistle. No music, no background bed.

    f = Foley(duration, seed)
    f.put(f.domino(), 0.0)
    f.write(path)
"""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

SR = 48000


class Foley:
    def __init__(self, dur: float, seed: int = 7):
        self.dur = dur
        self.n = int(SR * dur)
        self.fx = np.zeros(self.n, np.float32)
        self.rng = np.random.default_rng(seed)

    # ---- mixing ----------------------------------------------------------------------------
    def put(self, sig, t, vol=1.0):
        i = int(t * SR)
        if 0 <= i < self.n:
            j = min(self.n, i + len(sig)); self.fx[i:j] += sig[: j - i] * vol

    def write(self, path: Path) -> Path:
        mix = self.fx.copy()
        x = np.arange(self.n) / SR
        mix *= np.minimum(1, (self.dur - x) / 0.35).clip(0)              # fade out only: the first hit must land
        mix /= max(1e-6, float(np.abs(mix).max()))
        mix = np.tanh(2.5 * mix) / np.tanh(2.5) * 0.9                    # soft limiter: louder on a phone
        pcm = (np.clip(mix, -1, 1) * 32767).astype(np.int16)
        with wave.open(str(path), "wb") as wf:
            wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(SR); wf.writeframes(pcm.tobytes())
        return path

    # ---- building blocks -------------------------------------------------------------------
    @staticmethod
    def tt(dur):
        return np.arange(int(SR * dur)) / SR

    @staticmethod
    def band(x, lo, hi):
        """Soft band-pass through the FFT (smooth edges, no ringing)."""
        X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / SR)
        w = 1 / (1 + (np.maximum(0, lo - f) / (lo * 0.35)) ** 4) / (1 + (np.maximum(0, f - hi) / (hi * 0.35)) ** 4)
        return np.fft.irfft(X * w, len(x)).astype(np.float32)

    def noise(self, dur):
        return self.rng.standard_normal(int(SR * dur)).astype(np.float32)

    # ---- the sounds ------------------------------------------------------------------------
    def domino(self, pitch=1.0):
        """A tile put down hard: a bright click, the tile's ring and a knock on the wooden table,
        then a small second tap as it settles."""
        x = self.tt(0.18)
        click = self.band(self.noise(0.18), 1800 * pitch, 7000) * np.exp(-x * 420)
        ring = sum(a * np.sin(2 * np.pi * f * pitch * x) * np.exp(-x * d)
                   for f, a, d in ((2300, .5, 70), (3650, .3, 95), (5200, .15, 130)))
        knock = np.sin(2 * np.pi * 170 * x) * np.exp(-x * 45) * .55
        hit = (click * 2.2 + ring + knock).astype(np.float32)
        out = hit.copy(); k = int(SR * self.rng.uniform(0.012, 0.022))
        out[k:] += hit[: len(hit) - k] * 0.35
        return out / max(1e-6, np.abs(out).max())

    def card_slap(self, strong=1.0):
        """A card slapped down on the table: a papery smack with a low thump."""
        x = self.tt(0.22)
        smack = self.band(self.noise(0.22), 350, 5000) * np.exp(-x * 55)
        thump = np.sin(2 * np.pi * 95 * x) * np.exp(-x * 30) * 0.7 * strong
        out = (smack * 1.6 + thump).astype(np.float32)
        out[: int(SR * 0.002)] *= np.linspace(0, 1, int(SR * 0.002))
        return out / max(1e-6, np.abs(out).max())

    def riffle(self, dur=0.45):
        """Shuffling the deck: a fast run of card flicks that speeds up and stops."""
        out = np.zeros(int(SR * (dur + 0.05)), np.float32)
        t = 0.0
        while t < dur:
            x = self.tt(0.012)
            flick = self.band(self.noise(0.012), 2000, 9000) * np.exp(-x * 600)
            i = int(t * SR); out[i:i + len(flick)] += flick * self.rng.uniform(0.5, 1.0)
            t += 0.03 * (1 - 0.6 * t / dur) * self.rng.uniform(0.8, 1.2)
        return out / max(1e-6, np.abs(out).max())

    def glass(self, pitch=1.0, dur=0.9):
        """A spoon on a thin tea glass (estikana): bright, slightly detuned partials."""
        x = self.tt(dur)
        out = sum(a * np.sin(2 * np.pi * f * pitch * x) * np.exp(-x * d)
                  for f, a, d in ((2950, 1.0, 7), (2972, .5, 7.5), (4870, .55, 11), (7050, .3, 16), (9300, .15, 24)))
        out = out + self.band(self.noise(dur), 4000, 10000) * np.exp(-x * 300) * 0.6      # the spoon's touch
        return (out / max(1e-6, np.abs(out).max())).astype(np.float32)

    def stir(self, at, clinks=4):
        t = at
        for _ in range(clinks):
            self.put(self.glass(self.rng.uniform(0.98, 1.03), 0.6), t, self.rng.uniform(0.25, 0.4))
            t += self.rng.uniform(0.1, 0.15)

    def whistle(self, dur=0.55):
        """Referee whistle: ~2.9 kHz with the pea's rattle (fast pitch and volume wobble)."""
        x = self.tt(dur)
        rattle = np.sin(2 * np.pi * 42 * x)
        f = 2900 + 90 * rattle
        tone = np.sin(2 * np.pi * np.cumsum(f) / SR) + 0.18 * np.sin(4 * np.pi * np.cumsum(f) / SR)
        env = np.minimum(1, x / 0.02) * np.minimum(1, (dur - x) / 0.08).clip(0)
        out = tone * (0.75 + 0.25 * rattle) * env + self.band(self.noise(dur), 2500, 6000) * env * 0.12
        return (out / max(1e-6, np.abs(out).max())).astype(np.float32)

    def tick(self, accent=False):
        x = self.tt(0.06)
        f = 2100 if accent else 1700
        out = np.sin(2 * np.pi * f * x) * np.exp(-x * 110) + self.band(self.noise(0.06), 3000, 8000) * np.exp(-x * 500) * .4
        return (out / max(1e-6, np.abs(out).max())).astype(np.float32)

    # ---- shared openings -------------------------------------------------------------------
    def intro(self, logo_end: float = 1.0):
        """Logo lands on a domino, the deck is shuffled, a quick tea stir; «جاهز؟» on a card slap."""
        self.put(self.domino(0.95), 0.0, 1.0)
        self.put(self.riffle(0.5), 0.15, 0.7)
        self.stir(0.62, clinks=2)
        self.put(self.card_slap(1.2), logo_end, 1.0)
        self.put(self.domino(1.05), logo_end + 0.05, 0.6)
