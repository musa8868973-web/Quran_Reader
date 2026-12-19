"""Search: reference (2:255), surah ka naam (fatiha, baqarah 255) aur full-text (Arabic / Urdu / English)."""
import difflib
import re

from . import db
from .textnorm import arabic_key, has_arabic_script, has_latin, normalize, tokens

URDU_ONLY = set("ٹڈڑںےۂھگچپژکی")
_ARTICLE = re.compile(r"^(al|an|ar|as|at|ash|ad|az|adh|ath|aal)(?=[a-z]{3})")
_REF_RE = re.compile(r"^\s*(\d{1,3})\s*[:.\-/ ]\s*(\d{1,3})\s*$")
_NUM_RE = re.compile(r"^\s*(\d{1,3})\s*$")
_NAME_NUM_RE = re.compile(r"^\s*(.+?)[\s:.\-/]+(\d{1,3})\s*$")


# ---------------------------------------------------------------- surah name matching
def _latin_key(s: str) -> str:
    s = re.sub(r"[^a-z]", "", normalize(s))
    return _ARTICLE.sub("", s)


def _skeleton(s: str) -> str:
    s = re.sub(r"[aeiouh]", "", _latin_key(s))
    return re.sub(r"(.)\1+", r"\1", s)


def find_surahs(query: str, limit: int = 5) -> list[tuple[int, int]]:
    """[(surah_id, score)] ; score 0-100. 80+ ko 'confident match' maana jata hai."""
    q = query.strip()
    if not q:
        return []
    scored: dict[int, int] = {}

    def bump(sid: int, score: int) -> None:
        scored[sid] = max(scored.get(sid, 0), score)

    if has_arabic_script(q):
        nq = arabic_key(q)
        nq = nq[len("سوره"):].strip() if nq.startswith("سوره") else nq
        nq = nq.replace(" ", "")
        if len(nq) < 2:
            return []
        for s in db.surahs():
            name = arabic_key(s["name_ar"]).replace(" ", "")
            name_noal = name[2:] if name.startswith("ل") and len(name) > 3 else name
            if nq in (name, name_noal):
                bump(s["id"], 100)
            elif name.startswith(nq) or name_noal.startswith(nq):
                bump(s["id"], 80)
        return sorted(scored.items(), key=lambda x: (-x[1], x[0]))[:limit]

    if not has_latin(q):
        return []
    key, sk = _latin_key(q), _skeleton(q)
    if len(key) < 3:
        return []
    for s in db.surahs():
        names = [s["name_translit"], s["name_meaning"]]
        for n in names:
            k, skn = _latin_key(n), _skeleton(n)
            if key == k:
                bump(s["id"], 100)
            elif sk and sk == skn:  # same consonants: spelling ke qareeb wale ko upar rakho (Fatiha > Fath)
                bump(s["id"], 85 + int(5 * difflib.SequenceMatcher(None, key, k).ratio()))
            elif k.startswith(key):
                bump(s["id"], 80)
            elif key in k and len(key) >= 4:
                bump(s["id"], 60)
            else:
                ratio = difflib.SequenceMatcher(None, key, k).ratio()
                if ratio >= 0.75:
                    bump(s["id"], int(ratio * 70))
    return sorted(scored.items(), key=lambda x: (-x[1], x[0]))[:limit]


# ---------------------------------------------------------------- reference parsing
def parse_reference(q: str):
    """'2:255' / '2 255' / '112' / 'baqarah 255' -> (surah, ayah|None) ya None."""
    m = _REF_RE.match(q) or _NUM_RE.match(q)
    if m:
        s = int(m.group(1))
        a = int(m.group(2)) if m.lastindex and m.lastindex >= 2 else None
        return _validate(s, a)
    m = _NAME_NUM_RE.match(q)
    if m:
        found = find_surahs(m.group(1), 1)
        if found and found[0][1] >= 80:
            return _validate(found[0][0], int(m.group(2)))
    return None


def _validate(s: int, a: int | None):
    sur = next((x for x in db.surahs() if x["id"] == s), None)
    if not sur:
        return None
    if a is not None and not 1 <= a <= sur["ayah_count"]:
        return None
    return s, a


# ---------------------------------------------------------------- full text search
def _fts_expr(toks: list[str], mode: str) -> str:
    toks = toks[:8]
    parts = []
    for i, t in enumerate(toks):
        t = t.replace('"', "")
        if not t:
            continue
        parts.append(f'"{t}"*' if i == len(toks) - 1 and len(t) >= 2 else f'"{t}"')
    return (" OR " if mode == "any" else " ").join(parts)


def resolve_langs(q: str, lang: str) -> list[str]:
    if lang != "auto":
        return [lang]
    if has_arabic_script(q):
        return ["ur"] if any(ch in URDU_ONLY for ch in q) else ["ar", "ur"]
    return ["en", "tl"]


def full_text(q: str, langs: list[str], mode: str = "all", source_keys: list[str] | None = None, surah: int | None = None):
    """Returns ordered ayah ids (best match first) aur har ayah mein kin sources mein match mila."""
    best: dict[int, float] = {}
    where: dict[int, set] = {}
    for lang in langs:
        expr = _fts_expr(tokens(q, arabic=(lang == "ar")), mode)
        if not expr:
            continue
        sql = "SELECT ayah_id, source, bm25(search_fts) AS score FROM search_fts WHERE search_fts MATCH ? AND lang = ?"
        for r in db.rows(sql, (expr, lang)):
            if source_keys and lang != "ar" and r["source"] not in source_keys:
                continue
            aid = int(r["ayah_id"])
            best[aid] = min(best.get(aid, 0.0), r["score"])
            where.setdefault(aid, set()).add(r["source"])
    ids = sorted(best, key=lambda i: (best[i], i))
    if surah:
        s = next(x for x in db.surahs() if x["id"] == surah)
        lo, hi = s["first_ayah_id"], s["first_ayah_id"] + s["ayah_count"] - 1
        ids = [i for i in ids if lo <= i <= hi]
    return ids, where
