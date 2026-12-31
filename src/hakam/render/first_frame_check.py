"""Decode and verify the exported Short against its actual game, including the cover and sound."""

from pathlib import Path
import subprocess, json, tempfile
import numpy as np
from PIL import Image
from . import first_frame as art


def inspect(path, poster=None, checks=None):
    path = Path(path)
    g = json.loads(path.with_suffix(".json").read_bytes())
    d = g["d"]
    meta = json.loads(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)]
        )
    )
    (v,) = [s for s in meta["streams"] if s["codec_type"] == "video"]
    if (v["width"], v["height"], v["r_frame_rate"], int(v["nb_frames"])) != (
        1080,
        1920,
        "30/1",
        (d + 5) * 30,
    ):
        raise ValueError("Check 1080p Short and timer")
    credits = art.note(g["photos"])
    if credits and meta["format"]["tags"].get("comment", "") != credits:
        raise ValueError("Photo attribution does not match video")
    cmd = ["ffmpeg", "-v", "error", "-xerror", "-i", str(path)]
    pts = [0, 24, 48, 149, 150, 299, 300, d * 30 - 1, d * 30, d * 30 + 16, d * 30 + 149]
    rule = "+".join(f"eq(n\\,{n})" for n in pts)
    raw = subprocess.check_output(
        cmd
        + [
            "-vf",
            "select=" + rule + ",scale=270:480",
            "-fps_mode",
            "passthrough",
            "-an",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-",
        ]
    )
    frames = np.frombuffer(raw, np.uint8).reshape((len(pts), 480, 270, 3))
    thumb = Image.new("RGB", (270 * 4, 480 * 3))

    def match(index, img, reference):
        ref = np.asarray(reference.resize((270, 480)), float)
        diff = np.abs(ref - img).reshape(12, 40, 270, 3)
        if diff.mean() > 4.5 or diff.mean(axis=(1, 2, 3)).max() > 13:
            raise ValueError(f"Artwork differs at {index}")
        thumb.paste(Image.fromarray(img), (270 * (index % 4), 480 * (index // 4)))

    for j, t in enumerate(pts):
        match(j, frames[j], art.frame(g, t if t < 45 or t >= 30 * d else t // 3 * 3))
    jpg = Image.open(poster or path.with_suffix(".jpg")).convert("RGB")
    if jpg.size != art.SIZE:
        raise ValueError("Incorrect cover dimensions")
    match(11, np.asarray(jpg.resize((270, 480))), art.cover(g))
    audio = ["-ar", "48000", "-ac", "1", "-f", "f32le", "-"]
    pcm = np.frombuffer(subprocess.check_output(cmd + ["-vn"] + audio), np.float32)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        ref = art.sound(g, Path(tmp) / "fx.wav")
        wave = np.frombuffer(
            subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(ref)] + audio), np.float32
        )
    n = min(len(pcm), len(wave))
    if (
        abs(len(wave) - len(pcm)) > 1024
        or not np.corrcoef(pcm[:n], wave[:n])[0, 1] > 0.97
        or np.max(abs(pcm)) >= 1
    ):
        raise ValueError("Check café sound, whistle or sync")
    if checks:
        checks = Path(checks)
        checks.mkdir(exist_ok=True, parents=True)
        thumb.save(checks / (path.stem + "-frames.jpg"), quality=95)
        crops = Image.new("RGB", (1080, 960))
        for i, img in enumerate([jpg.resize((270, 480)), Image.fromarray(frames[2])]):
            for j, h in enumerate((480, 360, 338, 270)):
                top = 240 - h // 2
                crops.paste(img.crop((0, top, 270, top + h)), (270 * j, i * 480 + top))
        crops.save(checks / (path.stem + "-crops.jpg"), quality=96)
    return g, credits
