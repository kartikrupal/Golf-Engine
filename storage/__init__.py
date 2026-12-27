"""Pluggable storage package for Golf Intelligence Engine."""

from storage.base import GolfRepository
from storage.factory import get_repository, reset_repository, resolve_backend_name

__all__ = [
    "GolfRepository",
    "get_repository",
    "reset_repository",
    "resolve_backend_name",
]
