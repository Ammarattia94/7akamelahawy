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
    morning = root / "morning/players.json"
    if morning.is_file():
        from .career_slot import mentions
        reserved = {normalized(alias) for ep in read("morning/players.json")
                    for alias in [ep["name_ar"], *ep.get("aliases", [])]}
        for r, block in enumerate(data, 1):
            for q, line in enumerate(block[1:], 1):
                if reserved.intersection(mentions(line)):
                    errors.append(f"round {r}, question {q}: player reserved for a crest Short")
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


def check_hints(line):
    """Screen for common giveaways. Solvability still needs editorial review."""
    first, rest, answer, _ = line.split("|")
    clues = [normalized(x) for x in [first, *rest.split("/")]]
    if len(clues) != 3 or not all(clues) or len(set(clues)) != 3:
        raise ValueError("Difficulty Inspector: expected three distinct clues")
    if any(normalized(answer) in clue for clue in clues):
        raise ValueError("Difficulty Inspector: answer in clue")
    giveaways = ("لقبي", "لوني", "قميصي لونه", "ملعبي", "الثعالب", "هايبري", "مين رود", "إيوود بارك")
    if any(normalized(word) in clues[0] for word in giveaways):
        return "opening clue gives away identity"
    if all(normalized(team) in clues[0] for team in ("برشلونة", "ريال مدريد")):
        return "iconic opening combination"


def inspect_rounds(data):
    """One batch pass. Easy questions warn without holding the episode."""
    import logging
    from .render.topic_menu import player_hints
    issues = []
    for block in data:
        if player_hints(block[0].split("|")[1]):
            for index,line in enumerate(block[1:],1):
                reason = check_hints(line)
                if reason:
                    issues.append((block[0],index,reason))
                    logging.warning("Difficulty suggestion %s #%d: %s",block[0],index,reason)
    return issues
