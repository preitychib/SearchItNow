"""Redis-backed search response cache."""

import json
from typing import Optional

from app.core import redis_client as redis_module
from app.schemas.search import SearchResponse, SearchResult


class RedisCacheRepository:
    async def get(self, key: str) -> Optional[str]:
        client = redis_module.get_redis_client()
        if client is None:
            return None
        raw = await client.get(key)
        if raw is None:
            return None
        return raw.decode() if isinstance(raw, bytes) else str(raw)

    async def setex(self, key: str, ttl_seconds: int, value: str) -> None:
        client = redis_module.get_redis_client()
        if client is None:
            return
        await client.setex(key, ttl_seconds, value)

    @staticmethod
    def search_response_from_cached_json(payload: str) -> SearchResponse:
        response_data = json.loads(payload)
        return SearchResponse(
            results=[SearchResult(**sr) for sr in response_data["results"]],
            total_hits=response_data["total_hits"],
            query_time_ms=response_data["query_time_ms"],
            mode_used=response_data["mode_used"],
            page=response_data["page"],
            size=response_data["size"],
            intent_detected=response_data.get("intent_detected"),
            matched_rule=response_data.get("matched_rule"),
            reason_type="cache_hit",
            cache_hit=True,
        )