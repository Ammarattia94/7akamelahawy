"""Morning club-crest quiz. Reference: João Félix, 430w1HNv6BU."""
from hashlib import sha256
from .config import ROOT


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def manifest(folder, ep, slot, site):
    key = folder.name
    video = f"reels/{key}.mp4"
    cover = f"reels/{key}.jpg"
    return dict(id=key, tm_id=int(ep["tm_id"]), source="queue/" + key,
                career_slot=slot.isoformat(), clubs=len(ep["career"]),
                name_en=ep["name_en"], name_ar=ep["name_ar"], caption=ep["caption"],
                difficulty=ep.get("difficulty", ""), photo_verified=bool(ep.get("photo_verified")),
                video=video, cover=cover, video_hash=digest(site / video),
                cover_hash=digest(site / cover), source_hash=digest(folder / "episode.json"),
                renderer=[digest(ROOT / "src/hakam/render" / (name + ".py"))
                          for name in ("career", "career_menu", "pieces", "card", "foley", "video")])


def build(folder, ep, slot, site):
    from .render.career import Reel
    reels = site / "reels"
    reels.mkdir(parents=True, exist_ok=True)
    reel = Reel(ep)
    reel.cover().save(reels / (folder.name + ".jpg"), quality=95)
    reel.render(reels / (folder.name + ".mp4"))
    (site / "index.html").write_text("<!doctype html><title>Hakam</title>")
    return manifest(folder, ep, slot, site)


def verify(m, folder, ep, slot, site):
    return m.get("career_slot") == slot.isoformat() and m == manifest(folder, ep, slot, site)
