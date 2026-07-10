import asyncio
import asyncpg
import redis.asyncio as redis

from elasticsearch import AsyncElasticsearch
from qdrant_client import AsyncQdrantClient
from rich.console import Console
from rich.theme import Theme

from app.config import settings


custom_theme = Theme({
    "info": "dim cyan",
    "warning": "magenta",
    "danger": "bold red",
    "success": "bold green"
})
console = Console(theme=custom_theme)


async def verify_elasticsearch():
    console.print("[info]Pinging Elasticsearch...[/info]")
    try:
        es = AsyncElasticsearch(hosts=[settings.es_url])
        info = await es.cluster.health()
        if info:
            console.print(f"[success]Elasticsearch: OK - Cluster Status: {info['status']}[/success]")
        else:
            console.print("[danger]Elasticsearch: FAIL - No cluster health info.[/danger]")
    except Exception as e:
        console.print(f"[danger]Elasticsearch: FAIL - {e}[/danger]")


async def verify_qdrant():
    console.print("[info]Pinging Qdrant...[/info]")
    try:
        qdrant = AsyncQdrantClient(host=settings.qdrant_url.replace("http://", "").split(":")[0], port=6333)
        # A simpler way to check if Qdrant is up is to try to get collections
        # If no collections exist, it will return an empty list, which is still a successful response
        collections = await qdrant.get_collections()
        if collections:
            console.print(f"[success]Qdrant: OK - Collections: {[c.name for c in collections.collections]}[/success]")
        else:
            console.print("[success]Qdrant: OK - No collections found.[/success]")
    except Exception as e:
        console.print(f"[danger]Qdrant: FAIL - {e}[/danger]")


async def verify_redis():
    console.print("[info]Pinging Redis...[/info]")
    try:
        redis_client = redis.from_url(settings.redis_url)
        pong = await redis_client.ping()
        if pong:
            console.print("[success]Redis: OK - PONG[/success]")
        else:
            console.print("[danger]Redis: FAIL - No PONG received.[/danger]")
    except Exception as e:
        console.print(f"[danger]Redis: FAIL - {e}[/danger]")


async def verify_postgres():
    console.print("[info]Connecting to PostgreSQL...[/info]")
    try:
        conn = await asyncpg.connect(settings.postgres_dsn)
        await conn.close()
        console.print("[success]PostgreSQL: OK[/success]")
    except Exception as e:
        console.print(f"[danger]PostgreSQL: FAIL - {e}[/danger]")


async def main():
    await verify_elasticsearch()
    await verify_qdrant()
    await verify_redis()
    await verify_postgres()


if __name__ == "__main__":
    asyncio.run(main())
