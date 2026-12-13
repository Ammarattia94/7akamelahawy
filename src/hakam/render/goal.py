"""Local «مين سجل الجون؟» reels. Inputs are anonymous cartoons edited to 4:3 / 30 fps."""

from pathlib import Path
from tempfile import TemporaryDirectory

import imageio_ffmpeg as ff
from PIL import Image, ImageDraw

from ..config import OUT_DIR, ROOT
from . import pieces as P
from .card import BRASS, CREAM, DEEP, H, W
from .foley import Foley
from .video import BaseReel

FPS = 30
WIDTH, HEIGHT = 1008, 756
X, Y = (W - WIDTH) // 2, (H - HEIGHT) // 2
TITLE = BaseReel.GAMES["goal"]
INTRO_SECONDS = 2


class GoalReel(BaseReel):
    GAME = "goal"

    LOGO_END, READY_END = 1.0, 2.0

    def __init__(self, episode_id="goal"):
        self.episode_id = episode_id
        self.tl = self

    def opening(self):
        for i in range(INTRO_SECONDS * FPS):
            yield self.intro(i / FPS).convert("RGB").tobytes()


CTA = "اكتب اسم اللاعب في الكومنتات"
CAPTION = (
    f"{TITLE} ⚽\nعرفته من طريقة التسديدة؟ 👀\n{CTA} 👇\n\n#حكم_القهاوي #مين_سجل_الجون #تحديات_كورة"
)


def frame_design(*, grid=False):
    base = P.header("goal", TITLE, "", grid)
    d = ImageDraw.Draw(base)
    for pad, col in [(12, BRASS), (6, DEEP)]:
        d.rectangle((X - pad, Y - pad, W - X + pad, H - Y + pad), outline=col, width=6)
    if not grid:
        P.lettering(base, "صاحب الجون", 922, 505, 42, CREAM, 335, right=True)
        P.chalk(d, [(551, 464), (548, 549)], BRASS, 4)
        P.lettering(base, "؟", 489, 500, 70, CREAM, 85, True)
        P.lettering(base, "؟", 379, 500, 70, CREAM, 85, True)
        P.chalk(d, [(418, 502), (448, 502)], CREAM, 4)
        P.lettering(base, "النتيجة", 299, 501, 36, BRASS, 195, right=True)
        P.lettering(base, CTA, 524, 1440, 46, CREAM, 821)
    else:
        P.lettering(base, "عرفته من التسديدة؟", 524, 1433, 46, BRASS)
    return base


def grid_cover(shot):
    """Keep the action centered and the question inside the central 1080px square."""
    if shot.size != (WIDTH, HEIGHT):
        raise ValueError("Expected the unframed 4:3 action panel")
    cover = frame_design(grid=True)
    cover.paste(shot, (X, Y))
    return cover.convert("RGB")


def export_grid_cover(video, path, at=3.6):
    """Render a dedicated profile cover from the clean action panel of a finished Reel."""
    import subprocess

    panel = subprocess.check_output(
        [
            ff.get_ffmpeg_exe(),
            "-v",
            "error",
            "-nostdin",
            "-ss",
            str(at),
            "-i",
            str(video),
            "-vf",
            f"crop={WIDTH}:{HEIGHT}:{X}:{Y}",
            "-frames:v",
            "1",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-",
        ]
    )
    grid_cover(Image.frombytes("RGB", (WIDTH, HEIGHT), panel)).save(path, quality=96, subsampling=0)


def soundtrack(path, frames, reel=None):
    start = INTRO_SECONDS if reel else 0
    f = Foley(start + frames / FPS + 1.5)
    if reel:
        f.intro(reel.LOGO_END, reel.cues)
    f.put(f.domino(), start, 0.67)
    f.put(f.whistle(), start + frames / FPS, 0.42)
    return f.write(path)


def render(clip: Path, dest: Path, *, episode_id=None):
    """Render locally without a player record, answer, posting manifest or source audio."""
    frames, _ = ff.count_frames_and_secs(str(clip))
    reader = ff.read_frames(str(clip), pix_fmt="rgb24")
    info = next(reader)
    w, h = info["size"]
    if w * 3 != h * 4 or abs(info["fps"] - FPS) > 0.01 or frames < 3 * FPS:
        reader.close()
        raise ValueError("Use a 4:3 cartoon at 30 fps, at least three seconds long.")
    dest.mkdir(parents=True, exist_ok=True)
    prompt = frame_design()
    reel = GoalReel(episode_id) if episode_id is not None else None
    with TemporaryDirectory() as tmp:
        wav = soundtrack(Path(tmp) / "effects.wav", frames, reel)
        movie = ff.write_frames(
            str(dest / "reel.mp4"),
            (W, H),
            fps=FPS,
            codec="libx264",
            quality=None,
            macro_block_size=1,
            audio_path=str(wav),
            audio_codec="aac",
            output_params=[
                "-crf",
                "16",
                "-preset",
                "veryfast",
                "-movflags",
                "+faststart",
                "-map_metadata",
                "-1",
            ],
        )
        movie.send(None)
        try:
            for opening_frame in reel.opening() if reel else ():
                movie.send(opening_frame)
            for i, pixels in enumerate(reader):
                shot = Image.frombytes("RGB", (w, h), pixels)
                if shot.size != (WIDTH, HEIGHT):
                    shot = shot.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
                page = prompt.copy()
                page.paste(shot, (X, Y))
                if i == min(20, frames - 1):
                    cover = grid_cover(shot)
                    cover.save(dest / "cover.jpg", quality=95)
                movie.send(page.convert("RGB").tobytes())
            if i + 1 != frames:
                raise RuntimeError("Incomplete goal clip")
            # Keep the final pose and prompt, without jumping back to the shot.
            end = page.convert("RGB").tobytes()
            for _ in range(45):
                movie.send(end)
        finally:
            reader.close()
            movie.close()
    (dest / "caption.txt").write_text(CAPTION + "\n", encoding="utf-8")


def command(args):
    if not args.number.isascii() or not args.number.isdecimal():
        raise ValueError("Use a numeric clip ID, e.g. 001")
    dest = OUT_DIR / "goal" / args.number
    render(ROOT / "assets" / "goals" / f"{args.number}.mp4", dest, episode_id=args.number)
    print(dest / "reel.mp4")
    return 0
