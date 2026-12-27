"""Relational SQLite3 Database Driver for Golf Intelligence Engine.

Uses the normalized 3NF SQLite database at ``storage/golf.db`` defined by
``storage/sql/01_schema.sql`` through ``storage/sql/04_views.sql`` with
foreign-key enforcement, WAL journaling, triggers, and parameterized queries.
"""

from contextlib import contextmanager
from datetime import date
import json
import os
from pathlib import Path
import sqlite3
import threading
from typing import Any, Dict, Iterator, List, Optional, Tuple
from uuid import uuid4

from storage.base import GolfRepository

STORAGE_DIR = Path(__file__).resolve().parent
SQL_DIR = STORAGE_DIR / "sql"
DB_PATH = Path(os.getenv("SQLITE_DB_PATH") or (STORAGE_DIR / "golf.db"))

DEMO_AUTH_USER_ID = "00000000-0000-0000-0000-000000000001"
DEMO_USER_EMAIL = "demo@golfintelligence.app"

_INIT_LOCK = threading.RLock()
_VALID_OVERALL_RISK = {"Low", "Normal", "Medium", "High", "Critical"}
_VALID_SEVERITY = {"Low", "Medium", "High", "Critical"}
_VALID_PRIORITY_AREAS = {
    "Driving",
    "Approach",
    "Short Game",
    "Putting",
    "Course Management",
    "Scoring",
}
_VALID_REVIEW_RESULTS = {"PASS", "REVISE", "FAIL"}
_ROUND_STATUS_MAP = {
    "draft": "in_progress",
    "scheduled": "scheduled",
    "in_progress": "in_progress",
    "completed": "completed",
    "abandoned": "abandoned",
}
_ANALYSIS_STATUS_MAP = {
    "pending": "pending",
    "queued": "queued",
    "analyzing": "queued",
    "analyzed": "analyzed",
    "completed": "analyzed",
    "failed": "failed",
}


def _configure_connection(conn: sqlite3.Connection) -> sqlite3.Connection:
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def _migrate_auth_columns(conn: sqlite3.Connection) -> None:
    """Idempotently add multi-user & Google OAuth columns to an existing players table."""
    existing = {
        row[1] for row in conn.execute("PRAGMA table_info(players)").fetchall()
    }
    migrations = [
        ("username", "ALTER TABLE players ADD COLUMN username TEXT"),
        ("auth_provider", "ALTER TABLE players ADD COLUMN auth_provider TEXT NOT NULL DEFAULT 'google'"),
        ("google_sub", "ALTER TABLE players ADD COLUMN google_sub TEXT"),
        ("avatar_url", "ALTER TABLE players ADD COLUMN avatar_url TEXT"),
        ("phone", "ALTER TABLE players ADD COLUMN phone TEXT"),
        ("city", "ALTER TABLE players ADD COLUMN city TEXT"),
        ("bio", "ALTER TABLE players ADD COLUMN bio TEXT"),
        ("last_login_at", "ALTER TABLE players ADD COLUMN last_login_at TEXT"),
    ]
    changed = False
    for col, ddl in migrations:
        if col not in existing:
            conn.execute(ddl)
            changed = True

    conn.execute("DROP TABLE IF EXISTS password_reset_tokens")

    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_players_username_ci ON players(lower(username)) WHERE username IS NOT NULL"
    )
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_players_google_sub_idx ON players(google_sub) WHERE google_sub IS NOT NULL"
    )
    if changed:
        conn.commit()


def init_db(db_path: Path = DB_PATH) -> None:
    """Ensure the SQLite relational database exists and has the 3NF schema."""
    with _INIT_LOCK:
        if db_path.exists() and db_path.stat().st_size > 0:
            conn = sqlite3.connect(str(db_path))
            try:
                has_tables = conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='courses'"
                ).fetchone()
                if has_tables:
                    _migrate_auth_columns(conn)
                    return
            finally:
                conn.close()

        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(db_path))
        try:
            _configure_connection(conn)
            for sql_file in (
                "01_schema.sql",
                "02_indexes.sql",
                "03_triggers.sql",
                "04_views.sql",
                "05_seed_data.sql",
            ):
                script_path = SQL_DIR / sql_file
                if script_path.exists():
                    conn.executescript(script_path.read_text(encoding="utf-8"))
            _migrate_auth_columns(conn)
            conn.commit()
        finally:
            conn.close()


@contextmanager
def get_connection(db_path: Path = DB_PATH) -> Iterator[sqlite3.Connection]:
    """Yield a configured SQLite connection with automatic commit/rollback."""
    init_db(db_path)
    conn = sqlite3.connect(str(db_path), timeout=10.0)
    _configure_connection(conn)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ── Internal Row Formatters ────────────────────────────────────────────

def _safe_json_loads(raw: Optional[str]) -> Any:
    if not raw:
        return None
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return None


def _safe_json_dumps(value: Any) -> Optional[str]:
    if value is None:
        return None
    return json.dumps(value, default=str)


def _format_location(city: Optional[str], region: Optional[str], country: Optional[str]) -> str:
    parts = [p for p in (city, region, country) if p]
    return ", ".join(parts)


def _format_course_row(row: sqlite3.Row) -> Dict[str, Any]:
    return {
        "id": row["course_id"],
        "course_id": row["course_id"],
        "slug": row["course_slug"],
        "course_slug": row["course_slug"],
        "name": row["course_name"],
        "course_name": row["course_name"],
        "location": _format_location(row["city"], row["region"], row["country"]),
        "city": row["city"],
        "region": row["region"],
        "country": row["country"],
        "established_year": row["established_year"],
        "total_holes": row["hole_count"],
        "hole_count": row["hole_count"],
        "total_par": row["course_par"],
        "course_par": row["course_par"],
        "description": row["description"],
    }


def _format_tee_row(row: sqlite3.Row) -> Dict[str, Any]:
    return {
        "id": row["tee_id"],
        "tee_id": row["tee_id"],
        "course_id": row["course_id"],
        "name": row["tee_name"],
        "tee_name": row["tee_name"],
        "label": row["tee_label"],
        "tee_label": row["tee_label"],
        "color": row["color_hex"],
        "color_hex": row["color_hex"],
        "course_rating": row["course_rating"],
        "slope_rating": row["slope_rating"],
        "total_yardage": row["total_yardage"],
    }


def _format_analysis_row(row: sqlite3.Row) -> Dict[str, Any]:
    return {
        "id": row["analysis_id"],
        "analysis_id": row["analysis_id"],
        "round_id": row["round_id"],
        "status": row["analysis_job_status"],
        "overall_risk": row["overall_risk"],
        "priority_area": row["priority_area"],
        "severity": row["severity"],
        "review_result": row["review_result"],
        "fairway_pct": row["fairway_pct"],
        "avg_putts_per_hole": row["avg_putts_per_hole"],
        "three_putt_count": row["three_putt_count"],
        "driving_analysis": _safe_json_loads(row["driving_analysis_json"]),
        "putting_analysis": _safe_json_loads(row["putting_analysis_json"]),
        "scoring_analysis": _safe_json_loads(row["scoring_analysis_json"]),
        "risk_analysis": _safe_json_loads(row["risk_analysis_json"]),
        "detailed_analysis": _safe_json_loads(row["detailed_analysis_json"]),
        "recommendation": _safe_json_loads(row["recommendation_json"]),
        "recommendation_review": _safe_json_loads(row["recommendation_review_json"]),
        "overall_analysis": _safe_json_loads(row["overall_analysis_json"]),
    }


def _format_score_row(row: sqlite3.Row) -> Dict[str, Any]:
    keys = row.keys()
    return {
        "id": row["score_id"],
        "score_id": row["score_id"],
        "round_id": row["round_id"],
        "hole_id": row["hole_id"],
        "hole_number": row["hole_number"],
        "par": row["par"] if "par" in keys else 4,
        "stroke_index": row["stroke_index"] if "stroke_index" in keys else row["hole_number"],
        "yardage": row["yardage"] if "yardage" in keys else None,
        "strokes": row["strokes"],
        "putts": row["putts"],
        "chips": row["chips"],
        "gir": bool(row["gir"]),
        "fairway_hit": None if row["fairway_hit"] is None else bool(row["fairway_hit"]),
        "penalty_strokes": row["penalty_strokes"],
        "lost_balls": row["lost_balls"],
        "water_hazard": bool(row["water_hazard"]),
        "out_of_bounds": bool(row["out_of_bounds"]),
    }


def _format_round_row(row: sqlite3.Row, analysis_row: Optional[sqlite3.Row] = None) -> Dict[str, Any]:
    keys = row.keys()
    total_strokes = row["gross_strokes"] if "gross_strokes" in keys else None
    total_putts = row["total_putts"] if "total_putts" in keys else None
    gross_to_par = row["gross_to_par"] if "gross_to_par" in keys else None
    if gross_to_par is not None:
        score_diff = f"+{gross_to_par}" if gross_to_par > 0 else ("E" if gross_to_par == 0 else str(gross_to_par))
    else:
        score_diff = None

    analysis_list = [_format_analysis_row(analysis_row)] if analysis_row is not None else []
    course_name = row["course_name"] if "course_name" in keys else None
    course_par = row["course_par"] if "course_par" in keys else None
    total_par = row["total_par"] if "total_par" in keys and row["total_par"] is not None else course_par

    return {
        "id": row["round_id"],
        "round_id": row["round_id"],
        "user_id": row["auth_user_id"] or str(row["player_id"]),
        "player_id": row["player_id"],
        "course_id": row["course_id"],
        "tee_id": row["tee_id"],
        "tee_key": row["tee_name"],
        "tee_label": row["tee_label"],
        "played_at": row["played_at"],
        "holes_played_type": row["holes_played_type"],
        "notes": row["notes"] or "",
        "status": row["round_status"],
        "round_status": row["round_status"],
        "analysis_status": row["analysis_status"],
        "courses": {"name": course_name, "total_par": total_par} if course_name else None,
        "total_strokes": total_strokes,
        "total_putts": total_putts,
        "score_diff": score_diff,
        "round_analyses": analysis_list,
    }


def _normalize_overall_risk(risk_analysis: Any) -> Optional[str]:
    if not isinstance(risk_analysis, dict):
        return None
    raw = str(risk_analysis.get("overall_risk") or "").strip().title()
    if raw in _VALID_OVERALL_RISK:
        return raw
    if "high" in raw.lower():
        return "High"
    if "critical" in raw.lower():
        return "Critical"
    if "medium" in raw.lower():
        return "Medium"
    if "low" in raw.lower():
        return "Low"
    if "normal" in raw.lower():
        return "Normal"
    return None


def _normalize_priority_area(raw: Any) -> Optional[str]:
    if not raw:
        return None
    text = str(raw).strip()
    if text in _VALID_PRIORITY_AREAS:
        return text
    lower = text.lower()
    if "driv" in lower or "tee" in lower or "fairway" in lower:
        return "Driving"
    if "putt" in lower:
        return "Putting"
    if "approach" in lower or "iron" in lower or "gir" in lower:
        return "Approach"
    if "short" in lower or "chip" in lower or "wedge" in lower or "bunker" in lower:
        return "Short Game"
    if "manage" in lower or "penalt" in lower or "hazard" in lower:
        return "Course Management"
    if "scor" in lower or "bogey" in lower:
        return "Scoring"
    return None


def _normalize_severity(raw: Any) -> Optional[str]:
    if not raw:
        return None
    text = str(raw).strip().title()
    return text if text in _VALID_SEVERITY else None


def _normalize_review_result(review_detailed: Any) -> Optional[str]:
    if not isinstance(review_detailed, dict):
        return None
    raw = str(review_detailed.get("result") or "").strip().upper()
    if raw in _VALID_REVIEW_RESULTS:
        return raw
    if raw.startswith("PASS"):
        return "PASS"
    if raw.startswith("FAIL"):
        return "FAIL"
    if raw.startswith("REVISE"):
        return "REVISE"
    return None


def _format_player_row(row: sqlite3.Row, include_secret: bool = False) -> Dict[str, Any]:
    keys = row.keys()
    data: Dict[str, Any] = {
        "id": row["auth_user_id"] or str(row["player_id"]),
        "player_id": row["player_id"],
        "auth_user_id": row["auth_user_id"],
        "username": row["username"] if "username" in keys else None,
        "email": row["email"],
        "full_name": row["full_name"],
        "handicap_index": row["handicap_index"],
        "auth_provider": row["auth_provider"] if "auth_provider" in keys else "local",
        "google_sub": row["google_sub"] if "google_sub" in keys else None,
        "avatar_url": row["avatar_url"] if "avatar_url" in keys else None,
        "phone": row["phone"] if "phone" in keys else None,
        "city": row["city"] if "city" in keys else None,
        "bio": row["bio"] if "bio" in keys else None,
        "home_course_id": row["home_course_id"] if "home_course_id" in keys else None,
        "dominant_hand": row["dominant_hand"] if "dominant_hand" in keys else "right",
        "member_since": row["member_since"] if "member_since" in keys else None,
        "last_login_at": row["last_login_at"] if "last_login_at" in keys else None,
    }
    return data


def _resolve_player_id(conn: sqlite3.Connection, user_identifier: Any = None) -> int:
    if user_identifier is not None:
        ident = str(user_identifier).strip()
        row = conn.execute(
            "SELECT player_id FROM players WHERE auth_user_id = ? LIMIT 1",
            (ident,),
        ).fetchone()
        if row:
            return row["player_id"]
        if ident.isdigit():
            row = conn.execute(
                "SELECT player_id FROM players WHERE player_id = ? LIMIT 1",
                (int(ident),),
            ).fetchone()
            if row:
                return row["player_id"]
        raise ValueError(f"Authenticated player not found for identifier '{ident}'.")

    row = conn.execute(
        "SELECT player_id FROM players WHERE auth_user_id = ? OR email = ? ORDER BY player_id LIMIT 1",
        (DEMO_AUTH_USER_ID, DEMO_USER_EMAIL),
    ).fetchone()
    if row:
        return row["player_id"]

    row = conn.execute("SELECT player_id FROM players ORDER BY player_id LIMIT 1").fetchone()
    if not row:
        raise ValueError("No players exist in the SQLite database.")
    return row["player_id"]


def _resolve_course_id(conn: sqlite3.Connection, course_ref: Any) -> int:
    if isinstance(course_ref, int):
        row = conn.execute("SELECT course_id FROM courses WHERE course_id = ?", (course_ref,)).fetchone()
        if row:
            return row["course_id"]
    elif isinstance(course_ref, str) and course_ref.strip():
        ref = course_ref.strip()
        if ref.isdigit():
            row = conn.execute("SELECT course_id FROM courses WHERE course_id = ?", (int(ref),)).fetchone()
            if row:
                return row["course_id"]
        row = conn.execute(
            "SELECT course_id FROM courses WHERE course_slug = ? OR lower(course_name) LIKE ? LIMIT 1",
            (ref.lower(), f"%{ref.lower()}%"),
        ).fetchone()
        if row:
            return row["course_id"]

    row = conn.execute("SELECT course_id FROM courses ORDER BY course_id LIMIT 1").fetchone()
    if not row:
        raise ValueError("No courses exist in the SQLite database.")
    return row["course_id"]


def _resolve_tee_id(conn: sqlite3.Connection, course_id: int, tee_key: Optional[str] = None) -> int:
    if tee_key and str(tee_key).strip():
        key = str(tee_key).strip().lower()
        row = conn.execute(
            """
            SELECT tee_id FROM tees
             WHERE course_id = ?
               AND (lower(tee_name) = ? OR lower(tee_label) LIKE ?)
             ORDER BY tee_id
             LIMIT 1
            """,
            (course_id, key, f"%{key}%"),
        ).fetchone()
        if row:
            return row["tee_id"]

    row = conn.execute(
        """
        SELECT tee_id FROM tees
         WHERE course_id = ?
         ORDER BY CASE lower(tee_name) WHEN 'white' THEN 0 WHEN 'gold' THEN 1 WHEN 'member' THEN 2 ELSE 3 END,
                  tee_id
         LIMIT 1
        """,
        (course_id,),
    ).fetchone()
    if not row:
        raise ValueError(f"No tees found for course_id={course_id}.")
    return row["tee_id"]


# ── Public Repository Functions ────────────────────────────────────────

def get_player_by_identifier(identifier: str) -> Optional[Dict[str, Any]]:
    """Lookup a player by email or username (case-insensitive) including password_hash."""
    ident = (identifier or "").strip().lower()
    if not ident:
        return None
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT * FROM players
             WHERE lower(email) = ? OR (username IS NOT NULL AND lower(username) = ?)
             LIMIT 1
            """,
            (ident, ident),
        ).fetchone()
        return _format_player_row(row, include_secret=True) if row else None


def get_player_by_google_sub(google_sub: str) -> Optional[Dict[str, Any]]:
    """Lookup a player by Google OAuth ``sub`` claim."""
    sub = (google_sub or "").strip()
    if not sub:
        return None
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM players WHERE google_sub = ? LIMIT 1",
            (sub,),
        ).fetchone()
        return _format_player_row(row) if row else None


def get_player_by_auth_id(auth_user_id: str) -> Optional[Dict[str, Any]]:
    """Lookup a player by ``auth_user_id`` UUID (or integer ``player_id``)."""
    ident = str(auth_user_id or "").strip()
    if not ident:
        return None
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM players WHERE auth_user_id = ? LIMIT 1",
            (ident,),
        ).fetchone()
        if not row and ident.isdigit():
            row = conn.execute(
                "SELECT * FROM players WHERE player_id = ? LIMIT 1",
                (int(ident),),
            ).fetchone()
        return _format_player_row(row) if row else None


def create_player(
    email: str,
    full_name: str,
    username: Optional[str] = None,
    password_hash: Optional[str] = None,
    auth_provider: str = "local",
    google_sub: Optional[str] = None,
    avatar_url: Optional[str] = None,
) -> Dict[str, Any]:
    """Create a new golfer profile with a unique ``auth_user_id`` UUID."""
    clean_email = email.strip().lower()
    clean_name = full_name.strip()
    clean_username = username.strip().lower() if username and username.strip() else None
    provider = auth_provider if auth_provider in ("local", "google", "supabase") else "local"
    auth_uid = str(uuid4())

    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO players (
                auth_user_id, username, email, auth_provider,
                google_sub, avatar_url, full_name, last_login_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
            """,
            (
                auth_uid,
                clean_username,
                clean_email,
                provider,
                google_sub,
                avatar_url,
                clean_name,
            ),
        )
        row = conn.execute("SELECT * FROM players WHERE player_id = ?", (cur.lastrowid,)).fetchone()
        return _format_player_row(row)


def update_player_auth(
    player_id: int,
    auth_provider: Optional[str] = None,
    google_sub: Optional[str] = None,
    avatar_url: Optional[str] = None,
    last_login_at: Optional[str] = None,
    full_name: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Update auth/login metadata on an existing player record."""
    updates: List[str] = []
    params: List[Any] = []
    if auth_provider is not None and auth_provider in ("local", "google", "supabase"):
        updates.append("auth_provider = ?")
        params.append(auth_provider)
    if google_sub is not None:
        updates.append("google_sub = ?")
        params.append(google_sub)
    if avatar_url is not None:
        updates.append("avatar_url = ?")
        params.append(avatar_url)
    if full_name is not None and full_name.strip():
        updates.append("full_name = ?")
        params.append(full_name.strip())
    if last_login_at == "now":
        updates.append("last_login_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')")
    elif last_login_at is not None:
        updates.append("last_login_at = ?")
        params.append(last_login_at)

    if not updates:
        return get_player_by_auth_id(str(player_id))

    params.append(player_id)
    with get_connection() as conn:
        conn.execute(
            f"UPDATE players SET {', '.join(updates)} WHERE player_id = ?",
            params,
        )
        row = conn.execute("SELECT * FROM players WHERE player_id = ?", (player_id,)).fetchone()
        return _format_player_row(row) if row else None


def update_player_profile(player_id: int, fields: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Update editable profile details for a golfer."""
    allowed = {
        "full_name",
        "username",
        "handicap_index",
        "home_course_id",
        "dominant_hand",
        "phone",
        "city",
        "bio",
    }
    updates: List[str] = []
    params: List[Any] = []
    for key, val in fields.items():
        if key not in allowed:
            continue
        updates.append(f"{key} = ?")
        params.append(val)

    if not updates:
        return get_player_by_auth_id(str(player_id))

    params.append(player_id)
    with get_connection() as conn:
        conn.execute(
            f"UPDATE players SET {', '.join(updates)} WHERE player_id = ?",
            params,
        )
        row = conn.execute("SELECT * FROM players WHERE player_id = ?", (player_id,)).fetchone()
        return _format_player_row(row) if row else None


def get_player_summary_stats(player_id: int) -> Dict[str, Any]:
    """Compute lightweight career metrics for the player profile page."""
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT
                COUNT(DISTINCT r.round_id) AS total_rounds,
                COUNT(DISTINCT CASE WHEN sc.holes_recorded IN (9, 18) THEN r.round_id END) AS scored_rounds,
                MIN(CASE WHEN sc.holes_recorded = 18 THEN sc.gross_strokes END) AS best_18,
                ROUND(AVG(CASE WHEN sc.holes_recorded = 18 THEN sc.gross_strokes END), 1) AS avg_18,
                COALESCE(SUM(sc.birdies), 0) AS total_birdies,
                ROUND(AVG(sc.avg_putts_per_hole), 2) AS avg_putts_per_hole
              FROM rounds r
              LEFT JOIN vw_round_scorecards sc ON sc.round_id = r.round_id
             WHERE r.player_id = ?
            """,
            (player_id,),
        ).fetchone()
        return {
            "total_rounds": int(row["total_rounds"] or 0),
            "scored_rounds": int(row["scored_rounds"] or 0),
            "best_18": row["best_18"],
            "avg_18": row["avg_18"],
            "total_birdies": int(row["total_birdies"] or 0),
            "avg_putts_per_hole": row["avg_putts_per_hole"],
        }


def get_demo_player() -> Optional[Dict[str, Any]]:
    """Return the demo player record compatible with `/api/v1/rounds/demo-user`."""
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT player_id, auth_user_id, email, full_name, handicap_index
              FROM players
             WHERE email = ? OR auth_user_id = ?
             ORDER BY player_id
             LIMIT 1
            """,
            (DEMO_USER_EMAIL, DEMO_AUTH_USER_ID),
        ).fetchone()
        if not row:
            return None
        return {
            "id": row["auth_user_id"] or str(row["player_id"]),
            "player_id": row["player_id"],
            "email": row["email"],
            "full_name": row["full_name"],
            "handicap_index": row["handicap_index"],
        }


def list_courses() -> List[Dict[str, Any]]:
    """Return all courses ordered by course_id."""
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM courses ORDER BY course_id").fetchall()
        return [_format_course_row(r) for r in rows]


def get_course_details(course_id: int) -> Optional[Dict[str, Any]]:
    """Return course metadata, tees, holes, and per-tee yardages."""
    with get_connection() as conn:
        course_row = conn.execute(
            "SELECT * FROM courses WHERE course_id = ?",
            (course_id,),
        ).fetchone()
        if not course_row:
            return None

        course = _format_course_row(course_row)
        tee_rows = conn.execute(
            "SELECT * FROM tees WHERE course_id = ? ORDER BY total_yardage, tee_id",
            (course_id,),
        ).fetchall()
        course["tees"] = [_format_tee_row(t) for t in tee_rows]

        hole_rows = conn.execute(
            "SELECT * FROM holes WHERE course_id = ? ORDER BY hole_number",
            (course_id,),
        ).fetchall()
        yardage_rows = conn.execute(
            """
            SELECT hy.hole_id, hy.tee_id, hy.yardage
              FROM hole_yardages hy
              JOIN holes h ON h.hole_id = hy.hole_id
             WHERE h.course_id = ?
             ORDER BY hy.hole_id, hy.tee_id
            """,
            (course_id,),
        ).fetchall()

        yardages_by_hole: Dict[int, List[Dict[str, Any]]] = {}
        for y in yardage_rows:
            yardages_by_hole.setdefault(y["hole_id"], []).append(
                {
                    "course_hole_id": y["hole_id"],
                    "hole_id": y["hole_id"],
                    "tee_id": y["tee_id"],
                    "yardage": y["yardage"],
                }
            )

        course["holes"] = [
            {
                "id": h["hole_id"],
                "hole_id": h["hole_id"],
                "course_id": h["course_id"],
                "hole_number": h["hole_number"],
                "par": h["par"],
                "handicap": h["stroke_index"],
                "stroke_index": h["stroke_index"],
                "course_hole_tees": yardages_by_hole.get(h["hole_id"], []),
            }
            for h in hole_rows
        ]
        return course


def create_round(
    user_id: Any = None,
    course_id: Optional[int] = None,
    tee_key: Optional[str] = None,
    tee_label: Optional[str] = None,
    played_at: Optional[str] = None,
    notes: Optional[str] = None,
    status: str = "in_progress",
    holes_played_type: str = "18",
) -> Dict[str, Any]:
    """Insert a new round into SQLite and return the formatted round record."""
    with get_connection() as conn:
        player_id = _resolve_player_id(conn, user_id)
        resolved_course_id = _resolve_course_id(conn, course_id or 1)
        resolved_tee_id = _resolve_tee_id(conn, resolved_course_id, tee_key or tee_label)
        db_status = _ROUND_STATUS_MAP.get(str(status).lower(), "in_progress")
        play_date = str(played_at or date.today())
        h_type = holes_played_type if holes_played_type in ("front_9", "back_9", "18") else "18"

        cur = conn.execute(
            """
            INSERT INTO rounds (
                player_id, course_id, tee_id, played_at,
                holes_played_type, notes, round_status, analysis_status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'pending')
            """,
            (player_id, resolved_course_id, resolved_tee_id, play_date, h_type, notes or "", db_status),
        )
        new_round_id = cur.lastrowid

        row = conn.execute(
            """
            SELECT r.*, p.auth_user_id, c.course_name, c.course_par,
                   t.tee_name, t.tee_label
              FROM rounds r
              JOIN players p ON p.player_id = r.player_id
              JOIN courses c ON c.course_id = r.course_id
              JOIN tees    t ON t.tee_id = r.tee_id
             WHERE r.round_id = ?
            """,
            (new_round_id,),
        ).fetchone()
        return _format_round_row(row)


def _upsert_hole_score_in_tx(
    conn: sqlite3.Connection,
    round_id: int,
    hole_number: int,
    payload: Dict[str, Any],
) -> Dict[str, Any]:
    round_row = conn.execute(
        "SELECT course_id FROM rounds WHERE round_id = ?",
        (round_id,),
    ).fetchone()
    if not round_row:
        raise ValueError(f"Round {round_id} not found")

    hole_row = conn.execute(
        "SELECT hole_id, par FROM holes WHERE course_id = ? AND hole_number = ?",
        (round_row["course_id"], hole_number),
    ).fetchone()
    if not hole_row:
        raise ValueError(f"Hole {hole_number} not found for course_id={round_row['course_id']}")

    strokes = max(1, min(20, int(payload.get("strokes", hole_row["par"]))))
    putts = max(0, min(strokes, int(payload.get("putts", 2))))
    chips = max(0, min(10, int(payload.get("chips", 0))))
    penalty_strokes = max(0, min(strokes - 1, int(payload.get("penalty_strokes", 0))))
    lost_balls = max(0, min(10, int(payload.get("lost_balls", 0))))
    gir = 1 if payload.get("gir") else 0
    water_hazard = 1 if payload.get("water_hazard") else 0
    out_of_bounds = 1 if payload.get("out_of_bounds") else 0
    # Strict 3NF analytics convention: Par 3 fairways are NULL (N/A)
    if hole_row["par"] == 3:
        fairway_hit = None
    else:
        fw_val = payload.get("fairway_hit")
        fairway_hit = None if fw_val is None else (1 if fw_val else 0)

    conn.execute(
        """
        INSERT INTO round_scores (
            round_id, hole_id, strokes, putts, chips, gir, fairway_hit,
            penalty_strokes, lost_balls, water_hazard, out_of_bounds
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(round_id, hole_id) DO UPDATE SET
            strokes         = excluded.strokes,
            putts           = excluded.putts,
            chips           = excluded.chips,
            gir             = excluded.gir,
            fairway_hit     = excluded.fairway_hit,
            penalty_strokes = excluded.penalty_strokes,
            lost_balls      = excluded.lost_balls,
            water_hazard    = excluded.water_hazard,
            out_of_bounds   = excluded.out_of_bounds
        """,
        (
            round_id,
            hole_row["hole_id"],
            strokes,
            putts,
            chips,
            gir,
            fairway_hit,
            penalty_strokes,
            lost_balls,
            water_hazard,
            out_of_bounds,
        ),
    )

    return {"round_id": round_id, "hole_id": hole_row["hole_id"], "hole_number": hole_number}


def upsert_hole_score(round_id: int, hole_number: int, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Upsert a single hole score by `(round_id, hole_number)`."""
    with get_connection() as conn:
        result = _upsert_hole_score_in_tx(conn, round_id, hole_number, payload)
        # Keep holes_played_type aligned when logging 9 holes vs 18 holes
        hole_nums = [
            r["hole_number"]
            for r in conn.execute(
                """
                SELECT h.hole_number
                  FROM round_scores rs
                  JOIN holes h ON h.hole_id = rs.hole_id
                 WHERE rs.round_id = ?
                 ORDER BY h.hole_number
                """,
                (round_id,),
            ).fetchall()
        ]
        if hole_nums and max(hole_nums) <= 9:
            h_type = "front_9"
        elif hole_nums and min(hole_nums) >= 10:
            h_type = "back_9"
        else:
            h_type = "18"
        conn.execute(
            "UPDATE rounds SET holes_played_type = ? WHERE round_id = ?",
            (h_type, round_id),
        )
        return result


def complete_round(round_id: int) -> bool:
    """Mark a round as completed."""
    with get_connection() as conn:
        cur = conn.execute(
            "UPDATE rounds SET round_status = 'completed' WHERE round_id = ?",
            (round_id,),
        )
        return cur.rowcount > 0


def update_round_analysis_status(round_id: int, status: str) -> None:
    """Update `rounds.analysis_status` using schema-valid status values."""
    db_status = _ANALYSIS_STATUS_MAP.get(str(status).lower(), "pending")
    with get_connection() as conn:
        conn.execute(
            "UPDATE rounds SET analysis_status = ? WHERE round_id = ?",
            (db_status, round_id),
        )


def list_rounds(user_id: Any = None) -> List[Dict[str, Any]]:
    """List rounds with relational course, tee, scoring totals, and analysis."""
    with get_connection() as conn:
        params: Tuple[Any, ...] = ()
        where_clause = ""
        if user_id is not None:
            player_id = _resolve_player_id(conn, user_id)
            where_clause = "WHERE r.player_id = ?"
            params = (player_id,)

        rows = conn.execute(
            f"""
            SELECT r.round_id, r.player_id, p.auth_user_id, r.course_id, r.tee_id,
                   r.played_at, r.holes_played_type, r.notes,
                   r.round_status, r.analysis_status,
                   c.course_name, c.course_par,
                   t.tee_name, t.tee_label,
                   sc.total_par, sc.gross_strokes, sc.gross_to_par, sc.total_putts
              FROM rounds r
              JOIN players p ON p.player_id = r.player_id
              JOIN courses c ON c.course_id = r.course_id
              JOIN tees    t ON t.tee_id = r.tee_id
              LEFT JOIN vw_round_scorecards sc ON sc.round_id = r.round_id
              {where_clause}
             ORDER BY r.played_at DESC, r.round_id DESC
            """,
            params,
        ).fetchall()

        if not rows:
            return []

        round_ids = [r["round_id"] for r in rows]
        placeholders = ",".join("?" for _ in round_ids)
        analysis_rows = conn.execute(
            f"SELECT * FROM round_analyses WHERE round_id IN ({placeholders})",
            round_ids,
        ).fetchall()
        analyses_by_round = {a["round_id"]: a for a in analysis_rows}

        return [_format_round_row(r, analyses_by_round.get(r["round_id"])) for r in rows]


def get_round_details(round_id: int, user_id: Any = None) -> Optional[Dict[str, Any]]:
    """Fetch a single round with relational course info, hole scores, and analysis."""
    with get_connection() as conn:
        params: List[Any] = [round_id]
        user_filter = ""
        if user_id is not None:
            player_id = _resolve_player_id(conn, user_id)
            user_filter = "AND r.player_id = ?"
            params.append(player_id)

        row = conn.execute(
            f"""
            SELECT r.round_id, r.player_id, p.auth_user_id, r.course_id, r.tee_id,
                   r.played_at, r.holes_played_type, r.notes,
                   r.round_status, r.analysis_status,
                   c.course_name, c.course_par,
                   t.tee_name, t.tee_label,
                   sc.total_par, sc.gross_strokes, sc.gross_to_par, sc.total_putts
              FROM rounds r
              JOIN players p ON p.player_id = r.player_id
              JOIN courses c ON c.course_id = r.course_id
              JOIN tees    t ON t.tee_id = r.tee_id
              LEFT JOIN vw_round_scorecards sc ON sc.round_id = r.round_id
             WHERE r.round_id = ? {user_filter}
            """,
            params,
        ).fetchone()
        if not row:
            return None

        score_rows = conn.execute(
            """
            SELECT rs.*, h.hole_number, h.par, h.stroke_index, hy.yardage
              FROM round_scores rs
              JOIN holes h ON h.hole_id = rs.hole_id
              LEFT JOIN hole_yardages hy
                     ON hy.hole_id = h.hole_id AND hy.tee_id = ?
             WHERE rs.round_id = ?
             ORDER BY h.hole_number
            """,
            (row["tee_id"], round_id),
        ).fetchall()

        analysis_row = conn.execute(
            "SELECT * FROM round_analyses WHERE round_id = ?",
            (round_id,),
        ).fetchone()

        result = _format_round_row(row, analysis_row)
        result["scores"] = [_format_score_row(s) for s in score_rows]
        return result


def get_round_holes_for_engine(round_id: int) -> List[Dict[str, Any]]:
    """Return LangGraph-formatted hole dicts joined with real par & yardage."""
    with get_connection() as conn:
        round_row = conn.execute(
            "SELECT tee_id FROM rounds WHERE round_id = ?",
            (round_id,),
        ).fetchone()
        if not round_row:
            return []

        rows = conn.execute(
            """
            SELECT h.hole_number, h.par, hy.yardage,
                   rs.strokes, rs.putts, rs.gir, rs.fairway_hit,
                   rs.lost_balls, rs.penalty_strokes,
                   rs.water_hazard, rs.out_of_bounds, rs.chips
              FROM round_scores rs
              JOIN holes h ON h.hole_id = rs.hole_id
              LEFT JOIN hole_yardages hy
                     ON hy.hole_id = h.hole_id AND hy.tee_id = ?
             WHERE rs.round_id = ?
             ORDER BY h.hole_number
            """,
            (round_row["tee_id"], round_id),
        ).fetchall()

        holes: List[Dict[str, Any]] = []
        for r in rows:
            entry: Dict[str, Any] = {
                "hole_number": r["hole_number"],
                "par": r["par"],
                "strokes": r["strokes"],
                "putts": r["putts"],
                "gir": 1 if r["gir"] else 0,
                "fairway_hit": 1 if r["fairway_hit"] else 0,
                "lost_balls": r["lost_balls"],
                "three_putt": 1 if r["putts"] >= 3 else 0,
                "penalty_strokes": r["penalty_strokes"],
                "water_hazard": 1 if r["water_hazard"] else 0,
                "out_of_bounds": 1 if r["out_of_bounds"] else 0,
                "chips": r["chips"],
            }
            if r["yardage"] is not None:
                entry["yardage"] = r["yardage"]
            holes.append(entry)
        return holes


def get_benchmark_round_holes(round_id: int = 1) -> List[Dict[str, Any]]:
    """Load the default 18-hole benchmark scorecard from SQLite."""
    holes = get_round_holes_for_engine(round_id)
    if holes:
        return holes
    return [
        {
            "hole_number": i,
            "par": 4,
            "strokes": 4,
            "putts": 2,
            "gir": 1,
            "fairway_hit": 1,
            "lost_balls": 0,
            "three_putt": 0,
            "penalty_strokes": 0,
            "water_hazard": 0,
            "out_of_bounds": 0,
        }
        for i in range(1, 19)
    ]


def get_round_context(round_id: Optional[int] = None, course_id: Optional[int] = None) -> Tuple[str, str]:
    """Return ``(course_name, tee_label)`` for coaching prompt context."""
    with get_connection() as conn:
        if round_id:
            row = conn.execute(
                """
                SELECT c.course_name, t.tee_label, t.tee_name
                  FROM rounds r
                  JOIN courses c ON c.course_id = r.course_id
                  JOIN tees    t ON t.tee_id = r.tee_id
                 WHERE r.round_id = ?
                """,
                (round_id,),
            ).fetchone()
            if row:
                return row["course_name"], row["tee_label"] or row["tee_name"]
        if course_id:
            row = conn.execute(
                "SELECT course_name FROM courses WHERE course_id = ?",
                (course_id,),
            ).fetchone()
            if row:
                return row["course_name"], "Regular"
    return "Golf Course", "Regular"


def save_round_analysis(round_id: int, analysis: Dict[str, Any]) -> Dict[str, Any]:
    """Persist structured LangGraph analysis into `round_analyses`.

    Triggers `trg_round_analyses_sync_status_*` automatically set
    `rounds.analysis_status = 'analyzed'` when status is `'completed'`.
    """
    driving = analysis.get("driving_analysis") if isinstance(analysis.get("driving_analysis"), dict) else {}
    putting = analysis.get("putting_analysis") if isinstance(analysis.get("putting_analysis"), dict) else {}
    scoring = analysis.get("scoring_analysis")
    risk = analysis.get("risk_analysis")
    detailed = analysis.get("detailed_analysis") if isinstance(analysis.get("detailed_analysis"), dict) else None
    recommendation = detailed.get("recommendation") if detailed else analysis.get("recommendation")
    review = analysis.get("review_detailed") or analysis.get("recommendation_review")
    overall = analysis.get("overall_analysis")

    overall_risk = _normalize_overall_risk(risk)
    priority_raw = detailed.get("priority_area") if detailed else None
    priority_area = _normalize_priority_area(priority_raw)
    severity_raw = recommendation.get("severity") if isinstance(recommendation, dict) else None
    severity = _normalize_severity(severity_raw)
    review_result = _normalize_review_result(review)

    fairway_pct = driving.get("fairway_percentage")
    if fairway_pct is not None:
        fairway_pct = max(0.0, min(100.0, float(fairway_pct)))
    avg_putts = putting.get("average_putts_per_hole")
    if avg_putts is not None:
        avg_putts = max(0.0, float(avg_putts))
    three_putts = putting.get("three_putts")
    if three_putts is not None:
        three_putts = max(0, int(three_putts))

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO round_analyses (
                round_id, analysis_job_status, overall_risk, priority_area,
                severity, review_result, fairway_pct, avg_putts_per_hole,
                three_putt_count, driving_analysis_json, putting_analysis_json,
                scoring_analysis_json, risk_analysis_json, detailed_analysis_json,
                recommendation_json, recommendation_review_json, overall_analysis_json
            )
            VALUES (?, 'completed', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(round_id) DO UPDATE SET
                analysis_job_status        = 'completed',
                overall_risk               = excluded.overall_risk,
                priority_area              = excluded.priority_area,
                severity                   = excluded.severity,
                review_result              = excluded.review_result,
                fairway_pct                = excluded.fairway_pct,
                avg_putts_per_hole         = excluded.avg_putts_per_hole,
                three_putt_count           = excluded.three_putt_count,
                driving_analysis_json      = excluded.driving_analysis_json,
                putting_analysis_json      = excluded.putting_analysis_json,
                scoring_analysis_json      = excluded.scoring_analysis_json,
                risk_analysis_json         = excluded.risk_analysis_json,
                detailed_analysis_json     = excluded.detailed_analysis_json,
                recommendation_json        = excluded.recommendation_json,
                recommendation_review_json = excluded.recommendation_review_json,
                overall_analysis_json      = excluded.overall_analysis_json
            """,
            (
                round_id,
                overall_risk,
                priority_area,
                severity,
                review_result,
                fairway_pct,
                avg_putts,
                three_putts,
                _safe_json_dumps(analysis.get("driving_analysis")),
                _safe_json_dumps(analysis.get("putting_analysis")),
                _safe_json_dumps(scoring),
                _safe_json_dumps(risk),
                _safe_json_dumps(detailed),
                _safe_json_dumps(recommendation),
                _safe_json_dumps(review),
                _safe_json_dumps(overall),
            ),
        )
        row = conn.execute("SELECT * FROM round_analyses WHERE round_id = ?", (round_id,)).fetchone()
        return _format_analysis_row(row)


def save_complete_round(
    user_id: Any = None,
    course_id: Optional[int] = None,
    tee_key: Optional[str] = None,
    tee_label: Optional[str] = None,
    played_at: Optional[str] = None,
    notes: Optional[str] = None,
    scores: Optional[List[Dict[str, Any]]] = None,
) -> int:
    """Create a round and upsert all hole scores inside one atomic transaction."""
    score_list = scores or []
    hole_numbers = [int(s["hole_number"]) for s in score_list if s.get("hole_number")]
    if hole_numbers and max(hole_numbers) <= 9:
        holes_played_type = "front_9"
    elif hole_numbers and min(hole_numbers) >= 10:
        holes_played_type = "back_9"
    else:
        holes_played_type = "18"
    round_status = "completed" if len(hole_numbers) >= 9 else "in_progress"

    with get_connection() as conn:
        player_id = _resolve_player_id(conn, user_id)
        resolved_course_id = _resolve_course_id(conn, course_id or 1)
        resolved_tee_id = _resolve_tee_id(conn, resolved_course_id, tee_key or tee_label)
        cur = conn.execute(
            """
            INSERT INTO rounds (
                player_id, course_id, tee_id, played_at,
                holes_played_type, notes, round_status, analysis_status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'pending')
            """,
            (
                player_id,
                resolved_course_id,
                resolved_tee_id,
                str(played_at or date.today()),
                holes_played_type,
                notes or "",
                round_status,
            ),
        )
        round_id = cur.lastrowid

        for s in score_list:
            h_no = s.get("hole_number")
            if h_no:
                _upsert_hole_score_in_tx(conn, round_id, int(h_no), s)

        return round_id


def save_round_to_db(
    metadata: Dict[str, Any],
    holes: List[Dict[str, Any]],
    analysis: Optional[Dict[str, Any]] = None,
) -> Optional[int]:
    """High-level helper persisting a complete round and optional analysis."""
    course_ref = metadata.get("course_id") or metadata.get("slug") or "cgc"
    round_id = save_complete_round(
        user_id=metadata.get("user_id") or DEMO_AUTH_USER_ID,
        course_id=course_ref,
        tee_key=metadata.get("tee") or metadata.get("tee_key") or "White",
        tee_label=metadata.get("tee_label"),
        played_at=str(metadata.get("date") or metadata.get("played_at") or date.today()),
        notes=metadata.get("notes") or "",
        scores=holes,
    )
    if analysis:
        save_round_analysis(round_id, analysis)
    return round_id


def delete_round(round_id: int) -> bool:
    """Delete a round (cascades to `round_scores` and `round_analyses`)."""
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM rounds WHERE round_id = ?", (round_id,))
        return cur.rowcount > 0


# Dependency-safe export order matching 3NF foreign keys (for Postgres / Supabase / MongoDB migration)
_EXPORT_TABLES = (
    "courses",
    "tees",
    "holes",
    "hole_yardages",
    "players",
    "rounds",
    "round_scores",
    "round_analyses",
)


class SQLiteGolfRepository(GolfRepository):
    """Concrete ``GolfRepository`` backed by local 3NF SQLite (``storage/golf.db``)."""

    backend_name = "sqlite"

    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = Path(db_path) if db_path else DB_PATH
        init_db(self.db_path)

    def health_check(self) -> Dict[str, Any]:
        with get_connection(self.db_path) as conn:
            integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
            fk_issues = conn.execute("PRAGMA foreign_key_check").fetchall()
            course_count = conn.execute("SELECT COUNT(*) FROM courses").fetchone()[0]
            round_count = conn.execute("SELECT COUNT(*) FROM rounds").fetchone()[0]
        return {
            "backend": self.backend_name,
            "ok": integrity == "ok" and len(fk_issues) == 0,
            "db_path": str(self.db_path),
            "courses": course_count,
            "rounds": round_count,
        }

    def update_player_profile(self, player_id: int, fields: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        return update_player_profile(player_id, fields)

    def get_player_summary_stats(self, player_id: int) -> Dict[str, Any]:
        return get_player_summary_stats(player_id)

    def get_demo_player(self) -> Optional[Dict[str, Any]]:
        return get_demo_player()

    def get_player_by_identifier(self, identifier: str) -> Optional[Dict[str, Any]]:
        return get_player_by_identifier(identifier)

    def get_player_by_google_sub(self, google_sub: str) -> Optional[Dict[str, Any]]:
        return get_player_by_google_sub(google_sub)

    def get_player_by_auth_id(self, auth_user_id: str) -> Optional[Dict[str, Any]]:
        return get_player_by_auth_id(auth_user_id)

    def create_player(
        self,
        email: str,
        full_name: str,
        username: Optional[str] = None,
        password_hash: Optional[str] = None,
        auth_provider: str = "local",
        google_sub: Optional[str] = None,
        avatar_url: Optional[str] = None,
    ) -> Dict[str, Any]:
        return create_player(
            email=email,
            full_name=full_name,
            username=username,
            password_hash=password_hash,
            auth_provider=auth_provider,
            google_sub=google_sub,
            avatar_url=avatar_url,
        )

    def update_player_auth(
        self,
        player_id: int,
        auth_provider: Optional[str] = None,
        google_sub: Optional[str] = None,
        avatar_url: Optional[str] = None,
        last_login_at: Optional[str] = None,
        full_name: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        return update_player_auth(
            player_id=player_id,
            auth_provider=auth_provider,
            google_sub=google_sub,
            avatar_url=avatar_url,
            last_login_at=last_login_at,
            full_name=full_name,
        )

    def list_courses(self) -> List[Dict[str, Any]]:
        return list_courses()

    def get_course_details(self, course_id: int) -> Optional[Dict[str, Any]]:
        return get_course_details(course_id)

    def create_round(
        self,
        user_id: Any = None,
        course_id: Optional[int] = None,
        tee_key: Optional[str] = None,
        tee_label: Optional[str] = None,
        played_at: Optional[str] = None,
        notes: Optional[str] = None,
        status: str = "in_progress",
        holes_played_type: str = "18",
    ) -> Dict[str, Any]:
        return create_round(
            user_id=user_id,
            course_id=course_id,
            tee_key=tee_key,
            tee_label=tee_label,
            played_at=played_at,
            notes=notes,
            status=status,
            holes_played_type=holes_played_type,
        )

    def upsert_hole_score(
        self,
        round_id: int,
        hole_number: int,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        return upsert_hole_score(round_id, hole_number, payload)

    def complete_round(self, round_id: int) -> bool:
        return complete_round(round_id)

    def update_round_analysis_status(self, round_id: int, status: str) -> None:
        update_round_analysis_status(round_id, status)

    def list_rounds(self, user_id: Any = None) -> List[Dict[str, Any]]:
        return list_rounds(user_id=user_id)

    def get_round_details(
        self,
        round_id: int,
        user_id: Any = None,
    ) -> Optional[Dict[str, Any]]:
        return get_round_details(round_id, user_id=user_id)

    def get_round_holes_for_engine(self, round_id: int) -> List[Dict[str, Any]]:
        return get_round_holes_for_engine(round_id)

    def get_benchmark_round_holes(self, round_id: int = 1) -> List[Dict[str, Any]]:
        return get_benchmark_round_holes(round_id=round_id)

    def get_round_context(
        self,
        round_id: Optional[int] = None,
        course_id: Optional[int] = None,
    ) -> Tuple[str, str]:
        return get_round_context(round_id=round_id, course_id=course_id)

    def save_round_analysis(self, round_id: int, analysis: Dict[str, Any]) -> Dict[str, Any]:
        return save_round_analysis(round_id, analysis)

    def save_complete_round(
        self,
        user_id: Any = None,
        course_id: Optional[int] = None,
        tee_key: Optional[str] = None,
        tee_label: Optional[str] = None,
        played_at: Optional[str] = None,
        notes: Optional[str] = None,
        scores: Optional[List[Dict[str, Any]]] = None,
    ) -> int:
        return save_complete_round(
            user_id=user_id,
            course_id=course_id,
            tee_key=tee_key,
            tee_label=tee_label,
            played_at=played_at,
            notes=notes,
            scores=scores,
        )

    def delete_round(self, round_id: int) -> bool:
        return delete_round(round_id)

    def export_all(self) -> Dict[str, List[Dict[str, Any]]]:
        """Dump all 13 tables in FK-safe order for migration to cloud databases."""
        payload: Dict[str, List[Dict[str, Any]]] = {}
        with get_connection(self.db_path) as conn:
            for table in _EXPORT_TABLES:
                rows = conn.execute(f"SELECT * FROM {table}").fetchall()
                payload[table] = [dict(r) for r in rows]
        return payload
