"""Backend-agnostic repository contract for Golf Intelligence Engine.

Every database adapter (SQLite, PostgreSQL, Supabase, MongoDB) implements
``GolfRepository`` so ``api/`` and ``engine/`` never depend on a specific
database driver or SQL dialect.
"""

from abc import ABC, abstractmethod
from datetime import date
from typing import Any, Dict, List, Optional, Tuple


class GolfRepository(ABC):
    """Abstract persistence interface for courses, players, rounds, and AI analyses."""

    backend_name: str = "abstract"

    @abstractmethod
    def health_check(self) -> Dict[str, Any]:
        """Return backend connectivity/health status."""

    @abstractmethod
    def get_demo_player(self) -> Optional[Dict[str, Any]]:
        """Return the default demo player dict or ``None``."""

    @abstractmethod
    def get_player_by_identifier(self, identifier: str) -> Optional[Dict[str, Any]]:
        """Find a player by email or username (case-insensitive), including auth fields."""

    @abstractmethod
    def get_player_by_google_sub(self, google_sub: str) -> Optional[Dict[str, Any]]:
        """Find a player by Google OAuth ``sub`` identifier."""

    @abstractmethod
    def get_player_by_auth_id(self, auth_user_id: str) -> Optional[Dict[str, Any]]:
        """Find a player by ``auth_user_id`` (or integer ``player_id``)."""

    @abstractmethod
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
        """Register a new player and return the created player dict."""

    @abstractmethod
    def update_player_auth(
        self,
        player_id: int,
        auth_provider: Optional[str] = None,
        google_sub: Optional[str] = None,
        avatar_url: Optional[str] = None,
        last_login_at: Optional[str] = None,
        full_name: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """Update auth/profile metadata for a player (e.g. linking Google OAuth)."""

    @abstractmethod
    def update_player_profile(self, player_id: int, fields: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Update editable profile details (home course, contact, handicap, hand, bio)."""

    @abstractmethod
    def get_player_summary_stats(self, player_id: int) -> Dict[str, Any]:
        """Return compact career stats for the player profile page."""

    @abstractmethod
    def list_courses(self) -> List[Dict[str, Any]]:
        """Return all courses with ``id, slug, name, location, total_holes, total_par``."""

    @abstractmethod
    def get_course_details(self, course_id: int) -> Optional[Dict[str, Any]]:
        """Return full course details including ``tees`` and ``holes`` with yardages."""

    @abstractmethod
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
        """Insert a new round and return the formatted round record."""

    @abstractmethod
    def upsert_hole_score(
        self,
        round_id: int,
        hole_number: int,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Insert or update a single hole score for ``(round_id, hole_number)``."""

    @abstractmethod
    def complete_round(self, round_id: int) -> bool:
        """Mark a round as completed. Return ``True`` if a round was updated."""

    @abstractmethod
    def update_round_analysis_status(self, round_id: int, status: str) -> None:
        """Update round analysis status (``pending``, ``queued``, ``analyzed``, ``failed``)."""

    @abstractmethod
    def list_rounds(self, user_id: Any = None) -> List[Dict[str, Any]]:
        """List rounds with course info, totals, score diff, and analyses."""

    @abstractmethod
    def get_round_details(
        self,
        round_id: int,
        user_id: Any = None,
    ) -> Optional[Dict[str, Any]]:
        """Return a single round with ``scores`` and ``round_analyses``."""

    @abstractmethod
    def get_round_holes_for_engine(self, round_id: int) -> List[Dict[str, Any]]:
        """Return LangGraph-formatted hole dicts with real ``par`` and ``yardage``."""

    @abstractmethod
    def get_benchmark_round_holes(self, round_id: int = 1) -> List[Dict[str, Any]]:
        """Return default 18-hole benchmark scorecard holes."""

    @abstractmethod
    def get_round_context(
        self,
        round_id: Optional[int] = None,
        course_id: Optional[int] = None,
    ) -> Tuple[str, str]:
        """Return ``(course_name, tee_label)`` for coaching prompts."""

    @abstractmethod
    def save_round_analysis(self, round_id: int, analysis: Dict[str, Any]) -> Dict[str, Any]:
        """Persist structured LangGraph analysis for ``round_id``."""

    @abstractmethod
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
        """Create a round and save all hole scores atomically; return ``round_id``."""

    @abstractmethod
    def delete_round(self, round_id: int) -> bool:
        """Delete a round and its dependent scores/analyses."""

    def save_round_to_db(
        self,
        metadata: Dict[str, Any],
        holes: List[Dict[str, Any]],
        analysis: Optional[Dict[str, Any]] = None,
    ) -> Optional[int]:
        """Convenience helper persisting a full round and optional analysis."""
        course_ref = metadata.get("course_id") or metadata.get("slug") or 1
        round_id = self.save_complete_round(
            user_id=metadata.get("user_id"),
            course_id=course_ref,
            tee_key=metadata.get("tee") or metadata.get("tee_key") or "White",
            tee_label=metadata.get("tee_label"),
            played_at=str(metadata.get("date") or metadata.get("played_at") or date.today()),
            notes=metadata.get("notes") or "",
            scores=holes,
        )
        if analysis:
            self.save_round_analysis(round_id, analysis)
        return round_id

    def export_all(self) -> Dict[str, List[Dict[str, Any]]]:
        """Export all domain records in dependency-safe order for cloud migration."""
        raise NotImplementedError(
            f"export_all() is not implemented for backend '{self.backend_name}'."
        )
