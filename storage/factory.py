"""Factory returning the active GolfRepository backend.

Set ``DB_BACKEND`` in ``.env``:
  - ``sqlite`` (default)   -> local 3NF SQLite (``storage/golf.db``)
  - ``postgres``/``supabase`` -> Supabase / PostgreSQL (requires ``DATABASE_URL``)
"""

import os
import threading
from typing import Optional

from storage.base import GolfRepository

_LOCK = threading.RLock()
_ACTIVE_REPO: Optional[GolfRepository] = None
_ACTIVE_BACKEND: Optional[str] = None


def resolve_backend_name(backend: Optional[str] = None) -> str:
    return (backend or os.getenv("DB_BACKEND") or "sqlite").strip().lower()


def _build_repository(backend_name: str) -> GolfRepository:
    if backend_name in ("sqlite", "sqlite3"):
        from storage.sqlite_store import SQLiteGolfRepository
        return SQLiteGolfRepository()

    if backend_name in ("postgres", "postgresql", "supabase", "pg"):
        from storage.postgres_store import PostgresGolfRepository
        return PostgresGolfRepository()

    raise ValueError(
        f"Unsupported DB_BACKEND='{backend_name}'. Supported values: sqlite, postgres, supabase."
    )


def get_repository(backend: Optional[str] = None) -> GolfRepository:
    """Return the active ``GolfRepository`` singleton."""
    global _ACTIVE_REPO, _ACTIVE_BACKEND
    target = resolve_backend_name(backend)
    with _LOCK:
        if _ACTIVE_REPO is None or _ACTIVE_BACKEND != target:
            _ACTIVE_REPO = _build_repository(target)
            _ACTIVE_BACKEND = target
        return _ACTIVE_REPO


def reset_repository() -> None:
    """Clear the cached repository instance."""
    global _ACTIVE_REPO, _ACTIVE_BACKEND
    with _LOCK:
        _ACTIVE_REPO = None
        _ACTIVE_BACKEND = None
