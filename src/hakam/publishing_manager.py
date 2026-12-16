"""Agent 22 • Publishing Manager. See agents/22-publishing-manager.md."""
from hashlib import sha256
from .config import ROOT


def template_id(part):
    shared = ["src/hakam/render/" + name + ".py"
              for name in ("topic_menu", "menu", "pieces", "card", "video")]
    files = shared + ["scripts/cafe_render/base.py"]
    if part == "Full":
        files.append("scripts/cafe_render/long_quiz.py")
    else:
        files.extend(["src/hakam/render/grid_cover.py", "scripts/cafe_render/quizshorts.py", "scripts/category_shorts.py"])
    digest = sha256()
    for name in files:
        digest.update((ROOT / name).read_bytes().replace(b"\r\n", b"\n"))
    digest.update((ROOT / "assets/Logo-Grass.png").read_bytes())
    return digest.hexdigest()


def verify_release(manifest):
    part = manifest["part"]
    if manifest["assets"].get("template_id") != template_id(part):
        raise ValueError(f"Publishing Manager HOLD: regenerate and review stale {part}")
