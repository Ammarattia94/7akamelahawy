"""Check café text against recent player names before rendering a release."""
import json
import unicodedata
from pathlib import Path

from hakam.games import rested_players


def normalized(value):
    text = unicodedata.normalize("NFKD", value).translate(str.maketrans("ى", "ي"))
    return "".join(c for c in text if c.isalnum())


def conflicts(data, state, names, now=None):
    for pid in sorted(rested_players(state, now)):
        name = normalized(names.get(str(pid), ""))
        if not name:
            continue
        for r, block in enumerate(data, 1):
            for q, line in enumerate(block[1:], 1):
                if any(name in normalized(field) for field in line.split("|")):
                    yield f"round {r}, question {q}: player {pid} is on cooldown"


def check_release(data, root: Path):
    def read(name):
        return json.loads((root / "state" / name).read_text(encoding="utf-8"))
    errors = list(conflicts(data, read("posted.json"), read("names_ar.json")["players"]))
    if errors:
        raise ValueError("\n".join(errors))



def check_bonus(data):
    """Reject repeated clues and answer leaks before release."""
    prompt, clues, answer, why = data[-1][1].split("|")
    parts = clues.split("/")
    if len(parts) != 2 or len(set(map(normalized, parts))) != 2:
        raise ValueError("Use two distinct contextual clues for the impossible question")
    key = normalized(answer)
    if not key or any(key in normalized(x) for x in [prompt, *parts]):
        raise ValueError("The bonus gives away its answer")
