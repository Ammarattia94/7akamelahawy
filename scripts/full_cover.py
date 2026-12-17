"""Landscape covers only. Never use the in-game menu as a thumbnail."""
from pathlib import Path
from PIL import Image, ImageDraw
from hakam.render.pieces import letters, chalk
from hakam.render.video import paste_c

ROOT = Path(__file__).resolve().parents[1]


def render_cover(lines, icon, target):
    if icon not in (0, 1) or len(lines) != 2 or any(not s.strip() for s in lines):
        raise ValueError("Expected two headline lines and a café master")
    with Image.open(ROOT / f"assets/quiz-{icon}.png") as master:
        canvas = master.convert("RGBA").resize((1280, 720), Image.Resampling.LANCZOS)
    for s, y, col in zip(lines, (215, 458), ((255, 244, 206), (255, 213, 13))):
        glyph = letters(s, 206, col)
        size = min(744 / glyph.width, 251 / glyph.height)
        if glyph.height * size < 100:
            raise ValueError("Shorten the cover headline")
        paste_c(canvas, glyph, 864, y, size)
    draw = ImageDraw.Draw(canvas)
    for i in range(3):
        pts = [(620 + x, 601 + (x-245)**2/3900 + 2*i) for x in range(0, 491, 10)]
        chalk(draw, pts, (255, 249, 220), 4, i)
    canvas.convert("RGB").save(target, quality=96, subsampling=0)
