"""Repository layer protocols."""

from typing import Any, List, Optional, Protocol, Tuple

from app.schemas.search import Intent, SearchResult


class ICacheRepository(Protocol):
    async def get(self, key: str) -> Optional[str]: ...

    async def setex(self, key: str, ttl_seconds: int, value: str) -> None: ...


class IQueryLogRepository(Protocol):
    def log_query_fire_and_forget(
        self,
        query: str,
        mode: str,
        result_count: int,
        latency_ms: float,
        intent: Optional[str] = None,
        reason_type: Optional[str] = None,
        cache_hit: bool = False,
    ) -> None: ...

    async def get_metrics(self) -> dict[str, Any]: ...


class ISearchRepository(Protocol):
    async def hybrid_search(
        self,
        query: str,
        size: int,
        page: int,
        debug: bool = False,
    ) -> Tuple[List[SearchResult], Intent, Optional[str]]: ...

    async def keyword_search(
        self,
        query: str,
        page: int,
        size: int,
        filters: dict[str, Any],
        debug: bool = False,
    ) -> dict[str, Any]: ...

    async def vector_search(
        self,
        query: str,
        page: int,
        size: int,
    ) -> dict[str, Any]: ...

    async def autocomplete(self, prefix: str, size: int) -> List[str]: ...

    async def similar_movies(self, movie_id: str, size: int) -> List[SearchResult]: ...