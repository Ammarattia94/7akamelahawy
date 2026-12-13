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

    # ---- mixing ----------------------------------------------------------------------------
    def put(self, sig, t, vol=1.0):
        i = round(t * 30) * (SR // 30)
        if 0 <= i < self.n:
            j = min(self.n, i + len(sig))
            self.fx[i:j] += sig[: j - i] * vol

    def write(self, path: Path) -> Path:
        mix = self.fx.copy()
        x = np.arange(self.n) / SR
        mix *= np.minimum(1, (self.dur - x) / 0.35).clip(0)  # fade out only: the first hit must land
        mix /= max(1e-6, float(np.abs(mix).max()))
        mix = np.tanh(2.5 * mix) / np.tanh(2.5) * 0.9  # soft limiter: louder on a phone
        pcm = (np.clip(mix, -1, 1) * 32767).astype(np.int16)
        with wave.open(str(path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(SR)
            wf.writeframes(pcm.tobytes())
        return path

    # ---- building blocks -------------------------------------------------------------------
    @staticmethod
    def tt(dur):
        return np.arange(int(SR * dur)) / SR

    def tone(self, freq, dur, decay, harmonics=(1, 0.24, 0.08)):
        x = self.tt(dur)
        attack = np.minimum(1, x * 1500)
        release = np.minimum(1, (dur - x) * 150)
        return (
            attack
            * release
            * np.exp(-decay * x)
            * sum(gain * np.sin(2 * np.pi * freq * (i + 1) * x) for i, gain in enumerate(harmonics))
        )

    def domino(self, pitch=1.0):
        return self.tone(368 * pitch, 0.18, 32) + 0.36 * self.tone(702 * pitch, 0.18, 48)

    def glass(self, pitch=1.0, dur=0.72):
        return self.tone(1950 * pitch, dur, 7, (0.7, 0.12)) + 0.24 * self.tone(2942 * pitch, dur, 10)

    # Compatibility for the standalone concept previews.
    def card_slap(self, strong=1.0):
        return self.domino(1.2) * strong

    def riffle(self, dur=0.45):
        notes = np.zeros(len(self.tt(dur)))
        for i in range(5):
            at = round(len(notes) * i / 6)
            tone = self.tick()[: len(notes) - at]
            notes[at : at + len(tone)] += tone
        return notes

    def stir(self, at, clinks=4):
        for i in range(clinks):
            self.put(self.glass(), at + i * 4 / 30, 0.3)

    def whistle(self, dur=0.26):
        x = self.tt(dur)
        env = np.clip(np.minimum(x, dur - x) * 32, 0, 1)
        return env * np.sin(2 * np.pi * 2180 * x + 0.7 * np.sin(2 * np.pi * 36 * x))

    def tick(self, accent=False):
        return self.tone(1380 if accent else 1070, 0.055, 72)

    def intro(self, logo_end=1.0, cues=None):
        frames = [f for f, _ in cues] if cues else [0, 4, 9, 15, 22, round(logo_end * 30)]
        for f in frames:
            self.put(self.tick(), f / 30, 0.38)
        self.put(self.domino(0.85), logo_end, 0.88)
        self.put(self.glass(), logo_end, 0.52)

    def clock(self, start, seconds):
        for i in range(seconds):
            self.put(self.tick(i >= seconds - 3), start + i, 0.23)
        self.put(self.whistle(), start + seconds, 0.34)
