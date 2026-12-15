"""Keep the shared weekly imports available without the retired Hakam renderer."""
from dataclasses import dataclass
from pathlib import Path
from ..render.card import ar_num

@dataclass
class Question:
    game: str
    video: Path
    name: str = ""          # the answer, for the description only
    id: str = ""            # the reel's posted.json id (a weekly video never repeats one)


def questions_ar(n: int) -> str:
    if n == 1:
        return "سؤال واحد"
    if n == 2:
        return "سؤالين"
    return f"{ar_num(n)} {'أسئلة' if n <= 10 else 'سؤال'}"


class Quiz:
    def __init__(self, *args, **kwargs):
        raise ValueError("Hakam weekly compilation retired. Use the daily café release.")
