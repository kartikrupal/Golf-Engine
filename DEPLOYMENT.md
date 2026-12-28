# Production Deployment Guide

Current live stack:
- **Database:** Supabase PostgreSQL (`golf-intelligence`, `ap-south-1`, 8 core 3NF tables)
- **Backend:** Render Docker Web Service (`https://golf-engine-a2wv.onrender.com`)
- **Frontend:** Netlify static site (`https://golf.kartikrupal.com`)
- **Keep-Alive:** UptimeRobot pinging `/api/v1/live` every 12 minutes

---

## 1. Database (Supabase PostgreSQL)

1. Run [storage/sql/supabase_schema.sql](storage/sql/supabase_schema.sql) in the Supabase SQL Editor (idempotent DDL: 8 tables, indexes, triggers, `vw_round_scorecards` view, RLS enabled on all tables).
2. Seed course catalog data (`courses`, `tees`, `holes`, `hole_yardages`) once.
3. Copy the **Shared Pooler** connection string (**port `6543`**, percent-encode special characters in password, append `?sslmode=require`).

> `storage/postgres_store.py` sets `prepare_threshold=None` so `psycopg` v3 works cleanly behind Supabase's Supavisor transaction pooler.

---

## 2. Backend (Render Docker)

1. Create a **Web Service** on Render connected to `kartikrupal/Golf-Engine` (`main` branch).
2. Runtime: **Docker** (uses [Dockerfile](Dockerfile), non-root `appuser`).
3. Health Check Path: `/api/v1/health`
4. Required **Environment Variables**:

| Variable | Value / Notes |
| --- | --- |
| `ENVIRONMENT` | `production` |
| `DB_BACKEND` | `postgres` |
| `DATABASE_URL` | Supabase pooler URI with `?sslmode=require` |
| `AUTH_SECRET_KEY` | Random 32+ char secret (`python -c "import secrets; print(secrets.token_hex(32))"`) |
| `GOOGLE_CLIENT_ID` | Google OAuth 2.0 Web Client ID |
| `CORS_ORIGINS` | `https://golf.kartikrupal.com` *(origin only, no trailing slash)* |
| `HF_TOKEN` | *(Optional)* Hugging Face token (`hf_...`) for live AI coach |
| `HF_MODEL_ID` | *(Optional)* e.g. `Qwen/Qwen2.5-72B-Instruct` |

5. Prevent free-tier spin-down: add a free **UptimeRobot** HTTP monitor pinging `https://golf-engine-a2wv.onrender.com/api/v1/live` every **12 minutes** *(use `/live`, not `/health`, to avoid waking Supabase unnecessarily)*.

---

## 3. Frontend (Netlify + Custom Subdomain)

1. Import `kartikrupal/Golf-Engine` (`main`) in Netlify:
   - **Base directory:** *(empty)*
   - **Build command:** *(empty)*
   - **Publish directory:** `frontend`
2. Add custom subdomain `golf.kartikrupal.com` under **Domain management**.
3. Add a DNS `CNAME` record: `golf` → `<your-site>.netlify.app`.
4. Production API URL is wired in `frontend/index.html` (only when hostname is not `localhost` / `127.0.0.1`).
5. *(Paid Netlify teams)* Hide the badge under **Project configuration → General → Powered by Netlify badge → Configure**.

---

## 4. Google Cloud Console

In **APIs & Services → Credentials → OAuth 2.0 Web Client**:
- Add **`https://golf.kartikrupal.com`** to **Authorized JavaScript origins**.
- Under **OAuth consent screen / Branding**, verify the public app name is set to **Golf Intelligence**.

---

## 5. Verification Checklist

- `GET https://golf-engine-a2wv.onrender.com/api/v1/live` → `200 {"status":"alive"}`
- `GET https://golf-engine-a2wv.onrender.com/api/v1/health` → `200 {"status":"healthy",...}`
- `GET https://golf-engine-a2wv.onrender.com/api/v1/courses` → `200` (`7` courses)
- Open `https://golf.kartikrupal.com` → Google Sign-In → start a round → save holes → refresh → confirm persistence.
