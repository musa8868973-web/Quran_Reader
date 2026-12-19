"""Read-only SQLite access. Har thread ka apna connection; database immutable mode mein khulta hai."""
import json
import sqlite3
import threading
from functools import lru_cache

from .config import settings

_local = threading.local()


class DatabaseMissing(RuntimeError):
    pass


def conn() -> sqlite3.Connection:
    c = getattr(_local, "c", None)
    if c is None:
        try:
            c = sqlite3.connect(f"file:{settings.db_path}?mode=ro&immutable=1", uri=True, check_same_thread=False)
        except sqlite3.OperationalError as e:
            raise DatabaseMissing(f"Cannot open {settings.db_path}: {e}") from e
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA query_only=ON")
        c.execute("PRAGMA mmap_size=268435456")
        _local.c = c
    return c


def rows(sql: str, params=()) -> list:
    return conn().execute(sql, params).fetchall()


def one(sql: str, params=()):
    return conn().execute(sql, params).fetchone()


@lru_cache(maxsize=1)
def meta() -> dict:
    return {r["key"]: json.loads(r["value"]) for r in rows("SELECT key, value FROM meta")}


@lru_cache(maxsize=1)
def surahs() -> list:
    return [dict(r) for r in rows("SELECT * FROM surahs ORDER BY id")]


@lru_cache(maxsize=1)
def sources() -> dict:
    return {r["key"]: dict(r) for r in rows("SELECT * FROM sources ORDER BY sort")}


def surah_public(s: dict) -> dict:
    return {
        "id": s["id"], "name_ar": s["name_ar"], "name_translit": s["name_translit"], "name_meaning": s["name_meaning"],
        "revelation": s["revelation"], "ayah_count": s["ayah_count"], "bismillah_pre": bool(s["bismillah_pre"]),
        "juz_start": s["juz_start"], "page_start": s["page_start"], "page_end": s["page_end"],
    }


def ayah_ids_ref(surah: int, ayah: int) -> int | None:
    r = one("SELECT id FROM ayahs WHERE surah=? AND ayah=?", (surah, ayah))
    return r["id"] if r else None


def ayahs_by_ids(ids: list[int]) -> list:
    if not ids:
        return []
    marks = ",".join("?" * len(ids))
    found = {r["id"]: r for r in rows(f"SELECT * FROM ayahs WHERE id IN ({marks})", ids)}
    return [found[i] for i in ids if i in found]  # input ka order barqarar


def ayahs_range(first_id: int, last_id: int) -> list:
    return rows("SELECT * FROM ayahs WHERE id BETWEEN ? AND ? ORDER BY id", (first_id, last_id))


SECTION_COLUMN = {"juz": "juz", "page": "page", "ruku": "ruku", "manzil": "manzil"}
SECTION_MAX = {"juz": 30, "page": 604, "ruku": 556, "manzil": 7}


def section_ayahs(kind: str, n: int) -> list:
    return rows(f"SELECT * FROM ayahs WHERE {SECTION_COLUMN[kind]}=? ORDER BY id", (n,))


def texts_for(keys: list[str], ids: list[int]) -> dict:
    """{(source_key, ayah_id): text}"""
    if not keys or not ids:
        return {}
    kmarks, imarks = ",".join("?" * len(keys)), ",".join("?" * len(ids))
    out = {}
    for r in rows(f"SELECT source, ayah_id, text FROM texts WHERE source IN ({kmarks}) AND ayah_id IN ({imarks})", [*keys, *ids]):
        out[(r["source"], r["ayah_id"])] = r["text"]
    return out
