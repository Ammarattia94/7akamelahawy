"""«أغلى ولا أرخص؟» reel: two players side by side, guess whose market value is higher.
1080x1920 at 30 fps, about 18 seconds:

  0-2 s      logo, then «جاهز؟»                 shared intro sounds (foley.intro)
  2.2-3.4 s  card ١ slaps down, card ٢, then VS   card slap, card slap, domino
  then       10 second counter                  soft ticks, glass clink at 5 s
  then       time's up                          referee whistle
  last 4 s   values appear, the pricier one glows card slap + domino + glass

Everything sits inside Instagram's safe zone (y 150-1540; nothing right of x 930 below y 1050).
"""
from __future__ import annotations

import functools
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance

from . import ar_text as T
from ..episode import euros, money_ar
from ..games import crest_path, pick_pair  # noqa: F401  (pick_pair re-exported)
from .card import (BRASS, BRASSD, CAIRO, CREAM, DEEP, GREENL, GREY, INK, RAKKAS, RED, STEAL, H, W, Card,
                   ar_num, cover_crop, stripes, txt)
from .foley import Foley
from .video import BaseReel, FPS, clamp, eob, glyph, paste_c, seg

COUNT = 10
TITLE = "أغلى ولا أرخص؟"
SUBTITLE = "مين قيمته السوقية أعلى؟"


class DuelTimeline:
    LOGO_END, READY_END = 1.0, 2.0

    def __init__(self):
        self.card_t = (2.2, 2.75)                                # card ١, card ٢
        self.vs_t = 3.3
        self.count_start = 3.9
        self.hint_at = self.count_start + COUNT / 2
        self.count_end = self.count_start + COUNT
        self.reveal = self.count_end + 0.4
        self.dur = self.reveal + 4.0
        self.frames = int(FPS * self.dur)


class DuelReel(BaseReel):
    """ep_a is card ١ (right, read first in Arabic), ep_b is card ٢ (left)."""
    CARD_TOP, CARD_W, CARD_H = 555, 380, 650   # right card stays left of the buttons column
    XS = (740, 340)                  # card ١ right, card ٢ left
    D = 270                          # photo diameter
    PRICE_Y = 575                    # price slot inside the card
    RING_C = (540, 1360)             # counter ring centre
    RING_R = 112

    def __init__(self, ep_a: dict, ep_b: dict):
        self.eps = (ep_a, ep_b)
        self.vals = tuple(euros(e.get("market_value", "")) for e in self.eps)
        self.win = 0 if self.vals[0] >= self.vals[1] else 1
        self.tl = DuelTimeline()
        self.base = self.static()

    def intro_line(self) -> str:
        return f"مين أغلى؟ عندك {ar_num(COUNT)} ثواني"

    # ---- sprites ----------------------------------------------------------------------------
    @functools.lru_cache(maxsize=None)
    def header(self) -> Image.Image:
        base = stripes().convert("RGBA"); d = ImageDraw.Draw(base)
        txt(base, (W // 2, 190), "حكم القهاوي  •  صفّارة • شاي • كوتشينة", 34, 800, BRASS, soff=3)
        pw, ph = 800, 190; x0, y0 = W // 2 - pw // 2, 330 - ph // 2
        d.rectangle([x0 - 12, y0 - 12, x0 + pw + 12, y0 + ph + 12], outline=BRASSD, width=7)
        d.rectangle([x0, y0, x0 + pw, y0 + ph], fill=GREENL, outline=BRASS, width=5)
        txt(base, (W // 2, y0 + 78), TITLE, 112, None, BRASS, font=RAKKAS, soff=6)
        txt(base, (W // 2, y0 + 158), SUBTITLE, 38, 900, CREAM, soff=4)
        return base

    @functools.lru_cache(maxsize=None)
    def player_card(self, k: int, dim: bool = False) -> Image.Image:
        """Number tag, round photo, name, club crest + club, flag. 460 wide."""
        ep = self.eps[k]
        cw, ch = self.CARD_W, self.CARD_H
        img = Image.new("RGBA", (cw, ch), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
        d.rounded_rectangle([6, 60, cw - 6, ch - 6], radius=36, fill=(8, 40, 30, 235), outline=BRASSD + (255,), width=5)
        D = self.D; pad = 16
        ph = Image.open(ep["photo"]).convert("RGB") if ep.get("photo") and Path(ep["photo"]).exists() else None
        if ph is None:
            ph = Image.new("RGB", (D, D), GREENL)
        ring = self._ring(cover_crop(ph, D, D))
        img.alpha_composite(ring, (cw // 2 - ring.width // 2, 0))
        y = D + 2 * pad + 44
        name = ep["name_ar"]; nf = 60
        while T.width(RAKKAS, name, nf, None) > cw - 50 and nf > 36:
            nf -= 4
        T.blit(img, (cw // 2, y), RAKKAS, name, nf, None, BRASS, anchor="mm", soff=4)
        y += 70
        crest = crest_path(ep.get("club_id"))
        club = ep.get("club_ar", ""); cf = 38
        while T.width(CAIRO, club, cf, 900) > cw - 150 and cf > 26:
            cf -= 2
        tw = T.width(CAIRO, club, cf, 900)
        gw = (66 if crest else 0) + tw
        if crest:
            lg = Image.open(crest).convert("RGBA"); lg.thumbnail((54, 54), Image.LANCZOS)
            img.alpha_composite(lg, (cw // 2 + gw // 2 - lg.width, y - lg.height // 2))
        T.blit(img, (cw // 2 - gw // 2 + tw // 2, y), CAIRO, club, cf, 900, CREAM, anchor="mm", soff=3)
        y += 62
        if ep.get("flag") and Path(ep["flag"]).exists():
            fl = Image.open(ep["flag"]).convert("RGBA"); fl.thumbnail((70, 48), Image.LANCZOS)
            d.rectangle([cw // 2 - fl.width // 2 - 3, y - fl.height // 2 - 3,
                         cw // 2 + fl.width // 2 + 2, y + fl.height // 2 + 2], fill=INK + (255,))
            img.alpha_composite(fl, (cw // 2 - fl.width // 2, y - fl.height // 2))
        # number tag on the photo's top corner
        tx, ty = cw // 2 + D // 2 - 2, 36
        d.ellipse([tx - 38, ty - 38, tx + 38, ty + 38], fill=RED + (255,), outline=CREAM + (255,), width=5)
        T.blit(img, (tx, ty), CAIRO, ar_num(k + 1), 44, 900, CREAM, anchor="mm", rtl=False, soff=0)
        # price slot: «؟» until the reveal
        pw, phh = 290, 80; py = self.PRICE_Y
        d.rounded_rectangle([cw // 2 - pw // 2, py - phh // 2, cw // 2 + pw // 2, py + phh // 2], radius=22,
                            fill=(10, 40, 31, 255), outline=BRASSD + (255,), width=4)
        T.blit(img, (cw // 2, py), RAKKAS, "؟ مليون", 46, None, (140, 122, 80), anchor="mm", soff=0)
        if dim:
            a = img.split()[3]
            img = ImageEnhance.Brightness(ImageEnhance.Color(img.convert("RGB")).enhance(0.15)).enhance(0.45).convert("RGBA")
            img.putalpha(a)
        return img

    def _ring(self, photo: Image.Image) -> Image.Image:
        D, pad = self.D, 16
        out = Image.new("RGBA", (D + 2 * pad, D + 2 * pad), (0, 0, 0, 0)); dd = ImageDraw.Draw(out)
        dd.ellipse([2, 6, D + 2 * pad - 2, D + 2 * pad + 2], fill=(0, 0, 0, 80))
        dd.ellipse([0, 0, D + 2 * pad - 1, D + 2 * pad - 1], fill=INK + (255,))
        dd.ellipse([5, 5, D + 2 * pad - 6, D + 2 * pad - 6], fill=BRASS + (255,))
        from .card import circle_mask
        out.paste(photo.convert("RGBA"), (pad, pad), circle_mask(D))
        return out

    @functools.lru_cache(maxsize=None)
    def vs(self) -> Image.Image:
        s = 150; img = Image.new("RGBA", (s + 20, s + 20), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
        d.ellipse([10, 14, s + 10, s + 14], fill=(0, 0, 0, 90))
        d.ellipse([4, 4, s + 4, s + 4], fill=RED + (255,), outline=CREAM + (255,), width=7)
        T.blit(img, (s // 2 + 4, s // 2 + 2), CAIRO, "VS", 62, 900, CREAM, anchor="mm", rtl=False, soff=3)
        return img

    @functools.lru_cache(maxsize=None)
    def value_pill(self, k: int) -> Image.Image:
        lbl = money_ar(self.vals[k]) or self.eps[k].get("market_value_ar", "")
        win = k == self.win
        return Card._pill(lbl, 44 if win else 38, BRASS if win else GREY, INK, bh=84 if win else 74)

    @functools.lru_cache(maxsize=None)
    def crown(self) -> Image.Image:
        return Card._pill("الأغلى", 44, STEAL, CREAM, bh=74)

    @functools.lru_cache(maxsize=None)
    def diff_line(self) -> Image.Image:
        diff = abs(self.vals[0] - self.vals[1])
        img = Image.new("RGBA", (860, 200), (0, 0, 0, 0))
        T.blit(img, (430, 50), CAIRO, "الفرق", 44, 900, CREAM, anchor="mm", soff=3)
        T.blit(img, (430, 135), RAKKAS, money_ar(diff), 86, None, BRASS, anchor="mm", soff=5)
        return img

    @functools.lru_cache(maxsize=None)
    def prompt(self) -> Image.Image:
        img = Image.new("RGBA", (860, 70), (0, 0, 0, 0))
        T.blit(img, (430, 35), CAIRO, "اكتب ١ أو ٢ في الكومنتس", 40, 900, CREAM, anchor="mm", soff=3)
        return img

    @functools.lru_cache(maxsize=None)
    def handle(self) -> Image.Image:
        img = Image.new("RGBA", (700, 70), (0, 0, 0, 0))
        T.blit(img, (350, 35), CAIRO, "تابعنا لتحدي جديد كل يوم", 34, 800, BRASS, anchor="mm", soff=3)
        return img

    def static(self) -> Image.Image:
        return self.header().copy()

    # ---- cover ------------------------------------------------------------------------------
    def cover(self) -> Image.Image:
        from .pieces import game_cover
        canvas = Image.new("RGBA", (W, self.CARD_H + 40), (0, 0, 0, 0))
        for k in (0, 1):
            c = self.player_card(k)
            canvas.alpha_composite(c, (self.XS[k] - c.width // 2, 20))
        v = self.vs(); canvas.alpha_composite(v, (W // 2 - v.width // 2, 20 + self.D // 2 + 16 - v.height // 2))
        return game_cover(TITLE, SUBTITLE, canvas, [("مين أغلى؟", BRASS, INK), ("١ ولا ٢", CREAM, INK)],
                          (230, 126, 34), self.eps[self.win ^ 1])

    # ---- frames -----------------------------------------------------------------------------
    def counter(self, base, t):
        tl = self.tl; cx, cy = self.RING_C; R = self.RING_R
        el = clamp(t - tl.count_start, 0, COUNT); left = COUNT - int(el) if t < tl.count_end else 0
        col = STEAL if left > 6 else (BRASS if left > 3 else RED)
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
        d.ellipse([cx - R + 14, cy - R + 14, cx + R - 14, cy + R - 14], fill=(6, 28, 21, 200))
        box = [cx - R, cy - R, cx + R, cy + R]
        d.arc(box, 0, 360, fill=(255, 255, 255, 45), width=18)
        frac = 1 - el / COUNT
        if frac > 0:
            d.arc(box, -90, -90 + 360 * frac, fill=col + (255,), width=20)
            ang = math.radians(-90 + 360 * frac)
            hx, hy = cx + R * math.cos(ang), cy + R * math.sin(ang)
            d.ellipse([hx - 15, hy - 15, hx + 15, hy + 15], fill=CREAM + (255,), outline=INK + (255,), width=3)
        base.alpha_composite(ov)
        sub = el - int(el); pop = 1.0 + 0.14 * (1 - clamp(sub * 4)) if t < tl.count_end else 1.0
        paste_c(base, glyph(ar_num(left), 120, CREAM, rtl=False), cx, cy - 6, scale=pop)

    def frame(self, t: float) -> Image.Image:
        tl = self.tl
        if t < tl.READY_END - 0.15:
            return self.intro(t).convert("RGB")
        base = self.base.copy()
        rv = seg(t, tl.reveal, tl.reveal + 0.35)
        for k in (0, 1):
            p = seg(t, tl.card_t[k], tl.card_t[k] + 0.35)
            if p <= 0:
                continue
            loser = rv > 0 and k != self.win
            card = self.player_card(k, dim=loser)
            sc = (0.6 + 0.4 * eob(p)) * (1.06 if rv > 0 and k == self.win else 1.0)
            cy = self.CARD_TOP + self.CARD_H // 2 + int(40 * (1 - p))
            py = self.CARD_TOP + self.D // 2 + 16 + int(40 * (1 - p))   # photo centre
            if rv > 0 and k == self.win:                          # brass glow behind the winner
                g = Image.new("RGBA", (W, H), (0, 0, 0, 0)); gd = ImageDraw.Draw(g)
                x = self.XS[k]; r = 250 + 10 * math.sin(t * 6)
                gd.ellipse([x - r, py - r + 60, x + r, py + r + 60], fill=BRASS + (int(70 * rv),))
                base.alpha_composite(g)
            paste_c(base, card, self.XS[k], cy, scale=sc, opacity=min(1.0, p * 2))
        vp = seg(t, tl.vs_t, tl.vs_t + 0.3)
        if vp > 0 and rv < 1:
            paste_c(base, self.vs(), W // 2, self.CARD_TOP + self.D // 2 + 16, scale=0.4 + 0.6 * eob(vp), opacity=1 - rv)
        if t < tl.reveal:
            if t >= tl.count_start - 0.3:
                self.counter(base, t)
                paste_c(base, self.prompt(), W // 2, 1508, opacity=seg(t, tl.count_start - 0.3, tl.count_start))
            if tl.count_end <= t:
                fl = seg(t, tl.count_end, tl.count_end + 0.15)
                if fl < 1:
                    base.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, int(120 * (1 - fl)))))
        else:                                                    # reveal
            rp = t - tl.reveal
            if rp < 0.18:
                base.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, int(150 * (1 - rp / 0.18)))))
            for k in (0, 1):
                vp = seg(t, tl.reveal + 0.1 + 0.25 * (k != self.win), tl.reveal + 0.45 + 0.25 * (k != self.win))
                if vp > 0:
                    paste_c(base, self.value_pill(k), self.XS[k], self.CARD_TOP + self.PRICE_Y, scale=0.8 + 0.2 * eob(vp), opacity=vp)
            cp = seg(t, tl.reveal + 0.5, tl.reveal + 0.8)
            if cp > 0:
                paste_c(base, self.crown(), self.XS[self.win], self.CARD_TOP - 34, scale=0.5 + 0.5 * eob(cp), opacity=cp)
            dp = seg(t, tl.reveal + 0.9, tl.reveal + 1.3)
            if dp > 0:
                paste_c(base, self.diff_line(), W // 2, 1345, scale=0.9 + 0.1 * eob(dp), opacity=dp)
            hp = seg(t, tl.reveal + 1.4, tl.reveal + 1.8)
            if hp > 0:
                paste_c(base, self.handle(), W // 2, 1500, opacity=hp)
        x = seg(t, tl.READY_END - 0.15, tl.READY_END)
        if x < 1:
            base = Image.blend(self.intro(t), base, x)
        fout = seg(t, tl.dur - 0.3, tl.dur)
        if fout > 0:
            base.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, int(255 * fout))))
        return base.convert("RGB")

    # ---- sound ------------------------------------------------------------------------------
    def audio(self, path: Path) -> Path:
        tl = self.tl
        f = Foley(tl.dur, int(self.eps[0].get("tm_id", 7)) ^ int(self.eps[1].get("tm_id", 11)))
        f.intro(tl.LOGO_END)
        for k, ct in enumerate(tl.card_t):
            f.put(f.card_slap(1.1 + 0.15 * k), ct + 0.05, 0.9)
        f.put(f.domino(0.95), tl.vs_t + 0.05, 0.9)
        f.put(f.riffle(), tl.count_start - 0.05, 0.5)
        for k in range(COUNT + 1):
            acc = COUNT - k <= 3
            f.put(f.tick(acc), tl.count_start + k, 0.35 if acc else 0.25)
        f.put(f.glass(1.0), tl.hint_at, 0.4)
        f.put(f.whistle(), tl.count_end + 0.02, 0.45)
        f.put(f.card_slap(1.3), tl.reveal, 1.0)
        f.put(f.domino(0.9), tl.reveal + 0.08, 0.7)
        f.put(f.glass(1.02), tl.reveal + 0.55, 0.45)
        return f.write(path)

