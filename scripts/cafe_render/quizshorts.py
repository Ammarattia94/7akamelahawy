"""Compatibility entry point for manual builds. Never produce a second menu cut."""

import os, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from category_shorts import run, root

if __name__ == "__main__":
    work = Path(os.environ.get("HAKAM_WORK", root / "scripts/cafe_render/hakam")).resolve()
    run(work, Path(os.environ.get("HAKAM_SHORTS", work)), "test" in sys.argv)
