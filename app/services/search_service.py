"""Search orchestration: cache, retrieval modes, query logging."""

import time
from typing import Literal, Optional

from app.repositories.cache_repository import RedisCacheRepository
from app.repositories.interfaces import ICacheRepository, IQueryLogRepository, ISearchRepository
from app.schemas.search import SearchResponse


class SearchService:
    _CACHE_TTL_SECONDS = 300

    def __init__(
        self,
        search_repo: ISearchRepository,
        cache_repo: ICacheRepository,
        query_log_repo: IQueryLogRepository,
    ) -> None:
        self._search_repo = search_repo
        self._cache_repo = cache_repo
        self._query_log_repo = query_log_repo

    @staticmethod
    def _cache_key(
        q: str,
        mode: str,
        page: int,
        size: int,
        genre: Optional[str],
        year_from: Optional[int],
        year_to: Optional[int],
        debug: bool,
    ) -> str:
        return f"search:{q}:{mode}:{page}:{size}:{genre}:{year_from}:{year_to}:{debug}"

    async def search(
        self,
        q: str,
        page: int,
        size: int,
        mode: Literal["auto", "keyword", "vector"],
        genre: Optional[str],
        year_from: Optional[int],
        year_to: Optional[int],
        debug: bool,
    ) -> SearchResponse:
        cache_key = self._cache_key(q, mode, page, size, genre, year_from, year_to, debug)
        cached = await self._cache_repo.get(cache_key)
        if cached is not None:
            return RedisCacheRepository.search_response_from_cached_json(cached)

        t0 = time.perf_counter()
        intent_detected: Optional[str] = None
        matched_rule: Optional[str] = None
        reason_type: Optional[str] = None

        if mode == "auto":
            results, intent, reason_type = await self._search_repo.hybrid_search(
                query=q, size=size, page=page, debug=debug
            )
            intent_detected = intent.type
            matched_rule = intent.matched_rule
            total_hits = len(results)
            mode_label = "hybrid"
        elif mode == "keyword":
            filters: dict = {}
            if genre:
                filters["genre"] = genre
            if year_from:
                filters["year_from"] = year_from
            if year_to:
                filters["year_to"] = year_to
            raw = await self._search_repo.keyword_search(
                query=q, page=page, size=size, filters=filters, debug=debug
            )
            results = raw["results"]
            total_hits = raw["total_hits"]
            mode_label = "keyword"
            reason_type = "normal"
        else:
            raw = await self._search_repo.vector_search(query=q, page=page, size=size)
            results = raw["results"]
            total_hits = raw["total_hits"]
            mode_label = "vector"
            reason_type = "normal"

        query_time_ms = (time.perf_counter() - t0) * 1000.0

        response = SearchResponse(
            results=results,
            total_hits=total_hits,
            query_time_ms=query_time_ms,
            mode_used=mode_label,
            page=page,
            size=size,
            intent_detected=intent_detected,
            matched_rule=matched_rule,
            reason_type=reason_type,
            cache_hit=False,
        )

        if response.results:
            await self._cache_repo.setex(
                cache_key, self._CACHE_TTL_SECONDS, response.model_dump_json()
            )

        self._query_log_repo.log_query_fire_and_forget(
            query=q,
            mode=mode_label,
            intent=intent_detected,
            result_count=response.total_hits,
            latency_ms=response.query_time_ms,
            reason_type=response.reason_type,
            cache_hit=response.cache_hit or False,
        )

        return response