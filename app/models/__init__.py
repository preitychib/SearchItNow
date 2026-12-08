"""ORM models package."""

from app.models.query_log import QueryLog  # noqa: F401 — register with Base.metadata

__all__ = ["query_log"]