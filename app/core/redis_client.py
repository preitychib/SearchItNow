"""Redis connection helpers."""

from typing import Optional

import redis.asyncio as redis

from app.config import settings

_redis_client: Optional[redis.Redis] = None


def set_redis_client(client: redis.Redis) -> None:
    global _redis_client
    _redis_client = client


def get_redis_client() -> Optional[redis.Redis]:
    return _redis_client


async def create_redis_client() -> redis.Redis:
    client = redis.from_url(settings.redis_url)
    await client.ping()
    return client


async def close_redis_client() -> None:
    global _redis_client
    if _redis_client is not None:
        await _redis_client.close()
        _redis_client = None