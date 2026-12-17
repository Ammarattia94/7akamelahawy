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
    return _center_board(art)


def race_cover(team: str, start: int, end: int):
    """Use the same centered café board as the quiz, without its countdown."""
    from .pieces import board, lettering
    from .card import BRASS, CREAM, YELLOW
    if not team.strip() or start > end:
        raise ValueError("Missing race team or invalid dates")
    m = board().copy()
    lettering(m, "حكم القهاوي", 540, 615, 116, CREAM, 790, True)
    lettering(m, "سباق هدافي " + team, 540, 805, 84, BRASS, 790, True)
    chalk(ImageDraw.Draw(m), [(159, 905), (921, 905)], BRASS, 5)
    for x, year in [(348, start), (732, end)]:
        digits = str(year).translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))
        lettering(m, digits, x, 1110, 96, CREAM, 304, True)
    chalk(ImageDraw.Draw(m), [(492, 1110), (588, 1110)], YELLOW, 7)
    return _center_board(m.convert("RGB").resize((720, 1280), Image.Resampling.LANCZOS))


def _center_board(art):
    canvas = _backdrop().copy()
    # Preserve the original bolts, brass rail and enamel. The central strip
    # contains every line of type and moves as a unit, with no resampling.
    canvas.paste(art.crop((0, 108, 720, 160)), (0, 289))
    canvas.paste(art.crop((0, 329, 720, 927)), (0, 341))
    canvas.paste(art.crop((0, 1028, 720, 1080)), (0, 939))
    return canvas
