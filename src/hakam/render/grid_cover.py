"""Frame the café cover for both the full video and the centred square tile."""
from functools import lru_cache

from PIL import Image, ImageDraw

from .card import BRASSD, INK, stripes
from .pieces import chalk
from .topic_menu import social_cover


@lru_cache(maxsize=1)
def _backdrop():
    # Extend the hangers above the shorter board without stretching the lettering.
    background = stripes().convert("RGBA")
    pen = ImageDraw.Draw(background)
    for x in (227, 824):
        pen.polygon([(x - 14, 0), (x + 9, 0), (x + 15, 470), (x - 9, 470)], INK)
        chalk(pen, [(x - 5, 0), (x, 464)], BRASSD, 10)
    return background.convert("RGB").resize((720, 1280), Image.Resampling.LANCZOS)


def grid_cover(topic, prompt, hints=False):
    """Keep the complete brass frame inside y=280..1000, centred at y=640."""
    art = social_cover(topic, prompt, hints)
    canvas = _backdrop().copy()
    # Preserve the original bolts, brass rail and enamel. The central strip
    # contains every line of type and moves as a unit, with no resampling.
    canvas.paste(art.crop((0, 108, 720, 160)), (0, 289))
    canvas.paste(art.crop((0, 329, 720, 927)), (0, 341))
    canvas.paste(art.crop((0, 1028, 720, 1080)), (0, 939))
    return canvas
