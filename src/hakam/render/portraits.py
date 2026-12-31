"""A curated registry plus free Commons lead photos for new footballers."""

from ..config import ROOT
from PIL import Image, ImageDraw, ImageOps
import hashlib, html, json, re, functools, sys

S = ROOT / "assets/portraits"
CACHE = ROOT / "cache/commons"


def registry():
    return json.loads((S / "index.json").read_text(encoding="utf8"))


def locate(name):
    return next(
        (
            key
            for key, item in registry().items()
            if name.strip().casefold() in [v.casefold() for v in item["names"]]
        ),
        None,
    )


def details(key):
    if not re.fullmatch("[a-z0-9-]+", key):
        raise ValueError("Invalid portrait key")
    if key.startswith("commons-"):
        info = json.loads((CACHE / (key + ".json")).read_bytes())
        path = CACHE / (key + ".jpg")
    else:
        info = registry()[key]
        path = S / (key + ".jpg")
    if hashlib.sha256(path.read_bytes()).hexdigest() != info["sha256"]:
        raise ValueError("Portrait has changed, review again")
    return path, info


def note(ids):
    if not ids:
        return ""
    return "Photos via Wikimedia Commons. Circular crops, original licenses retained.\n" + "\n".join(
        details(i)[1]["credit"] for i in dict.fromkeys(ids)
    )


def discover(name):
    """Only accept a free lead photo from the named footballer's page with one clear face."""
    if key := locate(name):
        return key
    if not name.strip():
        return None
    import httpx
    import numpy as np

    tools = str(ROOT / "cache/portrait-cv4")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import cv2

    if not hasattr(cv2, "CascadeClassifier"):
        return None
    CACHE.mkdir(parents=True, exist_ok=True)
    key = "commons-" + hashlib.sha256(name.strip().casefold().encode()).hexdigest()[:20]
    if (CACHE / (key + ".json")).is_file():
        details(key)
        return key
    lang = "ar" if re.search("[\u0600-\u06ff]", name) else "en"
    with httpx.Client(
        headers={"User-Agent": "HakamFootballQuiz/1.0 (editorial photo attribution)"}, timeout=16
    ) as client:

        def query(host, **params):
            r = client.get(
                "https://" + host + "/w/api.php", params=dict(action="query", format="json", **params)
            )
            r.raise_for_status()
            (page,) = r.json()["query"]["pages"].values()
            return page

        page = query(
            lang + ".wikipedia.org",
            titles=name,
            prop="pageimages|extracts",
            piprop="name",
            pilicense="free",
            redirects=1,
            exintro=1,
            explaintext=1,
            exchars=750,
        )
        if not page.get("pageimage") or not re.search(
            "footballer|football player|soccer player|لاعب كرة قدم", page.get("extract", ""), re.I
        ):
            return None
        row = query(
            "commons.wikimedia.org",
            titles="File:" + page["pageimage"],
            prop="imageinfo",
            iiprop="url|extmetadata",
            iiurlwidth=500,
        )
        if not row.get("imageinfo"):
            return None
        info = row["imageinfo"][0]

        def field(k):
            v = info["extmetadata"].get(k, {}).get("value", "")
            return " ".join(html.unescape(re.sub("<[^>]*>", "", v)).split())

        license = field("LicenseShortName")
        link = field("LicenseUrl")
        author = field("Attribution") or field("Artist")
        if not author or not re.fullmatch(r"CC BY(-SA)? [1-4]\.0|CC0( 1.0)?|Public domain", license):
            return None
        if license.startswith("CC BY") and not re.match(
            "^https?://creativecommons.org/licenses/by(-sa)?/", link
        ):
            return None
        url = info.get("thumburl") or info["url"]
        if not url.startswith("https://upload.wikimedia.org/"):
            return None
        raw = client.get(url).raise_for_status().content
    from io import BytesIO

    img = ImageOps.exif_transpose(Image.open(BytesIO(raw))).convert("L")
    w, h = img.size
    detector = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    faces = detector.detectMultiScale(np.array(img), 1.10, 6, minSize=(85, 85))
    if len(faces) != 1:
        return None
    a, b, l, d = map(int, faces[0])
    crop = [(a + l / 2) / w, (b + d * 0.45) / h, min(1, 1.80 * l / w)]
    credit = " · ".join([author, row["title"][5:], license + " " + link, info["descriptionurl"]])
    if len(credit) > 440:
        return None
    item = dict(names=[name], crop=crop, credit=credit, sha256=hashlib.sha256(raw).hexdigest())
    (CACHE / (key + ".jpg")).write_bytes(raw)
    (CACHE / (key + ".json")).write_text(json.dumps(item, ensure_ascii=False), encoding="utf8")
    return key


@functools.lru_cache(30)
def medallion(i, size):
    path, info = details(i)
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    w, h = im.size
    u, v, per = info["crop"]
    side = min(w, h, int(per * w))
    a = max(0, min(w - side, round(w * u - side / 2)))
    b = max(0, min(h - side, round(h * v - side / 2)))
    area = im.resize((size - 16, size - 16), Image.Resampling.LANCZOS, box=(a, b, a + side, b + side))
    disc = Image.new("RGBA", (size * 3, size * 3))
    pen = ImageDraw.Draw(disc)
    for j, color in [(0, "#f3cb71"), (4, "#09291e"), (7, "#fff2c7")]:
        pen.ellipse((3 * j, 3 * j, size * 3 - 1 - 3 * j, size * 3 - 1 - 3 * j), fill=color)
    disc = disc.resize((size, size), Image.Resampling.LANCZOS)
    k = size - 16
    mask = Image.new("L", (k * 3, k * 3))
    ImageDraw.Draw(mask).ellipse((0, 0, k * 3 - 1, k * 3 - 1), fill=255)
    disc.paste(area, (8, 8), mask.resize((k, k), Image.Resampling.LANCZOS))
    return disc


def photo(im, i, x, y, d):
    med = medallion(i, d)
    im.alpha_composite(med, (x - d // 2, y - d // 2))
