"""Automated readiness, isolation, concurrency & edge-case tests.

Run with:
    .\\venv\\Scripts\\python.exe -m unittest tests/test_readiness.py -v
"""

import asyncio
import os
import unittest
from uuid import UUID

from fastapi import HTTPException

from api import auth as api_auth
from api import server
from api.routes import auth as auth_route
from api.routes import rounds as rounds_route
from engine.nodes.validate import validate_round
from engine.workflow import checkpointer_backend
from storage import get_repository
from storage.sqlite_store import get_connection


class ReadinessTests(unittest.TestCase):
    def setUp(self):
        self.repo = get_repository()
        self.p1 = self.repo.create_player(
            email="readiness_u1@example.com",
            full_name="Readiness One",
            username="readiness_u1",
            auth_provider="google",
            google_sub="sub-readiness-1",
        )
        self.p2 = self.repo.create_player(
            email="readiness_u2@example.com",
            full_name="Readiness Two",
            username="readiness_u2",
            auth_provider="google",
            google_sub="sub-readiness-2",
        )
        self.u1 = UUID(self.p1["auth_user_id"])
        self.u2 = UUID(self.p2["auth_user_id"])

    def tearDown(self):
        with get_connection() as conn:
            for p in (self.p1, self.p2):
                conn.execute("DELETE FROM rounds WHERE player_id = ?", (p["player_id"],))
                conn.execute("DELETE FROM players WHERE player_id = ?", (p["player_id"],))

    def test_durable_checkpointer_enabled(self):
        self.assertEqual(checkpointer_backend, "sqlite")

    def test_liveness_and_readiness_probes(self):
        self.assertEqual(server.liveness_check()["status"], "alive")
        self.assertEqual(server.health_check()["status"], "healthy")
        orig = self.repo.health_check
        try:
            self.repo.health_check = lambda: {"ok": False}
            with self.assertRaises(HTTPException) as ctx:
                server.health_check()
            self.assertEqual(ctx.exception.status_code, 503)
        finally:
            self.repo.health_check = orig

    def test_production_secret_fail_fast(self):
        orig_env = os.environ.get("ENVIRONMENT")
        orig_key = os.environ.get("AUTH_SECRET_KEY")
        try:
            os.environ["ENVIRONMENT"] = "production"
            os.environ["AUTH_SECRET_KEY"] = "too-short"
            with self.assertRaises(RuntimeError):
                api_auth.validate_auth_config()
        finally:
            if orig_env is None:
                os.environ.pop("ENVIRONMENT", None)
            else:
                os.environ["ENVIRONMENT"] = orig_env
            if orig_key is None:
                os.environ.pop("AUTH_SECRET_KEY", None)
            else:
                os.environ["AUTH_SECRET_KEY"] = orig_key

    def test_thread_id_namespaced_by_user(self):
        t1 = rounds_route.build_thread_id(self.u1, 42)
        t2 = rounds_route.build_thread_id(self.u2, 42)
        self.assertNotEqual(t1, t2)
        self.assertIn(str(self.u1), t1)
        self.assertIn(str(self.u2), t2)

    def test_multi_tenant_isolation_and_par3_null(self):
        r = rounds_route.create_draft_round(
            rounds_route.RoundCreate(course_id=1, tee_key="White", played_at="2026-12-27"),
            user_id=self.u1,
        )
        rid = r["id"]
        # Hole 3 at CGC is Par 3 -> fairway_hit must be stored as NULL
        rounds_route.upsert_hole(
            rid,
            3,
            rounds_route.HoleScoreUpsert(
                strokes=3, putts=2, gir=True, fairway_hit=True,
                penalty_strokes=0, lost_balls=0, water_hazard=False, out_of_bounds=False, chips=0,
            ),
            user_id=self.u1,
        )
        details = rounds_route.get_round(rid, user_id=self.u1)
        self.assertIsNone(details["scores"][0]["fairway_hit"])

        self.assertEqual(len(rounds_route.list_rounds(user_id=self.u2)), 0)
        with self.assertRaises(HTTPException) as ctx:
            rounds_route.get_round(rid, user_id=self.u2)
        self.assertEqual(ctx.exception.status_code, 404)

    def test_concurrent_analysis_lock_returns_409(self):
        r = rounds_route.create_draft_round(
            rounds_route.RoundCreate(course_id=1, tee_key="White", played_at="2026-12-27"),
            user_id=self.u1,
        )
        rid = r["id"]
        rounds_route.upsert_hole(
            rid,
            1,
            rounds_route.HoleScoreUpsert(
                strokes=4, putts=2, gir=True, fairway_hit=True,
                penalty_strokes=0, lost_balls=0, water_hazard=False, out_of_bounds=False, chips=0,
            ),
            user_id=self.u1,
        )
        tid = rounds_route.build_thread_id(self.u1, rid)
        lock = rounds_route._get_thread_lock(tid)
        self.assertTrue(lock.acquire(blocking=False))
        try:
            with self.assertRaises(HTTPException) as ctx:
                asyncio.run(rounds_route.analyze_round(rid, user_id=self.u1))
            self.assertEqual(ctx.exception.status_code, 409)
        finally:
            lock.release()

    def test_validate_round_edge_cases(self):
        bad_count = validate_round({"holes": [{"hole_number": 1, "strokes": 4}]})
        self.assertFalse(bad_count["validate_round"]["valid"])
        bad_strokes = validate_round({"holes": [{"hole_number": i, "strokes": 0 if i == 5 else 4} for i in range(1, 10)]})
        self.assertFalse(bad_strokes["validate_round"]["valid"])
        ok_9 = validate_round({"holes": [{"hole_number": i, "strokes": 4} for i in range(1, 10)]})
        self.assertTrue(ok_9["validate_round"]["valid"])
        ok_18 = validate_round({"holes": [{"hole_number": i, "strokes": 4} for i in range(1, 19)]})
        self.assertTrue(ok_18["validate_round"]["valid"])


if __name__ == "__main__":
    unittest.main()
