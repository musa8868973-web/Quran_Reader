import hashlib
import json
import random
import re
import time
from contextlib import asynccontextmanager
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, RedirectResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import audio, db
from .config import settings
from .contact import ContactIn, save_and_send
from .ratelimit import contact_limiter, general_limiter, search_limiter
from .search import find_surahs, full_text, parse_reference, resolve_langs

VERSION = "1.0.0"
TOTAL_AYAHS = 6236
DAY, HOUR = 86400, 3600


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        m = db.meta()
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"Database not ready ({e}). Run: python scripts/build_db.py") from e
    print(f"quran db ready: data_version={m['data_version']}")
    yield


app = FastAPI(
    title="Quran Reader API", version=VERSION, lifespan=lifespan,
    docs_url="/docs" if settings.enable_docs else None, redoc_url=None,
    openapi_url="/openapi.json" if settings.enable_docs else None,
)
app.add_middleware(GZipMiddleware, minimum_size=800)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=settings.cors_origin_regex or r"^http://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_methods=["GET", "POST", "OPTIONS"], allow_headers=["*"],
    expose_headers=["ETag", "Retry-After"], max_age=600,
)


@app.exception_handler(StarletteHTTPException)
async def http_error(_r: Request, exc: StarletteHTTPException):
    return JSONResponse({"error": exc.detail}, status_code=exc.status_code, headers=getattr(exc, "headers", None))


@app.exception_handler(RequestValidationError)
async def validation_error(_r: Request, exc: RequestValidationError):
    fields = sorted({str(e["loc"][-1]) for e in exc.errors() if e.get("loc")})
    return JSONResponse({"error": "Invalid request. Please check: " + ", ".join(fields) if fields else "Invalid request."}, status_code=422)


@app.exception_handler(Exception)
async def unhandled(_r: Request, exc: Exception):
    print("unhandled error:", type(exc).__name__, exc)
    return JSONResponse({"error": "Something went wrong. Please try again."}, status_code=500)


# ---------------------------------------------------------------- helpers
def respond(request: Request, payload, max_age: int = DAY, status: int = 200) -> Response:
    """JSON + ETag + Cache-Control. Quran ka data badalta nahi, isliye browser/CDN cache kar sakte hain."""
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
    headers = {"Cache-Control": "no-store" if max_age == 0 else f"public, max-age={max_age}, stale-while-revalidate={DAY}"}
    if max_age:
        etag = '"' + hashlib.md5(db.meta()["data_version"].encode() + body).hexdigest()[:20] + '"'
        headers["ETag"] = etag
        if request.headers.get("if-none-match") == etag:
            return Response(status_code=304, headers=headers)
    return Response(body, status_code=status, media_type="application/json", headers=headers)


def parse_translations(raw: str | None) -> list[str]:
    srcs = db.sources()
    keys = [k for k, v in srcs.items() if v["kind"] == "translation"]
    if raw is None or raw.strip().lower() == "default":
        return [k for k in keys if srcs[k]["is_default"]]
    raw = raw.strip().lower()
    if raw in ("", "none"):
        return []
    if raw == "all":
        return keys
    asked = list(dict.fromkeys(k.strip() for k in raw.split(",") if k.strip()))
    bad = [k for k in asked if k not in keys]
    if bad:
        raise HTTPException(422, f"Unknown translation(s): {', '.join(bad)}. Available: {', '.join(keys)}.")
    return asked


def get_reciter(key: str | None):
    if not key:
        return None
    r = audio.get(key)
    if not r:
        raise HTTPException(422, f"Unknown reciter. Available: {', '.join(x['key'] for x in audio.reciters())}.")
    return r


def sajda_label(v: int):
    return {1: "recommended", 2: "obligatory"}.get(v)


def build_ayahs(rows, script="uthmani", translations=(), translit=False, reciter=None) -> list[dict]:
    ids = [r["id"] for r in rows]
    keys = list(translations) + (["tl-latin"] if translit else [])
    texts = db.texts_for(keys, ids)
    out = []
    for r in rows:
        a = {
            "id": r["id"], "surah": r["surah"], "ayah": r["ayah"], "ref": f"{r['surah']}:{r['ayah']}",
            "juz": r["juz"], "page": r["page"], "ruku": r["ruku"], "manzil": r["manzil"], "hizb_quarter": r["hizb_quarter"],
            "sajda": sajda_label(r["sajda"]),
            "text": r["text_indopak"] if script == "indopak" else r["text_uthmani"],
        }
        if translit:
            a["transliteration"] = texts.get(("tl-latin", r["id"]))
        if translations:
            a["translations"] = {k: texts.get((k, r["id"])) for k in translations}
        if reciter:
            a["audio"] = audio.ayah_url(reciter, r["surah"], r["ayah"], r["id"])
        out.append(a)
    return out


def sources_info(translations, translit: bool, script: str) -> dict:
    srcs = db.sources()
    used = {k: {x: srcs[k][x] for x in ("name", "author", "language", "direction", "origin")} for k in translations}
    if translit:
        used["tl-latin"] = {x: srcs["tl-latin"][x] for x in ("name", "author", "language", "direction", "origin")}
    used["_arabic"] = {"script": script, "origin": "King Fahd Quran Printing Complex (qurancomplex.gov.sa)"}
    return used


def surah_or_404(n: int) -> dict:
    if not 1 <= n <= 114:
        raise HTTPException(404, "Surah number must be between 1 and 114.")
    return db.surahs()[n - 1]


def parse_ref_path(ref: str) -> int:
    m = re.fullmatch(r"(\d{1,3})[:.\-](\d{1,3})", ref.strip())
    if m:
        s = surah_or_404(int(m.group(1)))
        a = int(m.group(2))
        if not 1 <= a <= s["ayah_count"]:
            raise HTTPException(404, f"Surah {s['id']} has {s['ayah_count']} ayahs.")
        return s["first_ayah_id"] + a - 1
    if ref.strip().isdigit() and 1 <= int(ref) <= TOTAL_AYAHS:
        return int(ref)
    raise HTTPException(404, "Use a reference like 2:255, or a global ayah number between 1 and 6236.")


Script = Query("uthmani", pattern="^(uthmani|indopak)$")


# ---------------------------------------------------------------- routes
@app.get("/")
async def root():
    return {"name": "Quran Reader API", "version": VERSION, "status": "ok"}


@app.get("/api/health")
async def health():
    return {"status": "ok", "version": VERSION, "data_version": db.meta()["data_version"]}


@app.get("/api/info", dependencies=[Depends(general_limiter)])
def info(request: Request):
    m = db.meta()
    srcs = db.sources()
    return respond(request, {
        "version": VERSION, "data_version": m["data_version"], "data_built_at": m["built_at"], "counts": m["counts"],
        "scripts": [{"id": "uthmani", "name": "Uthmani (Madinah Mushaf)"}, {"id": "indopak", "name": "Indo-Pak"}],
        "translations": [{"key": k, **{x: v[x] for x in ("kind", "language", "name", "author", "direction", "origin")}, "default": bool(v["is_default"])} for k, v in srcs.items()],
        "reciters": [audio.public(r) for r in audio.reciters()],
        "limits": {"search_max_limit": settings.max_search_limit, "rate_limit_per_min": settings.rate_limit_per_min},
        "notice": "Texts come from third-party sources. Show translator credit (see `sources` in responses). Religious rulings need a qualified scholar.",
    })


@app.get("/api/surahs", dependencies=[Depends(general_limiter)])
def list_surahs(request: Request):
    return respond(request, {"surahs": [db.surah_public(s) for s in db.surahs()]})


@app.get("/api/surahs/{n}", dependencies=[Depends(general_limiter)])
def get_surah(request: Request, n: int, translations: str | None = None, transliteration: bool = False,
              script: str = Script, reciter: str | None = None,
              from_: int | None = Query(None, alias="from", ge=1), to: int | None = Query(None, ge=1)):
    s = surah_or_404(n)
    lo, hi = from_ or 1, to or s["ayah_count"]
    if lo > hi or hi > s["ayah_count"]:
        raise HTTPException(422, f"Range must be within 1..{s['ayah_count']} and from <= to.")
    tr, rec = parse_translations(translations), get_reciter(reciter)
    rows = db.ayahs_range(s["first_ayah_id"] + lo - 1, s["first_ayah_id"] + hi - 1)
    pub = db.surah_public(s)
    if rec:
        pub["audio_url"] = audio.surah_url(rec, n)
    return respond(request, {
        "surah": pub, "range": {"from": lo, "to": hi}, "ayahs": build_ayahs(rows, script, tr, transliteration, rec),
        "prev_surah": n - 1 if n > 1 else None, "next_surah": n + 1 if n < 114 else None,
        "sources": sources_info(tr, transliteration, script),
    })


@app.get("/api/ayah/{ref}", dependencies=[Depends(general_limiter)])
def get_ayah(request: Request, ref: str, translations: str | None = None, transliteration: bool = False,
             script: str = Script, reciter: str | None = None):
    aid = parse_ref_path(ref)
    tr, rec = parse_translations(translations), get_reciter(reciter)
    row = db.ayahs_by_ids([aid])[0]
    ayah = build_ayahs([row], script, tr, transliteration, rec)[0]
    s = db.surahs()[row["surah"] - 1]
    return respond(request, {
        "ayah": ayah, "surah": db.surah_public(s),
        "prev": f"{row['surah']}:{row['ayah'] - 1}" if row["ayah"] > 1 else None,
        "next": f"{row['surah']}:{row['ayah'] + 1}" if row["ayah"] < s["ayah_count"] else None,
        "sources": sources_info(tr, transliteration, script),
    })


def _section_route(kind: str):
    def handler(request: Request, n: int, translations: str | None = None, transliteration: bool = False,
                script: str = Script, reciter: str | None = None):
        top = db.SECTION_MAX[kind]
        if not 1 <= n <= top:
            raise HTTPException(404, f"{kind} must be between 1 and {top}.")
        tr, rec = parse_translations(translations), get_reciter(reciter)
        rows = db.section_ayahs(kind, n)
        ayahs = build_ayahs(rows, script, tr, transliteration, rec)
        involved = sorted({r["surah"] for r in rows})
        return respond(request, {
            "section": {"kind": kind, "number": n, "ayah_count": len(ayahs), "first": ayahs[0]["ref"], "last": ayahs[-1]["ref"],
                        "prev": n - 1 if n > 1 else None, "next": n + 1 if n < top else None},
            "surahs": {str(i): db.surah_public(db.surahs()[i - 1]) for i in involved},
            "ayahs": ayahs, "sources": sources_info(tr, transliteration, script),
        })
    handler.__name__ = f"get_{kind}"
    app.get(f"/api/{kind}/{{n}}", dependencies=[Depends(general_limiter)])(handler)


for _kind in db.SECTION_MAX:
    _section_route(_kind)


@app.get("/api/sajdas", dependencies=[Depends(general_limiter)])
def sajdas(request: Request, translations: str | None = None, script: str = Script):
    tr = parse_translations(translations)
    rows = db.rows("SELECT * FROM ayahs WHERE sajda > 0 ORDER BY id")
    return respond(request, {"count": len(rows), "ayahs": build_ayahs(rows, script, tr), "sources": sources_info(tr, False, script)})


@app.get("/api/random", dependencies=[Depends(general_limiter)])
def random_ayah(request: Request, surah: int | None = Query(None, ge=1, le=114), translations: str | None = None,
                transliteration: bool = False, script: str = Script, reciter: str | None = None):
    tr, rec = parse_translations(translations), get_reciter(reciter)
    if surah:
        s = db.surahs()[surah - 1]
        aid = random.randint(s["first_ayah_id"], s["first_ayah_id"] + s["ayah_count"] - 1)
    else:
        aid = random.randint(1, TOTAL_AYAHS)
    row = db.ayahs_by_ids([aid])[0]
    return respond(request, {"ayah": build_ayahs([row], script, tr, transliteration, rec)[0],
                             "surah": db.surah_public(db.surahs()[row["surah"] - 1]), "sources": sources_info(tr, transliteration, script)}, max_age=0)


@app.get("/api/ayah-of-the-day", dependencies=[Depends(general_limiter)])
def ayah_of_the_day(request: Request, date: str | None = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"), tz: str | None = None,
                    translations: str | None = None, transliteration: bool = False, script: str = Script, reciter: str | None = None):
    try:
        zone = ZoneInfo(tz or settings.default_tz)
    except (ZoneInfoNotFoundError, ValueError):
        raise HTTPException(422, "Unknown time zone. Use an IANA name like Asia/Karachi.")
    day = date or datetime.now(zone).strftime("%Y-%m-%d")
    try:
        datetime.strptime(day, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(422, "Invalid date.")
    aid = int(hashlib.sha256(f"ayah-of-the-day:{day}".encode()).hexdigest()[:8], 16) % TOTAL_AYAHS + 1
    tr, rec = parse_translations(translations), get_reciter(reciter)
    row = db.ayahs_by_ids([aid])[0]
    return respond(request, {"date": day, "ayah": build_ayahs([row], script, tr, transliteration, rec)[0],
                             "surah": db.surah_public(db.surahs()[row["surah"] - 1]), "sources": sources_info(tr, transliteration, script)}, max_age=600)


@app.get("/api/search", dependencies=[Depends(general_limiter), Depends(search_limiter)])
def search(request: Request, q: str = Query(..., min_length=1, max_length=100),
           lang: str = Query("auto", pattern="^(auto|ar|ur|en|tl)$"), mode: str = Query("all", pattern="^(all|any)$"),
           sources: str | None = None, surah: int | None = Query(None, ge=1, le=114),
           limit: int = Query(10, ge=1), offset: int = Query(0, ge=0),
           translations: str | None = None, transliteration: bool = False, script: str = Script, reciter: str | None = None):
    limit = min(limit, settings.max_search_limit)
    tr, rec = parse_translations(translations), get_reciter(reciter)
    source_keys = parse_translations(sources) if sources else None

    ref = parse_reference(q)
    surah_matches = [s for s, score in find_surahs(q) if score >= 60]
    if ref:
        surah_matches = [ref[0]] + [s for s in surah_matches if s != ref[0]]
    surah_matches = surah_matches[:5]

    reference = None
    if ref and ref[1]:
        s = db.surahs()[ref[0] - 1]
        reference = build_ayahs(db.ayahs_by_ids([s["first_ayah_id"] + ref[1] - 1]), script, tr, transliteration, rec)[0]

    ids, where = ([], {})
    if not ref:  # '2:255' ya '112' jaisi query par text search bekaar hai
        ids, where = full_text(q, resolve_langs(q, lang), mode, source_keys, surah)
    page = ids[offset:offset + limit]
    results = build_ayahs(db.ayahs_by_ids(page), script, tr, transliteration, rec)
    for a in results:
        a["matched_in"] = sorted(where.get(a["id"], []))
    return respond(request, {
        "query": q, "reference": reference, "surahs": [db.surah_public(db.surahs()[i - 1]) for i in surah_matches],
        "total": len(ids), "limit": limit, "offset": offset, "results": results, "sources": sources_info(tr, transliteration, script),
    }, max_age=HOUR)


@app.get("/api/translations", dependencies=[Depends(general_limiter)])
def translations_list(request: Request):
    return respond(request, {"translations": [{"key": k, **{x: v[x] for x in ("kind", "language", "name", "author", "direction", "origin")},
                                               "default": bool(v["is_default"])} for k, v in db.sources().items()]})


@app.get("/api/reciters", dependencies=[Depends(general_limiter)])
def reciters_list(request: Request):
    return respond(request, {"reciters": [audio.public(r) for r in audio.reciters()]}, max_age=HOUR)


@app.get("/api/audio/{reciter}/{surah}/{ayah}", dependencies=[Depends(general_limiter)])
def audio_ayah(reciter: str, surah: int, ayah: int):
    """Stable link: frontend isi ko use kare, provider badalna ho to sirf backend badlega."""
    rec = audio.get(reciter) or _no_reciter()
    s = surah_or_404(surah)
    if not 1 <= ayah <= s["ayah_count"]:
        raise HTTPException(404, f"Surah {surah} has {s['ayah_count']} ayahs.")
    url = audio.ayah_url(rec, surah, ayah, s["first_ayah_id"] + ayah - 1)
    if not url:
        raise HTTPException(404, "This reciter has no ayah-by-ayah audio.")
    return RedirectResponse(url, status_code=302, headers={"Cache-Control": f"public, max-age={DAY}"})


@app.get("/api/audio/{reciter}/{surah}", dependencies=[Depends(general_limiter)])
def audio_surah(reciter: str, surah: int):
    rec = audio.get(reciter) or _no_reciter()
    surah_or_404(surah)
    url = audio.surah_url(rec, surah)
    if not url:
        raise HTTPException(404, "This reciter has no full-surah audio.")
    return RedirectResponse(url, status_code=302, headers={"Cache-Control": f"public, max-age={DAY}"})


def _no_reciter():
    raise HTTPException(404, "Unknown reciter.")


# ---------------------------------------------------------------- SEO helpers (frontend SPA ke liye)
@app.get("/api/seo/surah/{n}", dependencies=[Depends(general_limiter)])
def seo_surah(request: Request, n: int):
    s = surah_or_404(n)
    url = settings.site_url + settings.surah_url_pattern.format(n=n)
    title = f"Surah {s['name_translit']} ({s['name_ar']}): Read with Urdu Translation & Audio"
    desc = (f"Read Surah {s['name_translit']} ({s['name_meaning']}), a {s['revelation']} surah with {s['ayah_count']} ayahs. "
            "Arabic text with Urdu and English translation and audio recitation.")
    return respond(request, {
        "title": title, "description": desc, "canonical": url,
        "openGraph": {"title": title, "description": desc, "url": url, "type": "article"},
        "jsonLd": [{"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": settings.site_url + "/"},
            {"@type": "ListItem", "position": 2, "name": f"Surah {s['name_translit']}", "item": url}]}],
    })


@app.get("/sitemap.xml")
def sitemap():
    today = time.strftime("%Y-%m-%d", time.gmtime())
    urls = ["/"] + [settings.surah_url_pattern.format(n=i) for i in range(1, 115)] + [settings.juz_url_pattern.format(n=i) for i in range(1, 31)]
    items = "\n".join(f"  <url><loc>{settings.site_url}{u}</loc><lastmod>{today}</lastmod></url>" for u in urls)
    return Response(f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{items}\n</urlset>', media_type="application/xml")


@app.get("/robots.txt")
def robots():
    return Response(f"User-agent: *\nAllow: /\n\nSitemap: {settings.site_url}/sitemap.xml\n", media_type="text/plain")


@app.post("/api/contact", status_code=201, dependencies=[Depends(contact_limiter)])
async def contact(payload: ContactIn):
    if payload.website:
        return {"ok": True}
    await run_in_threadpool(save_and_send, payload)
    return {"ok": True, "message": "Thanks! We received your message."}
