# ⛳ Golf Intelligence Engine

AI-powered Golf Analytics and Personalized Caddie Engine built with **LangGraph**, **LangChain**, **FastAPI**, and a **normalized 3NF SQLite relational database**.

---

## 📂 Project Structure

```text
Golf Engine/
├── engine/                         # Core LangGraph AI Analysis Engine
│   ├── workflow.py                 # Compiled LangGraph state machine & checkpointer
│   ├── state.py                    # TypedDict workflow state definition
│   ├── schemas.py                  # Pydantic & TypedDict data models
│   ├── llm.py                      # Hugging Face Serverless & offline caddie LLM
│   ├── nodes/                      # Graph execution nodes
│   │   ├── load_round.py           # Loads scorecard from state or SQLite database
│   │   ├── validate.py             # Validates 9/18-hole scorecard integrity
│   │   ├── driving.py              # Fairways hit %, penalties, hazards
│   │   ├── putting.py              # Total putts, average putts, 3-putt rate
│   │   ├── scoring.py              # Score to par, birdies, pars, bogeys, doubles+
│   │   ├── risk.py                 # Evaluates driving, putting, and scoring risk
│   │   ├── detailed_analysis.py    # High-risk deep dive + reflection review loop
│   │   └── overall_analysis.py     # Normal-risk round summary & strengths
│   └── routing/
│       └── risk_routing.py         # Conditional edges (validate, risk, reflection)
│
├── api/                            # FastAPI REST Backend
│   ├── server.py                   # FastAPI entrypoint (CORS, health, routes)
│   ├── auth.py                     # Auth & current user dependency (demo fallback)
│   └── routes/
│       ├── courses.py              # GET /api/v1/courses, /api/v1/courses/{id}
│       └── rounds.py               # Rounds CRUD, hole entry, analyze, coach chat
│
├── storage/                        # Clean Repository Layer (default: SQLite 3NF)
│   ├── base.py                     # Abstract GolfRepository contract (Supabase/Postgres-ready)
│   ├── factory.py                  # DB_BACKEND selector (defaults to sqlite)
│   ├── sqlite_store.py             # SQLiteGolfRepository + export_all() helper
│   ├── golf.db                     # Local SQLite 3 database (13 tables, 6 views, 24 triggers)
│   └── sql/                        # Normalized 3NF schema, indexes, triggers, views, seed
│
├── run_cli.py                      # Run the LangGraph analysis pipeline from CLI
├── requirements.txt                # Python dependencies
├── .env                            # Optional HF_TOKEN & HF_MODEL_ID
└── README.md
```

---

## 🚀 Quick Start

1. **Activate virtual environment**:
   ```powershell
   .\venv\Scripts\Activate.ps1
   ```

2. **Run the LangGraph CLI pipeline**:
   ```powershell
   python run_cli.py
   ```

3. **Start the FastAPI REST server**:
   ```powershell
   uvicorn api.server:app --reload
   ```
   Open interactive API docs at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

---

## 🔗 Key REST Endpoints

- `GET /api/v1/health` — API & database health check (`503` when DB is unavailable)
- `GET /api/v1/auth/config` / `POST /api/v1/auth/google` — Google Sign-In authentication
- `GET /api/v1/auth/me` / `PUT /api/v1/auth/profile` — Player profile, career stats, home course & contact
- `GET /api/v1/courses` — List all golf courses from `storage/golf.db`
- `GET /api/v1/courses/{course_id}` — Course details with tees, holes, and yardages
- `GET /api/v1/rounds` — List authenticated player's rounds (strictly isolated)
- `GET /api/v1/rounds/{round_id}` — Single round with hole scores and analysis
- `POST /api/v1/rounds` — Create a new round
- `PUT /api/v1/rounds/{round_id}/holes/{hole_number}` — Upsert a hole score
- `POST /api/v1/rounds/{round_id}/analyze` — Run LangGraph analysis and persist results
- `POST /api/v1/rounds/{round_id}/chat` — Interactive PGA Coach debrief chat

See [DEPLOYMENT.md](DEPLOYMENT.md) for production website, PWA/mobile app, and Supabase migration steps, and [ROADMAP.md](ROADMAP.md) for deferred features.
