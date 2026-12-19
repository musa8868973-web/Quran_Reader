"""Database ki structure-level jaanch. (Text ki sahi hone ki zimmedari source + checksum + scholar review ki hai.)"""
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

from app import db
from app.textnorm import arabic_key, normalize

ROOT = Path(__file__).resolve().parent.parent


def test_totals():
    assert db.one("SELECT COUNT(*) c FROM surahs")["c"] == 114
    assert db.one("SELECT COUNT(*) c FROM ayahs")["c"] == 6236
    assert db.one("SELECT COUNT(DISTINCT juz) c FROM ayahs")["c"] == 30
    assert db.one("SELECT COUNT(DISTINCT page) c FROM ayahs")["c"] == 604
    assert db.one("SELECT COUNT(DISTINCT ruku) c FROM ayahs")["c"] == 556
    assert db.one("SELECT COUNT(DISTINCT manzil) c FROM ayahs")["c"] == 7
    assert db.one("SELECT COUNT(*) c FROM ayahs WHERE sajda > 0")["c"] == 15


def test_every_source_has_every_ayah_and_no_blanks():
    for key in db.sources():
        assert db.one("SELECT COUNT(*) c FROM texts WHERE source=?", (key,))["c"] == 6236, key
        assert db.one("SELECT COUNT(*) c FROM texts WHERE source=? AND TRIM(text)=''", (key,))["c"] == 0, key
    assert db.one("SELECT COUNT(*) c FROM ayahs WHERE TRIM(text_uthmani)='' OR TRIM(text_indopak)=''")["c"] == 0


def test_surah_counts_add_up_and_ids_are_contiguous():
    assert sum(s["ayah_count"] for s in db.surahs()) == 6236
    for s in db.surahs():
        got = db.one("SELECT COUNT(*) c, MIN(id) lo, MAX(id) hi FROM ayahs WHERE surah=?", (s["id"],))
        assert got["c"] == s["ayah_count"] and got["lo"] == s["first_ayah_id"] and got["hi"] == s["first_ayah_id"] + s["ayah_count"] - 1


def test_known_structure_facts():
    counts = {s["id"]: s["ayah_count"] for s in db.surahs()}
    assert (counts[1], counts[2], counts[9], counts[112], counts[114]) == (7, 286, 129, 4, 6)
    a = db.one("SELECT * FROM ayahs WHERE surah=2 AND ayah=255")
    assert (a["juz"], a["page"]) == (3, 42)
    assert normalize(db.one("SELECT text_uthmani t FROM ayahs WHERE id=1")["t"]).startswith("بسم الله الرحمن الرحيم")
    assert [s["bismillah_pre"] for s in db.surahs() if s["id"] in (1, 2, 9)] == [0, 1, 0]


def test_sections_are_monotonic():
    prev = (0, 0, 0, 0)
    for r in db.rows("SELECT juz,page,ruku,manzil FROM ayahs ORDER BY id"):
        cur = tuple(r)
        assert all(c >= p for c, p in zip(cur, prev))
        prev = cur


def test_two_scripts_agree():
    same = sum(1 for r in db.rows("SELECT text_uthmani u, text_indopak i FROM ayahs")
               if arabic_key(r["u"]).replace(" ", "") == arabic_key(r["i"]).replace(" ", ""))
    assert same / 6236 > 0.99


def test_manifest_matches_database_version():
    manifest = json.loads((ROOT / "data" / "manifest.json").read_text())
    version = hashlib.sha256(json.dumps(manifest["files"], sort_keys=True).encode()).hexdigest()[:12]
    assert db.meta()["data_version"] == version


def test_raw_files_still_match_manifest_if_present():
    manifest = json.loads((ROOT / "data" / "manifest.json").read_text())
    raw = ROOT / "data" / "raw"
    if not raw.exists():
        pytest.skip("data/raw not present")
    for name, h in manifest["files"].items():
        if (raw / name).exists():
            assert hashlib.sha256((raw / name).read_bytes()).hexdigest() == h, name


def test_validator_rejects_broken_data():
    spec = importlib.util.spec_from_file_location("build_db", ROOT / "scripts" / "build_db.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    raw = ROOT / "data" / "raw"
    if not (raw / "info.json").exists():
        pytest.skip("data/raw not present")
    cfg = json.loads((ROOT / "data" / "sources.json").read_text())
    load = lambda f: json.loads((raw / f"{f}.json").read_text())["quran"]  # noqa: E731
    info = json.loads((raw / "info.json").read_text())
    arabic = {a["key"]: load(a["file"]) for a in cfg["arabic"]}
    texts = {t["key"]: load(t["file"]) for t in cfg["texts"]}
    assert mod.validate(info, arabic, texts)["script_crosscheck_match"] > 0.99
    broken = {**texts, "ur-jalandhry": texts["ur-jalandhry"][:-1]}
    with pytest.raises(mod.BuildError):
        mod.validate(info, arabic, broken)
    blank = [dict(r) for r in texts["en-sahih"]]
    blank[100]["text"] = "  "
    with pytest.raises(mod.BuildError):
        mod.validate(info, arabic, {**texts, "en-sahih": blank})
