# Roadmap & Deferred Features

Everything intentionally postponed for future iterations — kept in one place so you can pick up cleanly when moving to production with **Supabase**, an upgraded **AI Coach**, and **mobile apps**.

---

## 1. Cloud Database Migration (Supabase PostgreSQL)
- Port `storage/sql/01_schema.sql`–`04_views.sql` to PostgreSQL:
  - `INTEGER PRIMARY KEY AUTOINCREMENT` → `BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY`
  - `REAL` → `DOUBLE PRECISION`
  - `*_json TEXT CHECK (json_valid(...))` → `JSONB`
  - `strftime(...)` → `TIMESTAMPTZ NOT NULL DEFAULT now()`
  - `?` placeholders → `%s` (`psycopg` v3)
- Implement `PostgresGolfRepository(GolfRepository)` matching `storage/base.py` using `psycopg_pool.ConnectionPool` and Supabase's pooled `DATABASE_URL` (Supavisor).
- Wire `DB_BACKEND=postgres` in `storage/factory.py` (no changes needed in `api/`, `engine/`, or `frontend/`).
- Seed the 7 golf courses (`courses`, `tees`, `holes`, `hole_yardages`) from `SQLiteGolfRepository().export_all()`.
- Enable **Row-Level Security (RLS)** on player tables (`players`, `rounds`, `round_scores`, `round_analyses`, `player_clubs`, `handicap_history`) with no anonymous public policies.

---

## 2. Profile Picture Storage (Object Storage Instead of DB Base64)
- **Current state:** Google profile picture URL is saved by default (`~100 bytes`). Custom uploads are resized client-side to `256×256` JPEG (`~15–25 KB`) and temporarily stored as a base64 `data:image/jpeg;base64,...` string in `players.avatar_url`.
- **Planned upgrade:** Move custom uploads out of the SQL table into **Supabase Storage** (or Cloudflare R2 / AWS S3):
  - Create a public **`avatars`** bucket.
  - Upload to `avatars/<player_id>.jpg` with `upsert: true` (overwrites old image automatically — no orphaned files).
  - Save only the public **HTTPS CDN URL** in `players.avatar_url` (zero DB schema change required).

---

## 3. AI Coach Model Upgrade & Memory
- **Current state:** Uses Hugging Face Serverless Router (`Qwen/Qwen2.5-72B-Instruct`) with deterministic fallback in `engine/llm.py`.
- **Planned upgrades:**
  - Switch primary LLM to **Gemini 2.5 Flash** or **OpenAI `gpt-4o-mini`** with strict native JSON schema output (faster ~1–2s debriefs and higher Pydantic reliability).
  - Run deterministic Python quality checks before invoking the LLM critic loop (`ReviewDetailed`) to cut latency and token costs by ~50–65%.
  - Add per-user daily quotas (e.g., analyses/day & chat turns/day) to protect API budgets.
  - **Persistent chat history:** Store coach conversations in a `round_chat_messages` table so chats persist across refreshes and devices.
  - **Cross-round memory:** Include the player's last 5 rounds (`vw_round_scorecards` + `vw_course_hole_difficulty`) in prompts so the coach catches multi-round trends.
  - **Streaming & voice:** Add SSE streaming for instant coach replies and optional voice input on mobile.

---

## 4. Auth & Account Enhancements
- **Google OAuth Consent Screen rename:** In Google Cloud Console → **APIs & Services → OAuth consent screen → Branding**, update App Name from `TRICITY GOLF` to `Golf Intelligence`.
- **Sign in with Apple (for iOS App Store):** Required alongside Google Sign-In if publishing to the Apple App Store (simplest when adopting **Supabase Auth**).
- **Local Email/Password & Forgot Password (optional):** Previously deferred in favor of Google Sign-In only. If re-added later:
  - Strong password policy (`8+` chars, upper, lower, digit, symbol, anti-pattern check) + salted `scrypt` hashing.
  - DB-backed login lockout (`5` failed attempts → `15` min lock).
  - SHA-256 hashed single-use expiring OTP codes sent via SMTP (`password_reset_tokens` table) + `token_version` revocation on reset.

---

## 5. Mobile App & Production Polish
- **Native iOS / Android packaging:** Wrap `frontend/` with **Capacitor**, inject `window.__GOLF_API_URL__`, and deploy to App Store / Play Store.
- **Offline scorecard queue:** Queue hole updates locally in `localStorage` / IndexedDB when golfers lose cellular signal on the course, and sync once reconnected.
- **Scorecard photo OCR:** Finish implementing `POST /api/v1/rounds/extract-scorecard` (currently a stub in `api/routes/rounds.py`).
- **Trim `storage/sql/05_seed_data.sql`:** Keep only course catalog inserts (`courses`, `tees`, `holes`, `hole_yardages`) so rebuilding from SQL scripts matches the clean production `storage/golf.db` state.
- **Production security & deploy checklist** (see also [DEPLOYMENT.md](DEPLOYMENT.md)):
  - Set a strong `AUTH_SECRET_KEY` and restrict `CORS_ORIGINS` to your production domains.
  - Add production frontend origin to Google Cloud Console **Authorized JavaScript origins**.
  - Set `window.__GOLF_API_URL__` if frontend and FastAPI are hosted on separate domains.
  - Verify `/api/v1/health` returns `200` (and `503` when DB is unreachable).
