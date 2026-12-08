"""Backward-compatible query logging API; implementation lives in repositories."""

from typing import Optional

from app.core.database import init_db
from app.repositories.query_log_repository import QueryLogRepository

_repo = QueryLogRepository()


async def get_metrics() -> dict:
    return await _repo.get_metrics()


def fire_and_forget_log_query(
    query: str,
    mode: str,
    result_count: int,
    latency_ms: float,
    intent: Optional[str] = None,
    reason_type: Optional[str] = None,
    cache_hit: bool = False,
) -> None:
    _repo.log_query_fire_and_forget(
        query=query,
        mode=mode,
        result_count=result_count,
        latency_ms=latency_ms,
        intent=intent,
        reason_type=reason_type,
        cache_hit=cache_hit,
    )


__all__ = ["init_db", "fire_and_forget_log_query", "get_metrics"]