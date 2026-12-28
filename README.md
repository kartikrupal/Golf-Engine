# ⛳ Golf Intelligence Engine

Production full-stack Golf Analytics & AI Caddie platform built with **LangGraph**, **FastAPI**, **Supabase PostgreSQL**, and a mobile-first **Apple Liquid Glass PWA** frontend.

- **Live App:** https://golf.kartikrupal.com *(Netlify)*
- **Live API:** https://golf-engine-a2wv.onrender.com *(Render Docker + UptimeRobot keep-alive)*
- **Database:** Supabase PostgreSQL *(8 core 3NF tables, RLS enabled)*

---

## 🏗️ System Architecture

```text
┌─────────────────────────────┐
│  Frontend (Netlify PWA)     │  HTML / CSS / Vanilla ES Modules
│  https://golf.kartikrupal.com│  Apple Liquid Glass UI + auto-save drafts
└──────────────┬──────────────┘
               │ HTTPS + Bearer JWT (Google Sign-In)
               ▼
┌─────────────────────────────┐
│  Backend (Render Docker)    │  FastAPI + Uvicorn (non-root container)
│  golf-engine-a2wv.onrender  │  /api/v1/live  /api/v1/health
└──────┬───────────────┬──────┘
       │               │
       ▼               ▼
┌──────────────┐ ┌───────────────────────────┐
│  Supabase    │ │  LangGraph AI Engine      │
│  PostgreSQL  │ │  Driving → Putting →      │
│  (8 tables)  │ │  Scoring → Risk Routing → │
│  RLS locked  │ │  Deep Dive / Summary +    │
└──────────────┘ │  PGA Coach Chat           │
                 └───────────────────────────┘
```

### LangGraph Analysis Flow (`engine/workflow.py`)
1. `load_round` → loads hole scores + real course par/yardage from DB.
2. `validate_round` → checks 9-hole (Front 9 or Back 9) or 18-hole scorecard integrity.
3. Parallel metric nodes: `driving_analysis`, `putting_analysis`, `scoring_analysis`.
4. `risk_assessment` → classifies round as **Normal** or **High Risk**.
5. Conditional routing (`engine/routing/risk_routing.py`):
   - **Normal Risk** → `overall_analysis` (strengths & tuning plan).
   - **High Risk** → `detailed_analysis` with reflection review loop (`PASS / REVISE`).
6. Interactive **PGA Coach Chat** (`POST /api/v1/rounds/{id}/chat`) grounded in that specific round's scorecard.

---

## 📂 Project Structure & File Guide

```text
Golf Engine/
├── frontend/                       # Mobile-first iOS PWA (deployed on Netlify)
│   ├── index.html                  # App shell, Google Sign-In, views, modals
│   ├── manifest.json               # PWA install metadata (Add to Home Screen)
│   ├── css/
│   │   └── styles.css              # Apple Liquid Glass theme, mobile & desktop layout
│   └── js/
│       ├── config.js               # Resolves API base URL (localhost vs production)
│       ├── apiClient.js            # Fetch wrapper, Bearer token, 503 gate handler
│       ├── components.js           # Reusable UI renderers (course carousel, pills, rounds)
│       └── app.js                  # State management, auto-save drafts, swipe decks, chat
│
├── api/                            # FastAPI REST Backend (deployed on Render)
│   ├── server.py                   # App factory, CORS, /api/v1/live & /api/v1/health
│   ├── auth.py                     # Google ID token verification & Bearer JWT auth
│   └── routes/
│       ├── auth.py                 # Google Sign-In, /me, profile edit, username check
│       ├── courses.py              # Course catalog, tees, holes & yardages
│       └── rounds.py               # Round CRUD, hole upsert, analyze (409 lock), chat
│
├── engine/                         # LangGraph AI Analysis Pipeline
│   ├── workflow.py                 # Compiled StateGraph + checkpointer (WAL SQLite)
│   ├── state.py                    # TypedDict shared graph state
│   ├── schemas.py                  # Pydantic structured output schemas
│   ├── llm.py                      # Hugging Face Inference Router + offline coach fallback
│   ├── routing/
│   │   └── risk_routing.py         # Conditional edges (validate, risk, reflection)
│   └── nodes/
│       ├── load_round.py           # Hydrates round state from repository
│       ├── validate.py             # Validates 9H (Front/Back) or 18H scorecards
│       ├── driving.py              # FIR %, penalties, hazards, lost balls
│       ├── putting.py              # Total putts, avg putts/hole, 3-putt rate
│       ├── scoring.py              # Gross/to-par, birdies, pars, bogeys, doubles+
│       ├── risk.py                 # Driving / putting / scoring risk classification
│       ├── detailed_analysis.py    # High-risk root-cause dive + review loop
│       └── overall_analysis.py     # Normal-risk summary & strengths
│
├── storage/                        # Repository Pattern (DB-agnostic)
│   ├── base.py                     # Abstract GolfRepository interface
│   ├── factory.py                  # DB_BACKEND selector (postgres / supabase / sqlite)
│   ├── postgres_store.py           # Production Supabase/Postgres repo (psycopg v3 pool)
│   ├── sqlite_store.py             # Local SQLite repo for offline tests
│   ├── migrate_to_supabase.py      # One-shot SQLite → Supabase migration helper
│   └── sql/
│       └── supabase_schema.sql     # Canonical 8-table PostgreSQL DDL + RLS + view
│
├── tests/
│   └── test_readiness.py           # Isolation, Par-3 NULL, 409 lock, health, validation
├── Dockerfile                      # Non-root Python 3.11 production container
├── Procfile                        # Process entrypoint fallback
├── requirements.txt                # Pinned Python dependencies
├── run_cli.py                      # Run LangGraph analysis from terminal
├── DEPLOYMENT.md                   # Exact production deploy guide
└── ROADMAP.md                      # AI Coach & future feature roadmap
```

---

## 🗄️ Database Schema (8 Core 3NF Tables)

Canonical DDL lives in [storage/sql/supabase_schema.sql](storage/sql/supabase_schema.sql).

| Table | Purpose |
| --- | --- |
| `courses` | Golf courses (`7` seeded real-world courses) |
| `tees` | Tee boxes, course rating, slope rating, total yardage |
| `holes` | Hole number (`1–18`), par, stroke index |
| `hole_yardages` | Per-hole yardage per tee (`PK: hole_id, tee_id`) |
| `players` | Google Sign-In profile, `@username`, handicap, home course, bio |
| `rounds` | Round header (`18`, `front_9`, `back_9`), status, analysis status |
| `round_scores` | Hole scores (`Par 3 fairway_hit = NULL`, strokes/putts/penalties checks) |
| `round_analyses` | Structured LangGraph JSONB analysis + synced status trigger |

**Security:** Row-Level Security (RLS) is enabled on all 8 tables with no public `anon` policies. `vw_round_scorecards` uses `WITH (security_invoker = true)`. All queries run server-side through FastAPI scoped by authenticated `user_id`.

---

## ✨ Key App Features

- **Google Sign-In Only** with instant session boot (no login-screen flash on reload).
- **18 Holes, Front 9 (1–9), and Back 9 (10–18)** round formats.
- **Dual-Layer Auto-Save** (`localStorage` draft + debounced DB sync + offline retry).
- **USGA / R&A Scorecard Notation** inside frosted glass hole pills (single/double black circles for birdie/eagle, single/double black squares for bogey/double+).
- **In-Progress Banner** on Home & Rounds pages so unfinished rounds stay front and center.
- **Double-Confirmation Delete** protecting rounds and analyses from accidental deletion.
- **Multi-Tenant Isolation & Concurrency** (`user_id`-namespaced LangGraph threads + per-round `409` lock).
- **Strict `503` Health Gate** hiding the UI cleanly whenever API/DB is down.

---

## 🚀 Local Development

```powershell
# 1. Activate virtual environment
.\venv\Scripts\Activate.ps1

# 2. Configure .env (never commit)
#    DB_BACKEND=postgres
#    DATABASE_URL=postgresql://postgres.<ref>:<url-encoded-pw>@aws-1-<region>.pooler.supabase.com:6543/postgres?sslmode=require
#    AUTH_SECRET_KEY=<32+ char hex secret>
#    GOOGLE_CLIENT_ID=<your-google-oauth-web-client-id>
#    HF_TOKEN=<optional hf_... token for live open-source LLM>
#    HF_MODEL_ID=Qwen/Qwen2.5-72B-Instruct

# 3. Start backend API (port 8000)
uvicorn api.server:app --host 127.0.0.1 --port 8000 --reload

# 4. Start frontend static server (port 5500, separate terminal)
python -m http.server 5500 --bind 127.0.0.1 --directory frontend
```

Run tests (against local SQLite):
```powershell
$env:DB_BACKEND="sqlite"
python -m unittest tests/test_readiness.py -v
```

---

## 🔗 REST API Reference

| Method & Path | Purpose |
| --- | --- |
| `GET /api/v1/live` | Lightweight liveness probe (used by UptimeRobot) |
| `GET /api/v1/health` | DB readiness probe (`503` if database unreachable) |
| `GET /api/v1/auth/config` | Returns Google Sign-In client config |
| `POST /api/v1/auth/google` | Verifies Google ID token, issues Bearer JWT |
| `GET /api/v1/auth/me` | Current golfer profile + career stats |
| `PUT /api/v1/auth/profile` | Edit profile (`@username`, handicap, home course, bio) |
| `GET /api/v1/courses` | List all courses |
| `GET /api/v1/courses/{id}` | Course details with tees, holes, and yardages |
| `GET /api/v1/rounds` | List authenticated user's rounds |
| `POST /api/v1/rounds` | Create draft round |
| `GET /api/v1/rounds/{id}` | Get round with hole scores and analysis |
| `PUT /api/v1/rounds/{id}/holes/{n}` | Upsert a single hole score |
| `POST /api/v1/rounds/{id}/analyze` | Run LangGraph AI debrief (per-round `409` lock) |
| `POST /api/v1/rounds/{id}/chat` | Ask the AI PGA Coach about the round |
| `DELETE /api/v1/rounds/{id}` | Delete a round and its scores/analysis |

See [DEPLOYMENT.md](DEPLOYMENT.md) for production deployment and [ROADMAP.md](ROADMAP.md) for the AI Coach upgrade plan.
