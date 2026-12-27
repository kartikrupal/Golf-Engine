"""One-command migration script: SQLite -> Supabase PostgreSQL.

Usage:
    1. Add DATABASE_URL=postgresql://... to .env
    2. Run: .\\venv\\Scripts\\python.exe -m storage.migrate_to_supabase
    3. Set DB_BACKEND=postgres in .env and restart FastAPI.

By default migrates the master course catalog (courses, tees, holes, hole_yardages).
Pass --include-users to also copy existing players, rounds, scores, and analyses.
"""

import argparse
import json
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

SCHEMA_PATH = Path(__file__).resolve().parent / "sql" / "supabase_schema.sql"
CATALOG_TABLES = ("courses", "tees", "holes", "hole_yardages")
IDENTITY_PKS = {
    "courses": "course_id",
    "tees": "tee_id",
    "holes": "hole_id",
    "players": "player_id",
    "rounds": "round_id",
    "round_scores": "score_id",
    "round_analyses": "analysis_id",
}


def migrate(include_users: bool = False) -> None:
    dsn = os.getenv("DATABASE_URL", "").strip()
    if not dsn:
        raise SystemExit("ERROR: Set DATABASE_URL in .env before running this migration.")

    import psycopg
    from storage.sqlite_store import SQLiteGolfRepository

    dump = SQLiteGolfRepository().export_all()
    tables = list(CATALOG_TABLES)
    if include_users:
        tables.extend(["players", "rounds", "round_scores", "round_analyses"])

    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")

    with psycopg.connect(dsn, prepare_threshold=None) as conn:
        print("1. Applying storage/sql/supabase_schema.sql ...")
        conn.execute(schema_sql)
        conn.commit()

        print(f"2. Seeding {len(tables)} tables from storage/golf.db ...")
        for tbl in tables:
            rows = dump.get(tbl) or []
            if not rows:
                print(f"   - {tbl}: 0 rows (skipped)")
                continue
            cols = list(rows[0].keys())
            placeholders = ", ".join(
                "%s::jsonb" if c.endswith("_json") else "%s"
                for c in cols
            )
            col_list = ", ".join(cols)
            sql = f"INSERT INTO {tbl} ({col_list}) VALUES ({placeholders}) ON CONFLICT DO NOTHING"
            with conn.cursor() as cur:
                for row in rows:
                    vals = [
                        json.dumps(row[c]) if c.endswith("_json") and isinstance(row[c], (dict, list)) else row[c]
                        for c in cols
                    ]
                    cur.execute(sql, vals)
            print(f"   - {tbl}: processed {len(rows)} rows")

        print("3. Syncing PostgreSQL IDENTITY sequences ...")
        for tbl, pk in IDENTITY_PKS.items():
            conn.execute(
                f"SELECT setval(pg_get_serial_sequence('{tbl}', '{pk}'), COALESCE((SELECT MAX({pk}) FROM {tbl}), 1), (SELECT COUNT(*) > 0 FROM {tbl}))"
            )
        conn.commit()

        print("4. Verifying row counts in Supabase:")
        for tbl in tables:
            cnt = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            print(f"   - {tbl}: {cnt}")

    print("\nMigration complete! Set DB_BACKEND=postgres in .env and restart FastAPI.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Migrate SQLite catalog/data to Supabase Postgres.")
    parser.add_argument("--include-users", action="store_true", help="Also migrate players, rounds, scores, and analyses.")
    args = parser.parse_args()
    migrate(include_users=args.include_users)
