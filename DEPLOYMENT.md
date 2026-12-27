# Deployment Guide (Website + Mobile App + Supabase)

This project is structured to deploy cleanly to any cloud host, connect to **Supabase PostgreSQL**, and run as a **PWA / mobile app** on iOS and Android.

---

## 1. Environment Variables (Backend)

Configure these on your host (Railway, Render, Fly.io, Google Cloud Run, etc.) using `.env.example`:

| Variable | Required | Purpose |
| --- | --- | --- |
| `AUTH_SECRET_KEY` | Yes | Random 32-byte hex secret signing Bearer session tokens |
| `GOOGLE_CLIENT_ID` | Yes | Google OAuth 2.0 Web Client ID |
| `CORS_ORIGINS` | Prod | Comma-separated allowed frontend URLs (e.g. `https://golf.example.com`) |
| `DB_BACKEND` | Yes | `sqlite` locally; switch to `postgres` once your Supabase adapter is wired |
| `DATABASE_URL` | Supabase | Supabase Postgres connection string (Settings → Database → Connection string) |
| `HF_TOKEN` / `HF_MODEL_ID` | Optional | Enables live Hugging Face LLM caddie analysis |
| `PORT` | Auto | Provided automatically by hosting platforms (defaults to `8000`) |

---

## 2. Deploy Backend (FastAPI + Docker)

Build and run with the included `Dockerfile` (or `Procfile`):

```bash
docker build -t golf-intelligence-api .
docker run -p 8000:8000 --env-file .env golf-intelligence-api
```

Verify health endpoint returns HTTP `200`:
```text
GET https://your-api-domain.com/api/v1/health
```
*(Automatically returns HTTP `503` if the database is unreachable, triggering the app's full-screen `Service Unavailable` gate.)*

---

## 3. Deploy Frontend (Website + iPhone PWA)

Deploy the `frontend/` folder to **Vercel**, **Netlify**, **Cloudflare Pages**, or **Nginx**:

1. If the API is hosted on a **different domain** from the frontend, inject your API base URL before loading `js/app.js` in `frontend/index.html`:
   ```html
   <script>window.__GOLF_API_URL__ = "https://your-api-domain.com/api/v1";</script>
   ```
   *(If both share one domain via reverse proxy at `/api/v1`, `frontend/js/config.js` handles it automatically.)*
2. Add your production frontend URL (e.g. `https://golf.example.com`) to:
   - **Backend env:** `CORS_ORIGINS`
   - **Google Cloud Console:** OAuth Client → **Authorized JavaScript origins**
3. **iPhone / Android Install:** `frontend/manifest.json` and Apple web-app meta tags are already configured, so users can tap **Share → Add to Home Screen** in Safari for a full-screen app experience.
4. **Native App Store / Play Store (optional):** Wrap `frontend/` with **Capacitor** (`npx cap init`, copy `frontend/` as `webDir`, set `window.__GOLF_API_URL__`) and ship to iOS/Android with zero backend changes.

---

## 4. Connect Supabase PostgreSQL (Next Step)

1. Create a Supabase project and run `storage/sql/01_schema.sql` through `04_views.sql` (adapt SQLite `AUTOINCREMENT` → `GENERATED ALWAYS AS IDENTITY`, `*_json TEXT` → `JSONB`).
2. Export your local data in FK-safe order:
   ```python
   from storage.sqlite_store import SQLiteGolfRepository
   snapshot = SQLiteGolfRepository().export_all()
   ```
3. Implement `GolfRepository` (defined in `storage/base.py`) using `psycopg` + `DATABASE_URL` and return it from `storage/factory.py` when `DB_BACKEND=postgres`.
4. Zero changes are needed in `api/`, `engine/`, or `frontend/`.
