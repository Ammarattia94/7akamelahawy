"""Three club crests, in order, on the approved café Short board."""

from pathlib import Path
from PIL import ImageDraw
from .pieces import crest
from ..config import CREST_DIR

GOLD = "#ffce68"
COVER_MS = 1600


def badge(im, cid, x, y, d):
    if not (CREST_DIR / f"{cid}.png").is_file():
        raise ValueError(f"Missing club crest {cid}")
    r = d // 2
    pen = ImageDraw.Draw(im)
    pen.ellipse((x - r, y - r, x + r, y + r), fill="#fff8e7", outline=GOLD, width=3)
    icon = crest(cid, round(0.79 * d))
    im.paste(icon, (x - icon.width // 2, y - icon.height // 2), icon)


def cover(ep):
    from .first_frame import cover, career

    return cover(career(ep))


def render(ep, folder):
    from .first_frame import render, career

    folder = Path(folder)
    render(career(ep), folder / "short.mp4")
    (folder / "short.jpg").replace(folder / "cover.jpg")
