"""Three club crests, in order, on the approved café Short board."""
from functools import lru_cache
from pathlib import Path
import subprocess
from PIL import Image, ImageDraw

from . import topic_menu as menu
from .card import ar_num, RAKKAS
from .foley import Foley
from .grid_cover import grid_cover
from .pieces import board, crest
from ..config import CREST_DIR

TOPICS = ("دوري الأبطال", "مسيرة نجم", "كورة عربية", "كأس العالم", "أندية أوروبا", "نجوم الملاعب")
MODES = ("خمّن اللاعب", "مين أكتر؟", "مين الغريب؟", "خمّن النادي", "صح ولا غلط؟", "نقطة إضافية")
GOLD, WHITE = "#ffce68", "#fff2ca"
FPS = 30
INTRO = menu.FRAMES
COVER_MS = round(1000 * INTRO / FPS) + 500
TIMER = sum(menu.HINT_SECONDS)
HOLD = 5
SIZE = (720, 1280)


def label(im, x, y, text, size, color=WHITE, width=540, font=None):
    menu.safe_text(im, x, y, text, size, color, width, font)


def badge(im, cid, x, y, d):
    if not (CREST_DIR / f"{cid}.png").is_file():
        raise ValueError(f"Missing club crest {cid}")
    r = d//2
    pen = ImageDraw.Draw(im)
    pen.ellipse((x-r, y-r, x+r, y+r), fill="#fff8e7", outline=GOLD, width=3)
    icon = crest(cid, round(.79*d))
    im.paste(icon, (x-icon.width//2,y-icon.height//2), icon)


def cover(ep):
    im = grid_cover("خمّن اللاعب من الشعارات", "", True)
    cid, club, year = ep["clubs"][0]
    badge(im, cid, 360, 687, 124)
    label(im, 360, 792, f"{club}  {ar_num(year)}", 46)
    return im


@lru_cache(1)
def background():
    im = board().convert("RGB").resize(SIZE, Image.Resampling.LANCZOS)
    label(im, 360, 216, "حكم القهاوي", 83, font=RAKKAS)
    label(im, 360, 321, "مسيرة نجم", 49, GOLD)
    label(im, 360, 387, "مين لعب للأندية دي بالترتيب؟", 38)
    ImageDraw.Draw(im).rectangle((83,434,637,437), GOLD)
    return im


def panel(ep, n, answer=False):
    im = background().copy()
    for i,(cid,club,year) in enumerate(ep["clubs"][:n]):
        cy = 517 + 144*i
        badge(im, cid, 538, cy, 119)
        label(im, 328, cy, club, 43, width=269)
        label(im, 141, cy, ar_num(year), 36, GOLD, width=117)
    if answer:
        pen = ImageDraw.Draw(im)
        pen.rounded_rectangle((85, 879, 628, 1019), 24, fill="#042e22", outline=GOLD, width=3)
        label(im, 356, 928, ep["name_ar"], 56, GOLD, 500)
        label(im, 356, 986, ep["clue"], 34, WHITE, 500)
    return im


def timer(im, frame):
    left = TIMER - frame/FPS
    label(im, 360, 951, ar_num(TIMER-frame//FPS), 62, GOLD)
    x = max(98,97 + round(526 * left / TIMER))
    ImageDraw.Draw(im).rounded_rectangle((97,1008,x,1019),5,fill=GOLD)
    menu.hint_marks(im,97,1013,526,left)


def routes(ep):
    return menu.routes(TOPICS, MODES, TOPICS[1], MODES[0], ep["tm_id"])


def frames(ep):
    cues = routes(ep)
    for f in range(INTRO):
        yield menu.draw(TOPICS, MODES, cues, min(f, menu.SETTLED_FRAME)).convert("RGB").resize(
            SIZE, Image.Resampling.LANCZOS), 1
        if f == menu.SETTLED_FRAME:
            yield menu.draw(TOPICS, MODES, cues, f).convert("RGB").resize(
                SIZE, Image.Resampling.LANCZOS), INTRO-f-1
            break
    yield cover(ep), 45
    panels = [panel(ep,n) for n in (1,2,3)]
    for f in range(45, TIMER*FPS, 3):
        im = panels[int(f>=150)+int(f>=300)].copy()
        timer(im,f)
        yield im, 3
    yield panel(ep,3,True), HOLD*FPS


def render(ep, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    cover(ep).save(folder/"cover.jpg", quality=96)
    start = INTRO/FPS
    fx = Foley(start+TIMER+HOLD)
    for seq in routes(ep):
        fx.intro(seq[-1][0]/FPS,seq)
    for sec in (0,5,10):
        fx.put(fx.domino(), start+sec, .55)
    fx.clock(start,TIMER)
    fx.put(fx.glass(),start+TIMER+.25,.46)
    wav = fx.write(folder/"fx.wav")
    cmd = ["ffmpeg","-v","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s","720x1280",
           "-framerate","30","-i","pipe:0","-i",str(wav),"-c:v","libx264","-preset","veryfast",
           "-threads","4","-crf","17","-pix_fmt","yuv420p","-c:a","aac","-b:a","160k",
           "-movflags","+faststart",str(folder/"short.mp4")]
    try:
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
            for im,count in frames(ep):
                data=im.tobytes()
                for _ in range(count):
                    proc.stdin.write(data)
            proc.stdin.close()
            if proc.wait():
                raise RuntimeError("Café crest render failed")
    finally:
        wav.unlink(missing_ok=True)
