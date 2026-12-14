"""Building blocks of the Friday long videos (16:9, 4K).

Layout is written in 1080p units and scaled by K, so every letter is drawn at full 4K sharpness. Each part fades
in from a plain "rest" picture and back out to it (the empty café board, or black for Toon Ammar), so the parts are
joined with plain cuts (the concat demuxer, no second encode) and still look like soft dissolves.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import imageio_ffmpeg
from PIL import Image

FF = imageio_ffmpeg.get_ffmpeg_exe()
K = 2                                   # 1080p layout units -> 4K pixels
W, H, FPS = 1920 * K, 1080 * K, 30
RW = round(H * 9 / 16)                  # a vertical clip at full height: 1215 px wide
RX = (W - RW) // 2
FADE = 0.4                              # each part's soft start and end
SR = 48000


def k(v: float) -> int:
    return round(v * K)


def ease(p: float) -> float:
    p = max(0.0, min(1.0, p))
    return p * p * (3 - 2 * p)


def run(args: list[str]) -> None:
    subprocess.run([FF, "-y", "-v", "error", *args], check=True)


def noisy(f: Path) -> bool:
    """True when the video's sound has a hiss/murmur bed (the owner's rule: clean tones only, never noise).
    Clean tonal effects have a spectral flatness near 0.05; a noise bed sits near 0.5. Noisy when over a quarter of
    the half-second windows with sound are noise-like."""
    import numpy as np
    sr = 24000
    pcm = subprocess.run([FF, "-v", "error", "-i", str(f), "-vn", "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(pcm, np.int16) / 32768
    flat = []
    for i in range(0, len(x) - sr // 2, sr // 2):
        s = x[i:i + sr // 2]
        if np.sqrt((s ** 2).mean()) < 1e-3:              # under -60 dB: silence
            continue
        sp = np.abs(np.fft.rfft(s * np.hanning(len(s)))) + 1e-9
        flat.append(np.exp(np.log(sp).mean()) / sp.mean())
    return bool(flat) and sum(v > 0.3 for v in flat) / len(flat) > 0.25


def duration(f: Path) -> float:
    r = subprocess.run([FF, "-i", str(f)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    h, m, s = r.stderr.split("Duration: ")[1].split(",")[0].split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def fill(img: Image.Image, w: int = W, h: int = H) -> Image.Image:
    """Cover w x h, centred."""
    s = max(w / img.width, h / img.height)
    img = img.resize((round(img.width * s), round(img.height * s)), Image.Resampling.LANCZOS)
    x, y = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((x, y, x + w, y + h))


class Cut:
    """Parts of one video in a work folder, all encoded alike so they can be joined without a second encode."""

    def __init__(self, work: Path, rest: Image.Image, preset: str = "fast", crf: int = 18):
        self.work = work
        work.mkdir(parents=True, exist_ok=True)
        self.rest = rest.convert("RGB")
        self.rest_png = work / "rest.png"
        self.rest.save(self.rest_png)
        self.preset, self.crf = preset, crf
        self.parts: list[tuple[Path, float, str]] = []      # (file, seconds, chapter title or "")

    def _video(self) -> list[str]:
        return ["-c:v", "libx264", "-preset", self.preset, "-crf", str(self.crf), "-pix_fmt", "yuv420p",
                "-r", str(FPS), "-video_track_timescale", "15360"]

    def _audio(self) -> list[str]:
        return ["-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-ac", "2"]

    def _name(self) -> Path:
        return self.work / f"part{len(self.parts):03d}.mp4"

    def frames(self, draw, seconds: float, wav: Path, chapter: str = "", fade_in: bool = True,
               fade_out: bool = True) -> Path:
        """A part drawn in Python: draw(t) -> RGBA 4K picture. Fades from and back to the rest picture (unless the
        part is joined to its neighbour by its own transition, e.g. a page turn)."""
        n = round(seconds * FPS)
        out = self._name()
        p = subprocess.Popen([FF, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                              "-r", str(FPS), "-i", "-", "-i", str(wav), "-map", "0:v", "-map", "1:a",
                              "-af", f"apad,atrim=0:{n / FPS:.3f},afade=t=in:d=0.08,afade=t=out:st={n / FPS - 0.25:.3f}:d=0.25",
                              "-t", f"{n / FPS:.3f}", *self._video(), *self._audio(), str(out)], stdin=subprocess.PIPE)
        try:
            for i in range(n):
                t = i / FPS
                a = (ease(t / FADE) if fade_in else 1) * (ease((seconds - t) / FADE) if fade_out else 1)
                im = draw(t).convert("RGB")
                if a < 1:
                    im = Image.blend(self.rest, im, a)
                p.stdin.write(im.tobytes())
        finally:
            p.stdin.close()
            p.wait()
        if p.returncode:
            raise RuntimeError(f"ffmpeg could not encode {out.name}")
        self.parts.append((out, n / FPS, chapter))
        return out

    def clip(self, panel: Image.Image, src: Path, start: float, seconds: float, chapter: str = "",
             x: int = RX, w: int = RW, y: int = 0, h: int = H, fade_in: bool = True, fade_out: bool = True) -> Path:
        """A vertical clip (start..start+seconds) in the box (x, y, w, h) of a still 4K panel (full height by default);
        it all fades in from the rest picture and back out to it, unless a page turn joins it to its neighbour.
        The clip's own sound, softly faded at both ends."""
        out = self._name()
        bg = self.work / (out.stem + "_panel.png")
        panel.convert("RGB").save(bg)
        end = seconds - FADE
        fades = "".join([f",fade=t=in:st=0:d={FADE}:alpha=1" if fade_in else "",
                         f",fade=t=out:st={end:.3f}:d={FADE}:alpha=1" if fade_out else ""])
        run(["-loop", "1", "-framerate", str(FPS), "-i", str(self.rest_png),
             "-loop", "1", "-framerate", str(FPS), "-i", str(bg),
             "-ss", f"{start:.3f}", "-t", f"{seconds:.3f}", "-i", str(src),
             "-filter_complex",
             f"[2:v]scale={w}:{h}:flags=lanczos,setsar=1,fps={FPS}[r];"
             f"[1:v][r]overlay={x}:{y}:eof_action=repeat,format=yuva420p{fades}[c];"
             f"[0:v][c]overlay=0:0,format=yuv420p,trim=duration={seconds:.3f}[v];"
             f"[2:a]aformat=sample_rates={SR}:channel_layouts=stereo,apad,atrim=0:{seconds:.3f},"
             f"afade=t=in:d=0.12,afade=t=out:st={seconds - 0.3:.3f}:d=0.3[a]",
             "-map", "[v]", "-map", "[a]", "-t", f"{seconds:.3f}", *self._video(), *self._audio(), str(out)])
        self.parts.append((out, seconds, chapter))
        return out

    def join(self, out: Path, *, end_page: Path | None = None) -> Path:
        lst = self.work / "parts.txt"
        lst.write_text("".join(f"file '{p.resolve().as_posix()}'\n" for p, _, _ in self.parts), encoding="utf-8")
        inputs = ["-f", "concat", "-safe", "0", "-i", str(lst)]
        if end_page is not None:
            # MP4 can include the short closing spread. Keep it out of YouTube's
            # description timestamps, which have a ten-second minimum.
            marks = []
            elapsed = 0
            for part, _, label in self.parts:
                if part == end_page:
                    label = "The End"
                if label:
                    marks.append((elapsed, label))
                elapsed += round(duration(part) * 1000)
            meta = self.work / "chapters.ffmeta"
            lines = [";FFMETADATA1"]
            for (start, label), (end, _) in zip(marks, marks[1:] + [(elapsed, "")]):
                title = " ".join(label.splitlines())
                for char in "\\;#=":
                    title = title.replace(char, "\\" + char)
                lines.extend(["[CHAPTER]", "TIMEBASE=1/1000", f"START={start}", f"END={end}", f"title={title}"])
            meta.write_text("\n".join(lines) + "\n", encoding="utf-8")
            inputs.extend(["-f", "ffmetadata", "-i", str(meta), "-map", "0:v", "-map", "0:a", "-map_chapters", "1"])
        run([*inputs, "-c", "copy", "-movflags", "+faststart", str(out)])
        return out

    def chapters(self, first: str) -> str:
        """YouTube chapters ("0:00 title" lines) from the parts' chapter titles; empty if YouTube would not show
        them (it needs three or more, the first at 0:00, each at least 10 seconds)."""
        marks, t = [], 0.0
        for _, sec, title in self.parts:
            if title:
                marks.append((t, title))
            t += sec
        if not marks:
            return ""
        marks[0] = (0.0, first or marks[0][1])
        ends = [m[0] for m in marks[1:]] + [t]
        if len(marks) < 3 or any(e - s < 10 for (s, _), e in zip(marks, ends)):
            return ""
        stamp = lambda s: f"{int(s) // 60}:{int(s) % 60:02d}"  # noqa: E731
        return "\n".join(f"{stamp(s)} {title}" for s, title in marks)
