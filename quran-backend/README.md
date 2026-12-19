# Quran Reader: Backend API

Fast, read-only API for a Quran reading website: Arabic text (Uthmani and Indo-Pak), Urdu and English translations,
transliteration, audio links, search, and navigation by surah, juz, page, ruku and manzil.

- **Self-contained:** the data lives in a 28 MB SQLite file inside the project. No third-party API calls at request time, so it is fast (typically 5 to 40 ms) and does not break when someone else's API is down.
- **Light:** about 70 MB RAM in my measurements. Runs on the smallest paid (and most free) hosting plans.
- **Verified data pipeline:** text is imported from published sources with checksums and strict validation. Nothing is hand-typed. See [DATA_SOURCES.md](DATA_SOURCES.md).
- **Smart search:** Arabic with or without harakat, Urdu, English, transliteration, references (`2:255`, `baqarah 255`) and surah names with spelling variations (`fatiha`, `yaseen`, `الفاتحة`).
- **Production basics:** ETag and cache headers, gzip, CORS allow-list, per-IP rate limits, consistent JSON errors, 57 tests.

> Religious content note: show translator credit (the API gives you the `sources` object), do not put ads right next to Quranic text, and have a qualified person review the final site. See [DATA_SOURCES.md](DATA_SOURCES.md) for licensing.

---

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env
uvicorn app.main:app --reload                          # http://localhost:8000
pytest
```
Open `http://localhost:8000/api/surahs/1`. Set `ENABLE_DOCS=true` for Swagger docs at `/docs`.

---

## API

All responses are JSON. Errors look like `{ "error": "message" }`. Data endpoints send `ETag` and `Cache-Control`, so browsers and CDNs cache them (send `If-None-Match` to get a `304`).

### Common display parameters
Most endpoints accept:

| Param | Default | Meaning |
|---|---|---|
| `translations` | defaults (`ur-jalandhry`, `en-sahih`) | comma list, or `all`, or `none`. Keys: `ur-jalandhry`, `ur-maududi`, `ur-junagarhi`, `ur-ahmedali`, `en-sahih`, `en-yusufali` |
| `transliteration` | `false` | include English transliteration |
| `script` | `uthmani` | `uthmani` or `indopak` |
| `reciter` | none | adds an `audio` URL to each ayah (see `/api/reciters`) |

### Reading
| Endpoint | Description |
|---|---|
| `GET /api/surahs` | all 114 surahs: Arabic name, transliterated name, meaning, meccan/medinan, ayah count, juz/page range, `bismillah_pre` |
| `GET /api/surahs/{1-114}` | a surah with its ayahs. Optional `from` and `to` for a range |
| `GET /api/ayah/{ref}` | one ayah. `ref` is `2:255` or a global number 1 to 6236. Returns `prev` / `next` |
| `GET /api/juz/{1-30}` | all ayahs of a juz |
| `GET /api/page/{1-604}` | a Madinah Mushaf page (can span surahs; response has a `surahs` map for headers) |
| `GET /api/ruku/{1-556}` and `GET /api/manzil/{1-7}` | same idea |
| `GET /api/sajdas` | the 15 sajdah ayahs, marked `recommended` or `obligatory` |
| `GET /api/random?surah=` | random ayah (`no-store`) |
| `GET /api/ayah-of-the-day?date=&tz=` | same ayah for everyone on a date. Timezone default `Asia/Karachi` |

`bismillah_pre` tells the UI whether to show a Bismillah line before the surah (false for surah 1, where it is already ayah 1, and for surah 9). The ayah texts themselves never contain a prefixed Bismillah.

### Search: `GET /api/search`
| Param | Default | Meaning |
|---|---|---|
| `q` | required | up to 100 characters |
| `lang` | `auto` | `auto`, `ar`, `ur`, `en`, `tl` (transliteration). `auto` detects the script |
| `mode` | `all` | `all` words must match, or `any` |
| `sources` | all | limit which translations are searched, e.g. `ur-maududi` |
| `surah` | none | search only inside one surah |
| `limit` / `offset` | 10 / 0 | `limit` is capped (default max 50) |

The response contains: `reference` (the ayah when `q` is like `2:255` or `baqarah 255`), `surahs` (matching surah names, best first), `total`, and `results` (each with `matched_in`). Results are ordered by relevance. Search matching ignores harakat and unifies letter variants (alef, yeh, kaf, heh), so `الصراط` and `ٱلصِّرَٰطَ` find the same ayahs. The server does not highlight matches; highlight the normalised words in the UI.

### Audio
Audio files are not served by this API; it gives you links.

- `reciter=alafasy` on any reading endpoint adds `audio` (ayah level) to each ayah, and `surah.audio_url` on `/api/surahs/{n}`.
- `GET /api/audio/{reciter}/{surah}/{ayah}` and `GET /api/audio/{reciter}/{surah}` redirect (302) to the real file. Use these in your player so you can change providers later without touching the frontend.
- `GET /api/reciters` lists reciters and whether they have ayah and/or full-surah audio.

> **Important:** the audio URL patterns (EveryAyah and Islamic Network) could not be tested from my build environment. Run `python scripts/check_audio.py --write` once on your machine. It checks every reciter and hides any that fail (`verified: false` in `data/reciters.json`). Also check each provider's terms of use.

### Other
`GET /api/info` (counts, data version, translations, reciters, notices), `GET /api/translations`, `GET /api/health`, `GET /api/seo/surah/{n}` (title, description, canonical, JSON-LD for the page head), `GET /sitemap.xml` (home + 114 surahs + 30 juz), `GET /robots.txt`, `POST /api/contact`.

### Example response (`GET /api/ayah/1:2?translations=en-sahih&reciter=alafasy`, shortened)
```json
{
  "ayah": {
    "id": 2, "surah": 1, "ayah": 2, "ref": "1:2", "juz": 1, "page": 1, "ruku": 1, "manzil": 1, "hizb_quarter": 1,
    "sajda": null, "text": "...", "translations": { "en-sahih": "..." },
    "audio": "https://everyayah.com/data/Alafasy_128kbps/001002.mp3"
  },
  "surah": { "id": 1, "name_translit": "Al-Faatiha", "ayah_count": 7, "bismillah_pre": false },
  "prev": "1:1", "next": "1:3",
  "sources": { "en-sahih": { "name": "Saheeh International", "origin": "tanzil.net" }, "_arabic": { "script": "uthmani" } }
}
```

---

## Frontend example

```js
const API = import.meta.env.VITE_API_URL;

export async function getSurah(n, opts = {}) {
  const qs = new URLSearchParams({ translations: "ur-jalandhry,en-sahih", ...opts });
  const res = await fetch(`${API}/api/surahs/${n}?${qs}`);
  if (!res.ok) throw new Error((await res.json()).error);
  return res.json();
}

export async function search(q, offset = 0) {
  const res = await fetch(`${API}/api/search?` + new URLSearchParams({ q, offset, limit: 10 }));
  return res.json(); // { reference, surahs, total, results }
}

// Player: new Audio(`${API}/api/audio/alafasy/${surah}/${ayah}`).play();
```
Tips: bookmarks, last-read position and theme belong in the browser (`localStorage`), so this backend needs no accounts. Use `page` and `juz` fields to build a Mushaf-style page view. Debounce the search box (about 300 ms) because search is limited to 40 requests per minute per IP.

---

## Deploy

The app is tiny, so any Docker host works: **Render**, **Railway**, **Fly.io**, **Hugging Face Spaces**, or a VPS.

```bash
docker build -t quran-api .
docker run -p 8000:8000 --env-file .env quran-api
```
Render: New > Web Service > Docker, set the environment variables, health check path `/api/health`.
After deploy: set `CORS_ORIGINS` to your frontend domain and `SITE_URL`/`SURAH_URL_PATTERN` to match your frontend routes, then use the API URL as `VITE_API_URL`.

Vercel might work (FastAPI plus a 28 MB file) but I did not test it, so Docker hosting is the safe choice. Put Cloudflare in front for free caching of the (very cacheable) responses.

## Configuration
See `.env.example`. Key settings: `CORS_ORIGINS`, `SITE_URL`, `RATE_LIMIT_PER_MIN`, `SEARCH_LIMIT_PER_MIN`, `DEFAULT_TZ`, `EVERYAYAH_BASE`, `ISLAMIC_NETWORK_BASE`.

## Project structure
```
app/            main.py (routes), db.py, search.py, audio.py, textnorm.py, config.py, ratelimit.py, contact.py
scripts/        build_db.py (download, verify, build), check_audio.py
data/           quran.db (built), sources.json, reciters.json, manifest.json (checksums)
tests/          57 tests: data integrity, API, search, caching, audio, CORS
DATA_SOURCES.md Dockerfile  requirements.txt  .env.example
```

## Known limits and ideas
- No tafsir, no word-by-word translation, and no per-word audio timing yet. These need extra datasets (Quran.com has them) and would be new tables in `build_db.py`.
- Roman Urdu translation is not included. A Roman Urdu edition exists in the source repository (`urd-abulaalamaududi-la`), but check its license, then add it to `data/sources.json`.
- Rate limits are in memory and per instance. With several instances, limit at the proxy or CDN.
- Contact messages are saved to `data/runtime/messages.jsonl` (lost when a free host restarts). Configure SMTP so you also get them by email.
