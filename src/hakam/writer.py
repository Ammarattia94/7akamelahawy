"""Arabic names and captions, written by Claude Code on the user's Claude subscription.

Claude runs headless (`claude -p`) with no tools, in an empty folder, and must answer in a
fixed JSON shape. Auth: CLAUDE_CODE_OAUTH_TOKEN (made once with `claude setup-token`).
Names are cached in state/names_ar.json so a player or club is always spelled the same way.
Without Claude: cached names, then the Wikidata Arabic label; the caption uses a template.
"""
from __future__ import annotations

import json
import logging
import os
import random
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import httpx

from .config import ROOT, USER_AGENT

log = logging.getLogger(__name__)
NAMES_PATH = ROOT / "state" / "names_ar.json"

POSITION_AR = {
    "Goalkeeper": "حارس مرمى", "Centre-Back": "قلب دفاع", "Left-Back": "ظهير أيسر",
    "Right-Back": "ظهير أيمن", "Defensive Midfield": "وسط دفاعي", "Central Midfield": "وسط ملعب",
    "Attacking Midfield": "وسط هجومي", "Left Midfield": "وسط أيسر", "Right Midfield": "وسط أيمن",
    "Left Winger": "جناح أيسر", "Right Winger": "جناح أيمن", "Second Striker": "مهاجم ثاني",
    "Centre-Forward": "مهاجم صريح", "Defender": "مدافع", "Midfield": "لاعب وسط", "Attack": "مهاجم",
}

SCHEMA = {
    "type": "object",
    "properties": {
        "name_ar": {"type": "string"},
        "club_ar": {"type": "string"},
        "caption": {"type": "string"},
    },
    "required": ["name_ar", "club_ar", "caption"],
    "additionalProperties": False,
}

PROMPT = """أنت تكتب لصفحة كرة قدم مصرية اسمها «حكم القهاوي» على انستجرام. البوست ريل لعبة «من اللاعب؟»: الجمهور يشوف مسيرة لاعب (شعارات الأندية فقط) ويخمّن اسمه، وفي آخر الفيديو الكشف.

البيانات (من ترانسفير ماركت، JSON):
{data}

المطلوب:
- name_ar: اسم اللاعب بالعربي بالكتابة الشائعة في الإعلام المصري (حرف G يُكتب ج: Morgan → مورجان). اسم الشهرة فقط، كلمتين بحد أقصى إلا لو مشهور بأكثر.
- club_ar: اسم ناديه الحالي "{club}" بالعربي بالشكل الشائع القصير (مثال: Chelsea FC → تشيلسي، Real Madrid → ريال مدريد).
- caption: كابشن بالعامية المصرية، من ٢ إلى ٤ سطور قصيرة، بحد أقصى ٣٥٠ حرف:
  * سطر أول خطّاف يشد (تحدّي، مثلاً إن قليلين هيعرفوه)، حسب المستوى: {difficulty_ar}.
  * ممنوع تمامًا ذكر اسم اللاعب أو ناديه الحالي أو أي معلومة تكشفه مباشرة.
  * اطلب من الناس يكتبوا الإجابة في التعليقات قبل ما يشوفوا الكشف.
  * بحد أقصى ٢ إيموجي، بدون هاشتاجات (بتتضاف تلقائيًا).
- استخدم البيانات فقط، ولا تخترع أرقام أو معلومات.
"""

FALLBACK_CAPTIONS = [
    "مسيرة كاملة قدامك… تقدر تعرفه قبل ما العدّاد يخلص؟ ⏱️\nاكتب إجابتك في التعليقات قبل الكشف 👇",
    "شعارات الأندية بس… مين اللاعب ده؟ 🤔\nاكتب اسمه في التعليقات وشوف الكشف في الآخر!",
    "لو عرفته في أول ٣ ثواني تبقى أسطورة 🔥\nاكتب إجابتك في التعليقات 👇",
]
DIFF_AR = {"easy": "سهل", "medium": "متوسط", "hard": "صعب"}


# ---- Claude ------------------------------------------------------------------------------------
def _claude_path() -> str | None:
    return shutil.which("claude") or shutil.which("claude.cmd")


def run_claude(prompt: str, schema: dict, model: str = "sonnet", timeout: int = 180) -> dict[str, Any] | None:
    if os.environ.get("HAKAM_NO_AI") == "1":
        return None
    exe = _claude_path()
    if not exe:
        log.warning("claude CLI not found; using fallbacks")
        return None
    cmd = [exe, "-p", "--output-format", "json", "--json-schema", json.dumps(schema), "--model", model,
           "--tools", "", "--no-session-persistence", "--setting-sources", "", "--strict-mcp-config"]
    with tempfile.TemporaryDirectory(prefix="hakam-claude-") as cwd:
        for attempt in (1, 2):
            try:
                proc = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8",
                                      cwd=cwd, timeout=timeout)
                data = json.loads(proc.stdout or "{}")
                out = data.get("structured_output")
                if proc.returncode == 0 and not data.get("is_error") and isinstance(out, dict):
                    return out
                log.warning("claude attempt %d failed (rc=%s): %s", attempt, proc.returncode,
                            (data.get("result") or proc.stderr or "")[:300])
            except (subprocess.TimeoutExpired, json.JSONDecodeError, OSError) as exc:
                log.warning("claude attempt %d error: %s", attempt, exc)
    return None


# ---- names cache -------------------------------------------------------------------------------
def load_names(path: Path | None = None) -> dict[str, dict[str, str]]:
    path = path or NAMES_PATH
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"players": {}, "clubs": {}}


def save_names(names: dict, path: Path | None = None) -> None:
    path = path or NAMES_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(names, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def wikidata_ar(name: str) -> str:
    try:
        r = httpx.get("https://www.wikidata.org/w/api.php", timeout=20, headers={"User-Agent": USER_AGENT},
                      params={"action": "wbsearchentities", "format": "json", "language": "en", "type": "item",
                              "limit": 1, "search": name})
        hits = r.json().get("search", [])
        if not hits:
            return ""
        qid = hits[0]["id"]
        ent = httpx.get(f"https://www.wikidata.org/wiki/Special:EntityData/{qid}.json", timeout=20,
                        headers={"User-Agent": USER_AGENT}).json()["entities"][qid]
        if "football" not in json.dumps(ent.get("descriptions", {}).get("en", {})).lower():
            return ""
        labels = ent.get("labels", {})
        return (labels.get("arz") or labels.get("ar") or {}).get("value", "")
    except Exception as exc:  # network / shape problems -> no fallback name
        log.warning("wikidata lookup failed for %s: %s", name, exc)
        return ""


# ---- public ------------------------------------------------------------------------------------
def write_episode(facts: dict, cfg: dict) -> dict[str, Any]:
    """facts: tm_id, name_en, club_en, club_id, difficulty, ... -> {name_ar, club_ar, caption, used_ai}."""
    names = load_names()
    wcfg = cfg.get("writer", {})
    out = run_claude(
        PROMPT.format(data=json.dumps(facts, ensure_ascii=False, indent=1), club=facts["club_en"],
                      difficulty_ar=DIFF_AR.get(facts.get("difficulty", ""), "متوسط")),
        SCHEMA, wcfg.get("model", "sonnet"), int(wcfg.get("timeout_seconds", 180)))
    pkey, ckey = str(facts["tm_id"]), str(facts["club_id"])
    cached_p, cached_c = names["players"].get(pkey), names["clubs"].get(ckey)
    name_ar = cached_p or (out or {}).get("name_ar", "").strip() or wikidata_ar(facts["name_en"])
    club_ar = cached_c or (out or {}).get("club_ar", "").strip()
    if not name_ar or not club_ar:
        raise ValueError(f"no Arabic name for {facts['name_en']} / {facts['club_en']} (Claude unavailable?)")
    caption = (out or {}).get("caption", "").strip()
    leaked = [s for s in (name_ar, club_ar, facts["name_en"], *name_ar.split(), *facts["name_en"].split())
              if len(s) > 2 and s in caption]
    if not caption or leaked:
        if leaked:
            log.warning("caption gave the answer away (%s); using a template caption", leaked)
        caption = random.Random(facts["tm_id"]).choice(FALLBACK_CAPTIONS)
    names["players"][pkey] = name_ar
    names["clubs"][ckey] = club_ar
    save_names(names)
    return {"name_ar": name_ar, "club_ar": club_ar, "caption": caption, "used_ai": out is not None}


def finish_caption(body: str, hashtags: list[str]) -> str:
    return "\n\n".join(p for p in (body.strip(), " ".join(hashtags)) if p)[:2200]
