import asyncio
import sys
from pathlib import Path

import asyncpg
import redis.asyncio as redis
from elasticsearch import AsyncElasticsearch
from qdrant_client import AsyncQdrantClient
from rich.console import Console
from rich.theme import Theme

# Allow running as `python scripts/verify_setup.py` from the project root.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings


custom_theme = Theme({
    "info": "dim cyan",
    "warning": "magenta",
    "danger": "bold red",
    "success": "bold green"
})
console = Console(theme=custom_theme)


async def verify_elasticsearch() -> bool:
    console.print("[info]Pinging Elasticsearch...[/info]")
    es: AsyncElasticsearch | None = None
    try:
        es = AsyncElasticsearch(hosts=[settings.es_url])
        info = await es.cluster.health()
        status = info.get("status") if info else None
        if status:
            console.print(f"[success]Elasticsearch: OK - Cluster Status: {status}[/success]")
            return True
        console.print("[danger]Elasticsearch: FAIL - No cluster health info.[/danger]")
        return False
    except Exception as e:
        console.print(f"[danger]Elasticsearch: FAIL - {e}[/danger]")
        return False
    finally:
        if es is not None:
            await es.close()


async def verify_qdrant() -> bool:
    console.print("[info]Pinging Qdrant...[/info]")
    qdrant: AsyncQdrantClient | None = None
    try:
        qdrant = AsyncQdrantClient(
            host=settings.qdrant_url.replace("http://", "").split(":")[0],
            port=6333,
        )
        # A simpler way to check if Qdrant is up is to try to get collections
        # If no collections exist, it will return an empty list, which is still a successful response
        collections = await qdrant.get_collections()
        if collections:
            console.print(f"[success]Qdrant: OK - Collections: {[c.name for c in collections.collections]}[/success]")
            return True
        console.print("[success]Qdrant: OK - No collections found.[/success]")
        return True
    except Exception as e:
        console.print(f"[danger]Qdrant: FAIL - {e}[/danger]")
        return False
    finally:
        if qdrant is not None:
            await qdrant.close()


async def verify_redis() -> bool:
    console.print("[info]Pinging Redis...[/info]")
    redis_client: redis.Redis | None = None
    try:
        redis_client = redis.from_url(settings.redis_url)
        pong = await redis_client.ping()
        if pong:
            console.print("[success]Redis: OK - PONG[/success]")
            return True
        console.print("[danger]Redis: FAIL - No PONG received.[/danger]")
        return False
    except Exception as e:
        console.print(f"[danger]Redis: FAIL - {e}[/danger]")
        return False
    finally:
        if redis_client is not None:
            await redis_client.aclose()


async def verify_postgres() -> bool:
    console.print("[info]Connecting to PostgreSQL...[/info]")
    conn: asyncpg.Connection | None = None
    try:
        conn = await asyncpg.connect(settings.postgres_dsn)
        console.print("[success]PostgreSQL: OK[/success]")
        return True
    except Exception as e:
        console.print(f"[danger]PostgreSQL: FAIL - {e}[/danger]")
        return False
    finally:
        if conn is not None:
            await conn.close()


async def main() -> None:
    results = [
        await verify_elasticsearch(),
        await verify_qdrant(),
        await verify_redis(),
        await verify_postgres(),
    ]
    if not all(results):
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
