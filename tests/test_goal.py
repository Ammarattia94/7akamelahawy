from pathlib import Path

import imageio_ffmpeg as ff
from PIL import Image

from hakam.render.goal import CAPTION, CTA, H, HEIGHT, TITLE, W, WIDTH, X, Y, render


def test_goal_round(tmp_path: Path):
    clip = tmp_path / "secret-player.mp4"
    writer = ff.write_frames(str(clip), (128, 96), fps=30)
    writer.send(None)
    try:
        for i in range(96):
            writer.send(Image.new("RGB", (128, 96), "blue" if i < 30 else "red").tobytes())
    finally:
        writer.close()
    dest = tmp_path / "round"
    render(clip, dest)
    caption = (dest / "caption.txt").read_text(encoding="utf-8").strip()
    assert caption == CAPTION and TITLE in caption and CTA in caption
    assert "secret-player" not in caption
    assert X * 2 + WIDTH == W and Y * 2 + HEIGHT == H
    assert set(p.name for p in dest.iterdir()) == {"reel.mp4", "cover.jpg", "caption.txt"}
    reader = ff.read_frames(str(dest / "reel.mp4"))
    assert next(reader)["size"] == (W, H)
    for i, pixels in enumerate(reader):
        if i in (0, 80, 140):
            rgb = Image.frombytes("RGB", (W,H), pixels).getpixel((W//2,H//2))
            assert rgb[0 if i >= 80 else 2] > 220
    assert i == 140
