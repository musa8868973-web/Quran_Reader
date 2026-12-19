# Quran Reader Frontend

Responsive Quran reading experience built with React, TypeScript and Vite. It is designed to run alongside the existing FastAPI backend in this repository.

## Run locally

Terminal 1 — backend (from the repository root):

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

Terminal 2 — frontend:

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

Open http://localhost:5173. The default API URL is http://localhost:8000. Set `VITE_API_URL` to the deployed API origin when needed. Configure the backend's `CORS_ORIGINS` to include the frontend origin.

## Backend contract integration

The typed API client in `src/api.ts` uses the existing routes and response shapes:

- `GET /api/info`, `/api/surahs`, `/api/surahs/{n}`, `/api/ayah/{ref}`
- `GET /api/ayah-of-the-day`, `/api/search`, `/api/reciters`
- `GET /api/audio/{reciter}/{surah}/{ayah}` (redirects to the configured audio provider)

Search uses offset pagination and is debounced to avoid exceeding the API's search rate limit. The API client retains ETags and reuses cached JSON for `304 Not Modified` responses. Errors are read from the backend's `{ "error": "message" }` format.

## Local-first personal data

The backend is intentionally read-only and has no authentication or user-specific write endpoints. Bookmarks, highlights, reflections, last-read position, reading goal, theme, script, translation, font size, playback speed and recent audio position are stored in this browser's `localStorage`. They are not uploaded or synchronized between devices. No account, token, fake cloud sync, ads or tracking SDK is added.

## Current scope and backend limitations

- The reader supports Uthmani and Indo-Pak script selection, Urdu/English translations, transliteration, verse-by-verse reading and page-grouped Mushaf presentation.
- Audio uses the backend's stable redirect endpoint. Provider availability still depends on the backend's reciter verification data and provider terms. Offline audio is not claimed.
- Tafsir, word-by-word translation, per-word audio timing, folders, reminder scheduling and cross-device synchronization are not implemented by the supplied backend and are not fabricated by this frontend.
- The current personal collection is a browser-local saved-ayah/reflection list rather than server-backed folders.
- Search results use the backend's `limit`/`offset` contract. The UI currently shows the first page of matching ayahs.

Quran text and translations retain the source metadata supplied by the API; have qualified reviewers check the final public site and verify data-source licensing before deployment.
