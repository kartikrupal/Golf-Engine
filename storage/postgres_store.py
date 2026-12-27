"""PostgreSQL / Supabase repository implementation using psycopg v3 + ConnectionPool.

Activate by setting in ``.env``:
    DB_BACKEND=postgres
    DATABASE_URL=postgresql://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:6543/postgres

Uses ``prepare_threshold=None`` so prepared statements are completely disabled
behind Supabase's Supavisor transaction pooler as well as direct PostgreSQL
connections.
"""

from contextlib import contextmanager
from datetime import date
import json
import os
from typing import Any, Dict, Iterator, List, Optional, Tuple
from uuid import uuid4

from storage.base import GolfRepository

_VALID_OVERALL_RISK = {"Low", "Normal", "Medium", "High", "Critical"}
_VALID_SEVERITY = {"Low", "Medium", "High", "Critical"}
_VALID_PRIORITY_AREAS = {"Driving", "Approach", "Short Game", "Putting", "Course Management", "Scoring"}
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


def _iso_date(val: Any) -> Optional[str]:
    if val is None:
        return None
    return val.isoformat() if hasattr(val, "isoformat") else str(val)


def _safe_json_dumps(value: Any) -> Optional[str]:
    return None if value is None else json.dumps(value, default=str)


def _normalize_overall_risk(risk_analysis: Any) -> Optional[str]:
    if not isinstance(risk_analysis, dict):
        return None
    raw = str(risk_analysis.get("overall_risk") or "").strip().title()
    if raw in _VALID_OVERALL_RISK:
        return raw
    low = raw.lower()
    for key, val in (("high", "High"), ("critical", "Critical"), ("medium", "Medium"), ("low", "Low"), ("normal", "Normal")):
        if key in low:
            return val
    return None


def _normalize_priority_area(raw: Any) -> Optional[str]:
    if not raw:
        return None
    text = str(raw).strip()
    if text in _VALID_PRIORITY_AREAS:
        return text
    low = text.lower()
    if any(k in low for k in ("driv", "tee", "fairway")):
        return "Driving"
    if "putt" in low:
        return "Putting"
    if any(k in low for k in ("approach", "iron", "gir")):
        return "Approach"
    if any(k in low for k in ("short", "chip", "wedge", "bunker")):
        return "Short Game"
    if any(k in low for k in ("manage", "penalt", "hazard")):
        return "Course Management"
    if any(k in low for k in ("scor", "bogey")):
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
    for prefix in ("PASS", "FAIL", "REVISE"):
        if raw.startswith(prefix):
            return prefix
    return None


def _format_location(city: Optional[str], region: Optional[str], country: Optional[str]) -> str:
    return ", ".join(p for p in (city, region, country) if p)


def _format_course_row(row: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": int(row["course_id"]),
        "course_id": int(row["course_id"]),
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


def _format_tee_row(row: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": int(row["tee_id"]),
        "tee_id": int(row["tee_id"]),
        "course_id": int(row["course_id"]),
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


def _format_player_row(row: Dict[str, Any], include_secret: bool = False) -> Dict[str, Any]:
    data: Dict[str, Any] = {
        "id": row["auth_user_id"] or str(row["player_id"]),
        "player_id": int(row["player_id"]),
        "auth_user_id": row["auth_user_id"],
        "username": row.get("username"),
        "email": row["email"],
        "full_name": row["full_name"],
        "handicap_index": row.get("handicap_index"),
        "auth_provider": row.get("auth_provider") or "google",
        "google_sub": row.get("google_sub"),
        "avatar_url": row.get("avatar_url"),
        "phone": row.get("phone"),
        "city": row.get("city"),
        "bio": row.get("bio"),
        "home_course_id": int(row["home_course_id"]) if row.get("home_course_id") is not None else None,
        "dominant_hand": row.get("dominant_hand") or "right",
        "member_since": _iso_date(row.get("member_since")),
        "last_login_at": _iso_date(row.get("last_login_at")),
    }
    return data


def _format_analysis_row(row: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": int(row["analysis_id"]),
        "analysis_id": int(row["analysis_id"]),
        "round_id": int(row["round_id"]),
        "status": row["analysis_job_status"],
        "overall_risk": row["overall_risk"],
        "priority_area": row["priority_area"],
        "severity": row["severity"],
        "review_result": row["review_result"],
        "fairway_pct": row["fairway_pct"],
        "avg_putts_per_hole": row["avg_putts_per_hole"],
        "three_putt_count": row["three_putt_count"],
        "driving_analysis": row["driving_analysis_json"],
        "putting_analysis": row["putting_analysis_json"],
        "scoring_analysis": row["scoring_analysis_json"],
        "risk_analysis": row["risk_analysis_json"],
        "detailed_analysis": row["detailed_analysis_json"],
        "recommendation": row["recommendation_json"],
        "recommendation_review": row["recommendation_review_json"],
        "overall_analysis": row["overall_analysis_json"],
    }


def _format_score_row(row: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": int(row["score_id"]),
        "score_id": int(row["score_id"]),
        "round_id": int(row["round_id"]),
        "hole_id": int(row["hole_id"]),
        "hole_number": row["hole_number"],
        "par": row.get("par", 4),
        "stroke_index": row.get("stroke_index", row["hole_number"]),
        "yardage": row.get("yardage"),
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


def _format_round_row(row: Dict[str, Any], analysis_row: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    total_strokes = row.get("gross_strokes")
    total_putts = row.get("total_putts")
    gross_to_par = row.get("gross_to_par")
    score_diff = None
    if gross_to_par is not None:
        g = int(gross_to_par)
        score_diff = f"+{g}" if g > 0 else ("E" if g == 0 else str(g))

    course_name = row.get("course_name")
    total_par = row.get("total_par") if row.get("total_par") is not None else row.get("course_par")
    return {
        "id": int(row["round_id"]),
        "round_id": int(row["round_id"]),
        "user_id": row.get("auth_user_id") or str(row["player_id"]),
        "player_id": int(row["player_id"]),
        "course_id": int(row["course_id"]),
        "tee_id": int(row["tee_id"]),
        "tee_key": row.get("tee_name"),
        "tee_label": row.get("tee_label"),
        "played_at": _iso_date(row.get("played_at")),
        "holes_played_type": row.get("holes_played_type"),
        "notes": row.get("notes") or "",
        "status": row.get("round_status"),
        "round_status": row.get("round_status"),
        "analysis_status": row.get("analysis_status"),
        "courses": {"name": course_name, "total_par": int(total_par) if total_par is not None else None} if course_name else None,
        "total_strokes": int(total_strokes) if total_strokes is not None else None,
        "total_putts": int(total_putts) if total_putts is not None else None,
        "score_diff": score_diff,
        "round_analyses": [_format_analysis_row(analysis_row)] if analysis_row else [],
    }


class PostgresGolfRepository(GolfRepository):
    """Concrete ``GolfRepository`` backed by Supabase / PostgreSQL."""

    backend_name = "postgres"

    def __init__(self, dsn: Optional[str] = None):
        self.dsn = (dsn or os.getenv("DATABASE_URL") or "").strip()
        if not self.dsn:
            raise RuntimeError(
                "DATABASE_URL is required when DB_BACKEND=postgres (or supabase). "
                "Add your Supabase Postgres connection string to .env."
            )
        try:
            from psycopg.rows import dict_row
            from psycopg_pool import ConnectionPool
        except ImportError as exc:
            raise RuntimeError(
                "PostgreSQL drivers missing. Run: pip install \"psycopg[binary]\" psycopg_pool"
            ) from exc

        self._dict_row = dict_row
        self._pool = ConnectionPool(
            conninfo=self.dsn,
            min_size=1,
            max_size=int(os.getenv("DB_POOL_MAX_SIZE", "10")),
            kwargs={"row_factory": dict_row, "prepare_threshold": None},
            open=True,
        )

    @contextmanager
    def _conn(self) -> Iterator[Any]:
        with self._pool.connection() as conn:
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise

    def _resolve_player_id(self, conn: Any, user_identifier: Any = None) -> int:
        if user_identifier is not None:
            ident = str(user_identifier).strip()
            row = conn.execute(
                "SELECT player_id FROM players WHERE auth_user_id = %s LIMIT 1",
                (ident,),
            ).fetchone()
            if row:
                return int(row["player_id"])
            if ident.isdigit():
                row = conn.execute(
                    "SELECT player_id FROM players WHERE player_id = %s LIMIT 1",
                    (int(ident),),
                ).fetchone()
                if row:
                    return int(row["player_id"])
            raise ValueError(f"Authenticated player not found for identifier '{ident}'.")

        row = conn.execute("SELECT player_id FROM players ORDER BY player_id LIMIT 1").fetchone()
        if not row:
            raise ValueError("No players exist in the database.")
        return int(row["player_id"])

    def _resolve_course_id(self, conn: Any, course_ref: Any) -> int:
        if isinstance(course_ref, int) or (isinstance(course_ref, str) and course_ref.strip().isdigit()):
            row = conn.execute("SELECT course_id FROM courses WHERE course_id = %s", (int(course_ref),)).fetchone()
            if row:
                return int(row["course_id"])
        elif isinstance(course_ref, str) and course_ref.strip():
            ref = course_ref.strip().lower()
            row = conn.execute(
                "SELECT course_id FROM courses WHERE course_slug = %s OR lower(course_name) LIKE %s LIMIT 1",
                (ref, f"%{ref}%"),
            ).fetchone()
            if row:
                return int(row["course_id"])
        row = conn.execute("SELECT course_id FROM courses ORDER BY course_id LIMIT 1").fetchone()
        if not row:
            raise ValueError("No courses exist in the database.")
        return int(row["course_id"])

    def _resolve_tee_id(self, conn: Any, course_id: int, tee_key: Optional[str] = None) -> int:
        if tee_key and str(tee_key).strip():
            key = str(tee_key).strip().lower()
            row = conn.execute(
                """
                SELECT tee_id FROM tees
                 WHERE course_id = %s AND (lower(tee_name) = %s OR lower(tee_label) LIKE %s)
                 ORDER BY tee_id LIMIT 1
                """,
                (course_id, key, f"%{key}%"),
            ).fetchone()
            if row:
                return int(row["tee_id"])
        row = conn.execute(
            """
            SELECT tee_id FROM tees WHERE course_id = %s
             ORDER BY CASE lower(tee_name) WHEN 'white' THEN 0 WHEN 'gold' THEN 1 WHEN 'member' THEN 2 ELSE 3 END, tee_id
             LIMIT 1
            """,
            (course_id,),
        ).fetchone()
        if not row:
            raise ValueError(f"No tees found for course_id={course_id}.")
        return int(row["tee_id"])

    def health_check(self) -> Dict[str, Any]:
        with self._conn() as conn:
            conn.execute("SELECT 1").fetchone()
            courses = conn.execute("SELECT COUNT(*) AS cnt FROM courses").fetchone()["cnt"]
            rounds = conn.execute("SELECT COUNT(*) AS cnt FROM rounds").fetchone()["cnt"]
        return {"backend": self.backend_name, "ok": True, "courses": int(courses), "rounds": int(rounds)}

    def get_demo_player(self) -> Optional[Dict[str, Any]]:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM players ORDER BY player_id LIMIT 1").fetchone()
            return _format_player_row(row) if row else None

    def get_player_by_identifier(self, identifier: str) -> Optional[Dict[str, Any]]:
        ident = (identifier or "").strip().lower()
        if not ident:
            return None
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM players WHERE lower(email) = %s OR (username IS NOT NULL AND lower(username) = %s) LIMIT 1",
                (ident, ident),
            ).fetchone()
            return _format_player_row(row, include_secret=True) if row else None

    def get_player_by_google_sub(self, google_sub: str) -> Optional[Dict[str, Any]]:
        sub = (google_sub or "").strip()
        if not sub:
            return None
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM players WHERE google_sub = %s LIMIT 1", (sub,)).fetchone()
            return _format_player_row(row) if row else None

    def get_player_by_auth_id(self, auth_user_id: str) -> Optional[Dict[str, Any]]:
        ident = str(auth_user_id or "").strip()
        if not ident:
            return None
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM players WHERE auth_user_id = %s LIMIT 1", (ident,)).fetchone()
            if not row and ident.isdigit():
                row = conn.execute("SELECT * FROM players WHERE player_id = %s LIMIT 1", (int(ident),)).fetchone()
            return _format_player_row(row) if row else None

    def create_player(
        self,
        email: str,
        full_name: str,
        username: Optional[str] = None,
        password_hash: Optional[str] = None,
        auth_provider: str = "google",
        google_sub: Optional[str] = None,
        avatar_url: Optional[str] = None,
    ) -> Dict[str, Any]:
        auth_uid = str(uuid4())
        provider = auth_provider if auth_provider in ("local", "google", "supabase") else "google"
        clean_username = username.strip().lower() if username and username.strip() else None
        with self._conn() as conn:
            row = conn.execute(
                """
                INSERT INTO players (auth_user_id, username, email, auth_provider, google_sub, avatar_url, full_name, last_login_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, now())
                RETURNING *
                """,
                (auth_uid, clean_username, email.strip().lower(), provider, google_sub, avatar_url, full_name.strip()),
            ).fetchone()
            return _format_player_row(row)

    def update_player_auth(
        self,
        player_id: int,
        auth_provider: Optional[str] = None,
        google_sub: Optional[str] = None,
        avatar_url: Optional[str] = None,
        last_login_at: Optional[str] = None,
        full_name: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        updates: List[str] = []
        params: List[Any] = []
        if auth_provider in ("local", "google", "supabase"):
            updates.append("auth_provider = %s")
            params.append(auth_provider)
        if google_sub is not None:
            updates.append("google_sub = %s")
            params.append(google_sub)
        if avatar_url is not None:
            updates.append("avatar_url = %s")
            params.append(avatar_url)
        if full_name and full_name.strip():
            updates.append("full_name = %s")
            params.append(full_name.strip())
        if last_login_at == "now":
            updates.append("last_login_at = now()")
        elif last_login_at is not None:
            updates.append("last_login_at = %s")
            params.append(last_login_at)
        if not updates:
            return self.get_player_by_auth_id(str(player_id))
        params.append(player_id)
        with self._conn() as conn:
            row = conn.execute(f"UPDATE players SET {', '.join(updates)} WHERE player_id = %s RETURNING *", params).fetchone()
            return _format_player_row(row) if row else None

    def update_player_profile(self, player_id: int, fields: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        allowed = {"full_name", "username", "handicap_index", "home_course_id", "dominant_hand", "phone", "city", "bio", "avatar_url"}
        updates = [f"{k} = %s" for k in fields if k in allowed]
        params = [fields[k] for k in fields if k in allowed]
        if not updates:
            return self.get_player_by_auth_id(str(player_id))
        params.append(player_id)
        with self._conn() as conn:
            row = conn.execute(f"UPDATE players SET {', '.join(updates)} WHERE player_id = %s RETURNING *", params).fetchone()
            return _format_player_row(row) if row else None

    def get_player_summary_stats(self, player_id: int) -> Dict[str, Any]:
        with self._conn() as conn:
            row = conn.execute(
                """
                SELECT
                    COUNT(DISTINCT r.round_id) AS total_rounds,
                    COUNT(DISTINCT CASE WHEN sc.holes_recorded IN (9, 18) THEN r.round_id END) AS scored_rounds,
                    MIN(CASE WHEN sc.holes_recorded = 18 THEN sc.gross_strokes END) AS best_18,
                    ROUND(AVG(CASE WHEN sc.holes_recorded = 18 THEN sc.gross_strokes END)::numeric, 1)::double precision AS avg_18,
                    COALESCE(SUM(sc.birdies), 0) AS total_birdies,
                    ROUND(AVG(sc.avg_putts_per_hole)::numeric, 2)::double precision AS avg_putts_per_hole
                  FROM rounds r
                  LEFT JOIN vw_round_scorecards sc ON sc.round_id = r.round_id
                 WHERE r.player_id = %s
                """,
                (player_id,),
            ).fetchone()
            return {
                "total_rounds": int(row["total_rounds"] or 0),
                "scored_rounds": int(row["scored_rounds"] or 0),
                "best_18": int(row["best_18"]) if row["best_18"] is not None else None,
                "avg_18": row["avg_18"],
                "total_birdies": int(row["total_birdies"] or 0),
                "avg_putts_per_hole": row["avg_putts_per_hole"],
            }

    def list_courses(self) -> List[Dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM courses ORDER BY course_id").fetchall()
            return [_format_course_row(r) for r in rows]

    def get_course_details(self, course_id: int) -> Optional[Dict[str, Any]]:
        with self._conn() as conn:
            course_row = conn.execute("SELECT * FROM courses WHERE course_id = %s", (course_id,)).fetchone()
            if not course_row:
                return None
            course = _format_course_row(course_row)
            tee_rows = conn.execute("SELECT * FROM tees WHERE course_id = %s ORDER BY total_yardage, tee_id", (course_id,)).fetchall()
            course["tees"] = [_format_tee_row(t) for t in tee_rows]

            hole_rows = conn.execute("SELECT * FROM holes WHERE course_id = %s ORDER BY hole_number", (course_id,)).fetchall()
            yard_rows = conn.execute(
                """
                SELECT hy.hole_id, hy.tee_id, hy.yardage
                  FROM hole_yardages hy
                  JOIN holes h ON h.hole_id = hy.hole_id
                 WHERE h.course_id = %s
                 ORDER BY hy.hole_id, hy.tee_id
                """,
                (course_id,),
            ).fetchall()
            yards_by_hole: Dict[int, List[Dict[str, Any]]] = {}
            for y in yard_rows:
                yards_by_hole.setdefault(int(y["hole_id"]), []).append(
                    {"course_hole_id": int(y["hole_id"]), "hole_id": int(y["hole_id"]), "tee_id": int(y["tee_id"]), "yardage": y["yardage"]}
                )
            course["holes"] = [
                {
                    "id": int(h["hole_id"]),
                    "hole_id": int(h["hole_id"]),
                    "course_id": int(h["course_id"]),
                    "hole_number": h["hole_number"],
                    "par": h["par"],
                    "handicap": h["stroke_index"],
                    "stroke_index": h["stroke_index"],
                    "course_hole_tees": yards_by_hole.get(int(h["hole_id"]), []),
                }
                for h in hole_rows
            ]
            return course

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
        with self._conn() as conn:
            player_id = self._resolve_player_id(conn, user_id)
            cid = self._resolve_course_id(conn, course_id or 1)
            tid = self._resolve_tee_id(conn, cid, tee_key or tee_label)
            db_status = _ROUND_STATUS_MAP.get(str(status).lower(), "in_progress")
            h_type = holes_played_type if holes_played_type in ("front_9", "back_9", "18") else "18"
            row = conn.execute(
                """
                WITH inserted AS (
                    INSERT INTO rounds (player_id, course_id, tee_id, played_at, holes_played_type, notes, round_status, analysis_status)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, 'pending')
                    RETURNING *
                )
                SELECT r.*, p.auth_user_id, c.course_name, c.course_par, t.tee_name, t.tee_label
                  FROM inserted r
                  JOIN players p ON p.player_id = r.player_id
                  JOIN courses c ON c.course_id = r.course_id
                  JOIN tees    t ON t.tee_id = r.tee_id
                """,
                (player_id, cid, tid, str(played_at or date.today()), h_type, notes or "", db_status),
            ).fetchone()
            return _format_round_row(row)

    def _upsert_hole_score_in_tx(self, conn: Any, round_id: int, hole_number: int, payload: Dict[str, Any]) -> Dict[str, Any]:
        rr = conn.execute("SELECT course_id FROM rounds WHERE round_id = %s", (round_id,)).fetchone()
        if not rr:
            raise ValueError(f"Round {round_id} not found")
        hr = conn.execute("SELECT hole_id, par FROM holes WHERE course_id = %s AND hole_number = %s", (rr["course_id"], hole_number)).fetchone()
        if not hr:
            raise ValueError(f"Hole {hole_number} not found for course_id={rr['course_id']}")

        strokes = max(1, min(20, int(payload.get("strokes", hr["par"]))))
        putts = max(0, min(strokes, int(payload.get("putts", 2))))
        chips = max(0, min(10, int(payload.get("chips", 0))))
        penalties = max(0, min(strokes - 1, int(payload.get("penalty_strokes", 0))))
        lost_balls = max(0, min(10, int(payload.get("lost_balls", 0))))
        gir = 1 if payload.get("gir") else 0
        water = 1 if payload.get("water_hazard") else 0
        ob = 1 if payload.get("out_of_bounds") else 0
        if hr["par"] == 3:
            fw = None
        else:
            fw_val = payload.get("fairway_hit")
            fw = None if fw_val is None else (1 if fw_val else 0)

        conn.execute(
            """
            INSERT INTO round_scores (round_id, hole_id, strokes, putts, chips, gir, fairway_hit, penalty_strokes, lost_balls, water_hazard, out_of_bounds)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (round_id, hole_id) DO UPDATE SET
                strokes = EXCLUDED.strokes, putts = EXCLUDED.putts, chips = EXCLUDED.chips,
                gir = EXCLUDED.gir, fairway_hit = EXCLUDED.fairway_hit,
                penalty_strokes = EXCLUDED.penalty_strokes, lost_balls = EXCLUDED.lost_balls,
                water_hazard = EXCLUDED.water_hazard, out_of_bounds = EXCLUDED.out_of_bounds
            """,
            (round_id, hr["hole_id"], strokes, putts, chips, gir, fw, penalties, lost_balls, water, ob),
        )
        return {"round_id": round_id, "hole_id": int(hr["hole_id"]), "hole_number": hole_number}

    def upsert_hole_score(self, round_id: int, hole_number: int, payload: Dict[str, Any]) -> Dict[str, Any]:
        with self._conn() as conn:
            res = self._upsert_hole_score_in_tx(conn, round_id, hole_number, payload)
            nums = [
                r["hole_number"]
                for r in conn.execute(
                    "SELECT h.hole_number FROM round_scores rs JOIN holes h ON h.hole_id = rs.hole_id WHERE rs.round_id = %s ORDER BY h.hole_number",
                    (round_id,),
                ).fetchall()
            ]
            h_type = "front_9" if nums and max(nums) <= 9 else ("back_9" if nums and min(nums) >= 10 else "18")
            conn.execute("UPDATE rounds SET holes_played_type = %s WHERE round_id = %s", (h_type, round_id))
            return res

    def complete_round(self, round_id: int) -> bool:
        with self._conn() as conn:
            cur = conn.execute("UPDATE rounds SET round_status = 'completed' WHERE round_id = %s", (round_id,))
            return cur.rowcount > 0

    def update_round_analysis_status(self, round_id: int, status: str) -> None:
        db_status = _ANALYSIS_STATUS_MAP.get(str(status).lower(), "pending")
        with self._conn() as conn:
            conn.execute("UPDATE rounds SET analysis_status = %s WHERE round_id = %s", (db_status, round_id))

    def list_rounds(self, user_id: Any = None) -> List[Dict[str, Any]]:
        with self._conn() as conn:
            where = ""
            params: Tuple[Any, ...] = ()
            if user_id is not None:
                pid = self._resolve_player_id(conn, user_id)
                where = "WHERE r.player_id = %s"
                params = (pid,)
            rows = conn.execute(
                f"""
                SELECT r.round_id, r.player_id, p.auth_user_id, r.course_id, r.tee_id,
                       r.played_at, r.holes_played_type, r.notes, r.round_status, r.analysis_status,
                       c.course_name, c.course_par, t.tee_name, t.tee_label,
                       sc.total_par, sc.gross_strokes, sc.gross_to_par, sc.total_putts
                  FROM rounds r
                  JOIN players p ON p.player_id = r.player_id
                  JOIN courses c ON c.course_id = r.course_id
                  JOIN tees    t ON t.tee_id = r.tee_id
                  LEFT JOIN vw_round_scorecards sc ON sc.round_id = r.round_id
                  {where}
                 ORDER BY r.played_at DESC, r.round_id DESC
                """,
                params,
            ).fetchall()
            if not rows:
                return []
            ids = [int(r["round_id"]) for r in rows]
            arows = conn.execute("SELECT * FROM round_analyses WHERE round_id = ANY(%s)", (ids,)).fetchall()
            amap = {int(a["round_id"]): a for a in arows}
            return [_format_round_row(r, amap.get(int(r["round_id"]))) for r in rows]

    def get_round_details(self, round_id: int, user_id: Any = None) -> Optional[Dict[str, Any]]:
        with self._conn() as conn:
            params: List[Any] = [round_id]
            ufilter = ""
            if user_id is not None:
                params.append(self._resolve_player_id(conn, user_id))
                ufilter = "AND r.player_id = %s"
            row = conn.execute(
                f"""
                SELECT r.round_id, r.player_id, p.auth_user_id, r.course_id, r.tee_id,
                       r.played_at, r.holes_played_type, r.notes, r.round_status, r.analysis_status,
                       c.course_name, c.course_par, t.tee_name, t.tee_label,
                       sc.total_par, sc.gross_strokes, sc.gross_to_par, sc.total_putts
                  FROM rounds r
                  JOIN players p ON p.player_id = r.player_id
                  JOIN courses c ON c.course_id = r.course_id
                  JOIN tees    t ON t.tee_id = r.tee_id
                  LEFT JOIN vw_round_scorecards sc ON sc.round_id = r.round_id
                 WHERE r.round_id = %s {ufilter}
                """,
                params,
            ).fetchone()
            if not row:
                return None
            scores = conn.execute(
                """
                SELECT rs.*, h.hole_number, h.par, h.stroke_index, hy.yardage
                  FROM round_scores rs
                  JOIN holes h ON h.hole_id = rs.hole_id
                  LEFT JOIN hole_yardages hy ON hy.hole_id = h.hole_id AND hy.tee_id = %s
                 WHERE rs.round_id = %s
                 ORDER BY h.hole_number
                """,
                (row["tee_id"], round_id),
            ).fetchall()
            arow = conn.execute("SELECT * FROM round_analyses WHERE round_id = %s", (round_id,)).fetchone()
            out = _format_round_row(row, arow)
            out["scores"] = [_format_score_row(s) for s in scores]
            return out

    def get_round_holes_for_engine(self, round_id: int) -> List[Dict[str, Any]]:
        with self._conn() as conn:
            rr = conn.execute("SELECT tee_id FROM rounds WHERE round_id = %s", (round_id,)).fetchone()
            if not rr:
                return []
            rows = conn.execute(
                """
                SELECT h.hole_number, h.par, hy.yardage, rs.strokes, rs.putts, rs.gir,
                       rs.fairway_hit, rs.lost_balls, rs.penalty_strokes,
                       rs.water_hazard, rs.out_of_bounds, rs.chips
                  FROM round_scores rs
                  JOIN holes h ON h.hole_id = rs.hole_id
                  LEFT JOIN hole_yardages hy ON hy.hole_id = h.hole_id AND hy.tee_id = %s
                 WHERE rs.round_id = %s
                 ORDER BY h.hole_number
                """,
                (rr["tee_id"], round_id),
            ).fetchall()
            out: List[Dict[str, Any]] = []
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
                out.append(entry)
            return out

    def get_benchmark_round_holes(self, round_id: int = 1) -> List[Dict[str, Any]]:
        holes = self.get_round_holes_for_engine(round_id)
        return holes or [
            {"hole_number": i, "par": 4, "strokes": 4, "putts": 2, "gir": 1, "fairway_hit": 1, "lost_balls": 0, "three_putt": 0, "penalty_strokes": 0, "water_hazard": 0, "out_of_bounds": 0}
            for i in range(1, 19)
        ]

    def get_round_context(self, round_id: Optional[int] = None, course_id: Optional[int] = None) -> Tuple[str, str]:
        with self._conn() as conn:
            if round_id:
                row = conn.execute(
                    "SELECT c.course_name, t.tee_label, t.tee_name FROM rounds r JOIN courses c USING (course_id) JOIN tees t USING (tee_id) WHERE r.round_id = %s",
                    (round_id,),
                ).fetchone()
                if row:
                    return row["course_name"], row["tee_label"] or row["tee_name"]
            if course_id:
                row = conn.execute("SELECT course_name FROM courses WHERE course_id = %s", (course_id,)).fetchone()
                if row:
                    return row["course_name"], "Regular"
        return "Golf Course", "Regular"

    def save_round_analysis(self, round_id: int, analysis: Dict[str, Any]) -> Dict[str, Any]:
        drv = analysis.get("driving_analysis") if isinstance(analysis.get("driving_analysis"), dict) else {}
        put = analysis.get("putting_analysis") if isinstance(analysis.get("putting_analysis"), dict) else {}
        detailed = analysis.get("detailed_analysis") if isinstance(analysis.get("detailed_analysis"), dict) else None
        recommendation = detailed.get("recommendation") if detailed else analysis.get("recommendation")
        review = analysis.get("review_detailed") or analysis.get("recommendation_review")

        fw_pct = drv.get("fairway_percentage")
        fw_pct = max(0.0, min(100.0, float(fw_pct))) if fw_pct is not None else None
        avg_p = put.get("average_putts_per_hole")
        avg_p = max(0.0, float(avg_p)) if avg_p is not None else None
        tp = put.get("three_putts")
        tp = max(0, int(tp)) if tp is not None else None

        with self._conn() as conn:
            row = conn.execute(
                """
                INSERT INTO round_analyses (
                    round_id, analysis_job_status, overall_risk, priority_area, severity, review_result,
                    fairway_pct, avg_putts_per_hole, three_putt_count,
                    driving_analysis_json, putting_analysis_json, scoring_analysis_json,
                    risk_analysis_json, detailed_analysis_json, recommendation_json,
                    recommendation_review_json, overall_analysis_json
                )
                VALUES (%s, 'completed', %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s::jsonb, %s::jsonb, %s::jsonb, %s::jsonb, %s::jsonb)
                ON CONFLICT (round_id) DO UPDATE SET
                    analysis_job_status = 'completed',
                    overall_risk = EXCLUDED.overall_risk,
                    priority_area = EXCLUDED.priority_area,
                    severity = EXCLUDED.severity,
                    review_result = EXCLUDED.review_result,
                    fairway_pct = EXCLUDED.fairway_pct,
                    avg_putts_per_hole = EXCLUDED.avg_putts_per_hole,
                    three_putt_count = EXCLUDED.three_putt_count,
                    driving_analysis_json = EXCLUDED.driving_analysis_json,
                    putting_analysis_json = EXCLUDED.putting_analysis_json,
                    scoring_analysis_json = EXCLUDED.scoring_analysis_json,
                    risk_analysis_json = EXCLUDED.risk_analysis_json,
                    detailed_analysis_json = EXCLUDED.detailed_analysis_json,
                    recommendation_json = EXCLUDED.recommendation_json,
                    recommendation_review_json = EXCLUDED.recommendation_review_json,
                    overall_analysis_json = EXCLUDED.overall_analysis_json
                RETURNING *
                """,
                (
                    round_id,
                    _normalize_overall_risk(analysis.get("risk_analysis")),
                    _normalize_priority_area(detailed.get("priority_area") if detailed else None),
                    _normalize_severity(recommendation.get("severity") if isinstance(recommendation, dict) else None),
                    _normalize_review_result(review),
                    fw_pct,
                    avg_p,
                    tp,
                    _safe_json_dumps(analysis.get("driving_analysis")),
                    _safe_json_dumps(analysis.get("putting_analysis")),
                    _safe_json_dumps(analysis.get("scoring_analysis")),
                    _safe_json_dumps(analysis.get("risk_analysis")),
                    _safe_json_dumps(detailed),
                    _safe_json_dumps(recommendation),
                    _safe_json_dumps(review),
                    _safe_json_dumps(analysis.get("overall_analysis")),
                ),
            ).fetchone()
            return _format_analysis_row(row)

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
        score_list = scores or []
        nums = [int(s["hole_number"]) for s in score_list if s.get("hole_number")]
        h_type = "front_9" if nums and max(nums) <= 9 else ("back_9" if nums and min(nums) >= 10 else "18")
        r_status = "completed" if len(nums) >= 9 else "in_progress"
        with self._conn() as conn:
            pid = self._resolve_player_id(conn, user_id)
            cid = self._resolve_course_id(conn, course_id or 1)
            tid = self._resolve_tee_id(conn, cid, tee_key or tee_label)
            rid = int(
                conn.execute(
                    "INSERT INTO rounds (player_id, course_id, tee_id, played_at, holes_played_type, notes, round_status, analysis_status) VALUES (%s, %s, %s, %s, %s, %s, %s, 'pending') RETURNING round_id",
                    (pid, cid, tid, str(played_at or date.today()), h_type, notes or "", r_status),
                ).fetchone()["round_id"]
            )
            for s in score_list:
                if s.get("hole_number"):
                    self._upsert_hole_score_in_tx(conn, rid, int(s["hole_number"]), s)
            return rid

    def delete_round(self, round_id: int) -> bool:
        with self._conn() as conn:
            cur = conn.execute("DELETE FROM rounds WHERE round_id = %s", (round_id,))
            return cur.rowcount > 0

    def export_all(self) -> Dict[str, List[Dict[str, Any]]]:
        payload: Dict[str, List[Dict[str, Any]]] = {}
        with self._conn() as conn:
            for tbl in _EXPORT_TABLES:
                payload[tbl] = [dict(r) for r in conn.execute(f"SELECT * FROM {tbl}").fetchall()]
        return payload
