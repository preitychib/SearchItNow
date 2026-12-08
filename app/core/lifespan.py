"""Application startup and shutdown."""

import os
from contextlib import asynccontextmanager

from elasticsearch import AsyncElasticsearch
from fastapi import FastAPI

from app.config import settings
from app.core.database import init_db
from app.core import redis_client as redis_module


@asynccontextmanager
async def lifespan(app: FastAPI):
    es = AsyncElasticsearch(hosts=[settings.es_url])
    try:
        if not await es.ping():
            raise RuntimeError("Elasticsearch ping returned False")
        await es.close()
        print("Elasticsearch: connected")
    except Exception as exc:
        print(f"Elasticsearch: failed to connect — {exc}")
        os._exit(1)  # noqa: SLF001

    await init_db()

    try:
        client = await redis_module.create_redis_client()
        redis_module.set_redis_client(client)
        print("Redis: connected")
    except Exception as exc:
        print(f"Redis: failed to connect — {exc}")
        os._exit(1)  # noqa: SLF001

    yield

    await redis_module.close_redis_client()