#!/usr/bin/env python3
"""Verified datasets ko download, validate aur data/quran.db mein build karta hai.

Kya hota hai:
  1. data/sources.json mein likhi files download hoti hain (ya data/raw/ cache se aati hain)
  2. Har file ka SHA-256 data/manifest.json se match hota hai. Fark aaya to build ruk jata hai
     (taake koi bhi text chupke se na badal sake). Naya data jaan-boojh kar lena ho to --update-manifest
  3. Strict validation: 114 surah, 6236 ayah, har edition mein sahi count/order, koi khali ayah nahi,
     Juz/Page/Ruku/Sajda ke totals sahi
  4. SQLite database + full-text search index banta hai

Is script mein Quran ka koi text khud likha hua nahi hai. Sab kuch sources se aata hai.

Usage:
    python scripts/build_db.py                    # raw cache ya download, manifest verify
    python scripts/build_db.py --update-manifest  # naya data accept karo aur hashes dobara likho
    python scripts/build_db.py --offline          # sirf data/raw/ use karo, network nahi
"""
import argparse
import hashlib
import json
import sqlite3
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.textnorm import arabic_key, normalize  # noqa: E402

DATA, RAW = ROOT / "data", ROOT / "data" / "raw"
EXPECTED = {"surahs": 114, "ayahs": 6236, "juz": 30, "pages": 604, "rukus": 556, "manzils": 7, "sajdas": 15}
REVELATION = {"Mecca": "meccan", "Madina": "medinan"}


class BuildError(Exception):
    pass


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def download(url: str, retries: int = 3) -> bytes:
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "quran-backend-builder/1.0"})
            with urllib.request.urlopen(req, timeout=90) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            if attempt == retries:
                raise BuildError(f"Could not download {url}: {e}")
            time.sleep(2 * attempt)


def load_file(name: str, url: str, offline: bool) -> bytes:
    RAW.mkdir(parents=True, exist_ok=True)
    path = RAW / name
    if path.exists():
        return path.read_bytes()
    if offline:
        raise BuildError(f"--offline given but {path} is missing")
    print(f"  downloading {name}")
    data = download(url)
    path.write_bytes(data)
    return data


# ---------------------------------------------------------------- validation
def validate(info: dict, arabic: dict, texts: dict) -> dict:
    """Structure check. Raise BuildError agar kuch bhi galat ho. Cross-check stats return karta hai."""
    chapters = info.get("chapters", [])
    if len(chapters) != EXPECTED["surahs"]:
        raise BuildError(f"expected 114 surahs, found {len(chapters)}")
    counts = [len(c["verses"]) for c in chapters]
    if sum(counts) != EXPECTED["ayahs"]:
        raise BuildError(f"expected 6236 ayahs, found {sum(counts)}")
    expected_order = [(s + 1, a + 1) for s, n in enumerate(counts) for a in range(n)]

    for key, rows in {**arabic, **texts}.items():
        if len(rows) != EXPECTED["ayahs"]:
            raise BuildError(f"{key}: expected 6236 ayahs, found {len(rows)}")
        if [(r["chapter"], r["verse"]) for r in rows] != expected_order:
            raise BuildError(f"{key}: ayah order/numbering does not match the reference structure")
        empty = [(r["chapter"], r["verse"]) for r in rows if not str(r["text"]).strip()]
        if empty:
            raise BuildError(f"{key}: empty text at {empty[:3]}")

    for name, want in (("juzs", "juz"), ("pages", "pages"), ("rukus", "rukus"), ("manzils", "manzils"), ("sajdas", "sajdas")):
        got = info[name]["count"]
        if got != EXPECTED[want]:
            raise BuildError(f"{name}: expected {EXPECTED[want]}, found {got}")

    prev = (0, 0, 0, 0)
    for c in chapters:
        for v in c["verses"]:
            cur = (v["juz"], v["page"], v["ruku"], v["manzil"])
            if any(x < p for x, p in zip(cur, prev)):
                raise BuildError(f"section numbers go backwards at {c['chapter']}:{v['verse']}")
            prev = cur
    if (prev[0], prev[1], prev[3]) != (30, 604, 7):
        raise BuildError("last ayah must be in juz 30, page 604, manzil 7")

    for c in chapters:
        first = c["arabicname"].split(" ", 1)
        if normalize(first[0]) != "سوره" or len(first) < 2:
            raise BuildError(f"unexpected Arabic name format for surah {c['chapter']}")
        if c["revelation"] not in REVELATION:
            raise BuildError(f"unknown revelation value {c['revelation']!r}")

    if not normalize(arabic["uthmani"][0]["text"]).startswith("بسم الله الرحمن الرحيم"):
        raise BuildError("1:1 does not look like the Bismillah")

    # Do alag scripts (Uthmani aur Indo-Pak) ko normalise karke compare karo: ek hi text hona chahiye
    same = sum(1 for a, b in zip(arabic["uthmani"], arabic["indopak"])
               if arabic_key(a["text"]).replace(" ", "") == arabic_key(b["text"]).replace(" ", ""))
    return {"script_crosscheck_match": round(same / EXPECTED["ayahs"], 4)}


# ---------------------------------------------------------------- build
SCHEMA = """
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE surahs(
  id INTEGER PRIMARY KEY, name_ar TEXT NOT NULL, name_translit TEXT NOT NULL, name_meaning TEXT NOT NULL,
  revelation TEXT NOT NULL, ayah_count INTEGER NOT NULL, first_ayah_id INTEGER NOT NULL, bismillah_pre INTEGER NOT NULL,
  juz_start INTEGER NOT NULL, page_start INTEGER NOT NULL, page_end INTEGER NOT NULL);
CREATE TABLE ayahs(
  id INTEGER PRIMARY KEY, surah INTEGER NOT NULL, ayah INTEGER NOT NULL, juz INTEGER NOT NULL, page INTEGER NOT NULL,
  ruku INTEGER NOT NULL, manzil INTEGER NOT NULL, hizb_quarter INTEGER NOT NULL, sajda INTEGER NOT NULL DEFAULT 0,
  text_uthmani TEXT NOT NULL, text_indopak TEXT NOT NULL, UNIQUE(surah, ayah));
CREATE TABLE sources(
  key TEXT PRIMARY KEY, kind TEXT NOT NULL, language TEXT NOT NULL, name TEXT NOT NULL, author TEXT NOT NULL,
  direction TEXT NOT NULL, origin TEXT NOT NULL, is_default INTEGER NOT NULL DEFAULT 0, sort INTEGER NOT NULL);
CREATE TABLE texts(source TEXT NOT NULL, ayah_id INTEGER NOT NULL, text TEXT NOT NULL, PRIMARY KEY(source, ayah_id)) WITHOUT ROWID;
CREATE VIRTUAL TABLE search_fts USING fts5(body, ayah_id UNINDEXED, source UNINDEXED, lang UNINDEXED, tokenize='unicode61 remove_diacritics 2');
CREATE INDEX idx_ayahs_juz ON ayahs(juz); CREATE INDEX idx_ayahs_page ON ayahs(page);
CREATE INDEX idx_ayahs_ruku ON ayahs(ruku); CREATE INDEX idx_ayahs_manzil ON ayahs(manzil);
CREATE INDEX idx_ayahs_sajda ON ayahs(sajda) WHERE sajda > 0;
"""


def build(out: Path, info: dict, arabic: dict, texts: dict, cfg: dict, extra_meta: dict) -> None:
    tmp = out.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    db = sqlite3.connect(tmp)
    db.executescript(SCHEMA)

    sajda_kind = {}
    for ref in info["sajdas"]["references"]:
        sajda_kind[(ref["chapter"], ref["verse"])] = 2 if ref.get("obligatory") else 1

    gid = 0
    for c in info["chapters"]:
        s = c["chapter"]
        first_id = gid + 1
        pages, juzs = [], []
        for v in c["verses"]:
            gid += 1
            a = v["verse"]
            pages.append(v["page"]); juzs.append(v["juz"])
            db.execute(
                "INSERT INTO ayahs VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (gid, s, a, v["juz"], v["page"], v["ruku"], v["manzil"], v["maqra"], sajda_kind.get((s, a), 0),
                 arabic["uthmani"][gid - 1]["text"], arabic["indopak"][gid - 1]["text"]),
            )
        db.execute(
            "INSERT INTO surahs VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (s, c["arabicname"].split(" ", 1)[1], c["name"], c["englishname"], REVELATION[c["revelation"]],
             len(c["verses"]), first_id, 0 if s in (1, 9) else 1, juzs[0], pages[0], pages[-1]),
        )

    for i, src in enumerate(cfg["texts"]):
        db.execute("INSERT INTO sources VALUES (?,?,?,?,?,?,?,?,?)",
                   (src["key"], src["kind"], src["language"], src["name"], src["author"], src["direction"],
                    src["origin"], 1 if src.get("default") else 0, i))
        rows = texts[src["key"]]
        db.executemany("INSERT INTO texts VALUES (?,?,?)", [(src["key"], n + 1, r["text"]) for n, r in enumerate(rows)])
        db.executemany("INSERT INTO search_fts(body, ayah_id, source, lang) VALUES (?,?,?,?)",
                       [(normalize(r["text"]), n + 1, src["key"], src["language"]) for n, r in enumerate(rows)])

    for script in ("uthmani", "indopak"):  # dono scripts index hote hain taake spelling ka farq search na roke
        db.executemany("INSERT INTO search_fts(body, ayah_id, source, lang) VALUES (?,?,?,?)",
                       [(arabic_key(r["text"]), n + 1, script, "ar") for n, r in enumerate(arabic[script])])

    for k, v in extra_meta.items():
        db.execute("INSERT INTO meta VALUES (?,?)", (k, json.dumps(v)))
    db.commit()
    db.execute("INSERT INTO search_fts(search_fts) VALUES('optimize')")
    db.commit()
    db.execute("ANALYZE")
    db.execute("VACUUM")
    db.close()
    tmp.replace(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--update-manifest", action="store_true")
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--out", default=str(DATA / "quran.db"))
    args = ap.parse_args()

    cfg = json.loads((DATA / "sources.json").read_text(encoding="utf-8"))
    base = cfg["base_url"].format(ref=cfg["ref"])
    manifest_path = DATA / "manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {"files": {}}
    new_hashes = {}

    def fetch_json(file_name: str, url: str):
        raw = load_file(file_name, url, args.offline)
        h = sha256(raw)
        new_hashes[file_name] = h
        known = manifest["files"].get(file_name)
        if known and known != h and not args.update_manifest:
            raise BuildError(f"{file_name}: checksum changed!\n  expected {known}\n  got      {h}\n"
                             "The source data was modified. Review it, then rerun with --update-manifest if you accept it.")
        if not known and not args.update_manifest and manifest["files"]:
            raise BuildError(f"{file_name} is not in manifest.json. Rerun with --update-manifest to add it.")
        return json.loads(raw)

    try:
        print("Loading sources...")
        info = fetch_json(cfg["info_file"], base + cfg["info_file"])
        arabic = {a["key"]: fetch_json(a["file"] + ".json", f"{base}editions/{a['file']}.json")["quran"] for a in cfg["arabic"]}
        texts = {t["key"]: fetch_json(t["file"] + ".json", f"{base}editions/{t['file']}.json")["quran"] for t in cfg["texts"]}
        print("Validating...")
        stats = validate(info, arabic, texts)
    except BuildError as e:
        print(f"\nBUILD FAILED: {e}", file=sys.stderr)
        return 1

    if args.update_manifest or not manifest["files"]:
        manifest = {"source_ref": cfg["ref"], "base_url": base, "files": dict(sorted(new_hashes.items()))}
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
        print("manifest.json updated")

    version = sha256(json.dumps(manifest["files"], sort_keys=True).encode())[:12]
    meta = {"data_version": version, "built_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "counts": EXPECTED, **stats, "source_ref": cfg["ref"]}
    print("Building database...")
    build(Path(args.out), info, arabic, texts, cfg, meta)
    print(f"Done: {args.out}  (data_version {version}, script cross-check {stats['script_crosscheck_match']:.2%})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
