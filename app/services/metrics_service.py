"""Search observability metrics."""

from typing import Any

from app.repositories.interfaces import IQueryLogRepository


class MetricsService:
    def __init__(self, query_log_repo: IQueryLogRepository) -> None:
        self._query_log_repo = query_log_repo

    async def get_metrics(self) -> dict[str, Any]:
        return await self._query_log_repo.get_metrics()