# Quran Reader

A full-stack Quran reading web application with a **React + TypeScript + Vite** frontend and a **FastAPI** backend backed by a self-contained SQLite database (`quran-backend/data/quran.db`). Configured for **single-project Vercel deployment** (static frontend + Python serverless backend) as well as local development.

---

## Project Structure

```text
QuranReader/
├── api/
│   └── index.py              # Vercel Python serverless entrypoint (wraps FastAPI app)
├── frontend/                 # React + TypeScript + Vite frontend
│   ├── src/
│   ├── .env.example
│   ├── package.json
│   └── vite.config.ts
├── quran-backend/            # FastAPI backend & SQLite data
│   ├── app/                  # API routes, search, audio links, rate limiting
│   ├── data/                 # quran.db, reciters.json, sources.json, manifest.json
│   ├── scripts/
│   ├── tests/
│   ├── .env.example
│   └── requirements.txt
├── requirements.txt          # Root Python dependencies for Vercel serverless build
├── vercel.json               # Unified Vercel build & routing configuration
└── README.md
```

---

## Features

### Frontend (`frontend/`)
- Uthmani and Indo-Pak Arabic scripts
- Urdu (`ur-jalandhry`, `ur-maududi`, `ur-junagarhi`, `ur-ahmedali`) and English (`en-sahih`, `en-yusufali`) translations + transliteration
- Verse-by-verse and Mushaf page-grouped views
- Ayah and full-surah audio playback via reciter redirects
- Full-text search with debouncing and ETag-cached API responses
- Local-first bookmarks, highlights, reflections, reading goals, and preferences in `localStorage`

### Backend (`quran-backend/` & `api/index.py`)
- Read-only, self-contained 29 MB SQLite database (`mode=ro&immutable=1`) — zero external DB setup required
- Smart search across Arabic (with/without harakat), Urdu, English, transliteration, and ayah references (`2:255`, `baqarah 255`)
- Navigation by Surah (`/api/surahs/{n}`), Ayah (`/api/ayah/{ref}`), Juz, Page, Ruku, Manzil, and Sajda
- Audio redirect endpoints (`/api/audio/{reciter}/{surah}/{ayah}`)
- ETag / Cache-Control headers, GZip compression, CORS, and per-IP rate limiting

---

## Local Development

### 1. Backend

```bash
cd quran-backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

> **Note:** `fastapi==0.168.3` requires Python 3.11+. If using `uv`: `uv venv --python 3.12 && uv pip install -r requirements.txt`.

Verify: http://localhost:8000/api/surahs/1

### 2. Frontend

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

Open http://localhost:5173 in your browser. If your backend runs on a different port, update `VITE_API_URL` in `frontend/.env`.

---

## Deploying to Vercel

This repository is ready for **one-click Vercel deployment** using `vercel.json`:

- **Frontend** is built with `cd frontend && npm install && npm run build` and served from `frontend/dist`.
- **Backend** is served as a Python Serverless Function at `/api/index` (`api/index.py`), bundling `quran-backend/**` (including `quran.db`).
- All `/api/*`, `/sitemap.xml`, and `/robots.txt` requests rewrite to `/api/index`; all other routes serve `index.html` for SPA routing.
- In production builds, `frontend/src/api.ts` automatically uses same-origin relative `/api/...` paths when `VITE_API_URL` is unset.

### Steps
1. Push this repository to GitHub.
2. Import the repository in [Vercel](https://vercel.com/new).
3. Keep the **Root Directory** as `.` (the repository root) and **Framework Preset** as `Other` (settings are read from `vercel.json`).
4. Optionally add environment variables in Vercel Project Settings (e.g. `SITE_URL`, `DEFAULT_TZ`, `ENABLE_DOCS`, `CORS_ORIGINS`).
5. Click **Deploy**.
