"""
app/search/vector.py

Provides dense vector search capabilities against the Qdrant 'movies' collection.
Loads the 'all-MiniLM-L6-v2' model once at the module level.
"""

import asyncio
import time
from typing import List, Dict, Any, Optional

from qdrant_client import AsyncQdrantClient
from qdrant_client.models import Filter, FieldCondition, MatchValue
from sentence_transformers import SentenceTransformer

from app.config import settings
from app.models.schemas import SearchResult

# Load sentence-transformers model once at module level
print("Loading vector search model 'all-MiniLM-L6-v2' at module level...")
model = SentenceTransformer("all-MiniLM-L6-v2")
print("Vector search model loaded.")


async def embed_query_async(query: str) -> List[float]:
    """Embed the query synchronously in a thread pool to avoid blocking the event loop."""
    loop = asyncio.get_running_loop()
    # model.encode is synchronous and computationally expensive, run in executor
    embedding = await loop.run_in_executor(
        None,
        lambda: model.encode(query, show_progress_bar=False)
    )
    return embedding.tolist()


async def vector_search(
    query: str,
    page: int = 1,
    size: int = 10
) -> dict: # Changed return to dict to align with dict interface (results, total_hits, query_time_ms)
    start_time = time.perf_counter()

    # Generate query embedding
    query_vector = await embed_query_async(query)

    # Initialize async Qdrant client
    # Since settings.qdrant_url might be "http://localhost:6333", extract host/port or pass URL.
    # AsyncQdrantClient can be constructed with `url`.
    client = AsyncQdrantClient(url=settings.qdrant_url)

    # Calculate offset for pagination
    offset = (page - 1) * size

    # Search Qdrant collection
    # Qdrant's search method supports limit and offset for pagination
    try:
        search_results = await client.search(
            collection_name="movies",
            query_vector=query_vector,
            limit=size,
            offset=offset,
            with_payload=True
        )
    except Exception as e:
        print(f"Qdrant search failed: {e}")
        await client.close()
        return {
            "results": [],
            "total_hits": 0,
            "query_time_ms": (time.perf_counter() - start_time) * 1000.0
        }

    # Count total items to return total_hits.
    # Qdrant's scroll or count can be used to get approximate total, but for vector search,
    # let's try a light count operation to get total collection count if needed.
    # Or we can return the length of results, or count total points in the collection.
    try:
        collection_info = await client.get_collection(collection_name="movies")
        total_hits = collection_info.points_count
    except Exception:
        total_hits = len(search_results)

    results = []
    for hit in search_results:
        payload = hit.payload or {}
        results.append(
            SearchResult(
                id=str(payload.get("movie_id", hit.id)),
                title=payload.get("title", ""),
                score=hit.score,  # Cosine similarity score
                overview=payload.get("overview", ""),
                genres=payload.get("genres", []),
                year=payload.get("year", 0),
                explain_data=None
            )
        )

    await client.close()

    query_time_ms = (time.perf_counter() - start_time) * 1000.0

    return {
        "results": results,
        "total_hits": total_hits,
        "query_time_ms": query_time_ms
    }


async def get_similar_movies(movie_id: str, size: int = 10) -> List[SearchResult]:
    client = AsyncQdrantClient(url=settings.qdrant_url)

    # 1. Fetch movie's vector from Qdrant by movie_id payload filter
    try:
        source_movie_points = await client.retrieve(
            collection_name="movies",
            ids=[], # Retrieve all points and filter by payload, or use search with filter
            query_filter=Filter(must=[FieldCondition(key="movie_id", match=MatchValue(value=movie_id))]),
            with_vectors=True,
            with_payload=True,
            limit=1
        )

        if not source_movie_points:
            await client.close()
            return [] # Movie not found

        source_vector = source_movie_points[0].vector
        source_point_id = source_movie_points[0].id

    except Exception as e:
        print(f"Error fetching source movie vector for {movie_id}: {e}")
        await client.close()
        return []

    # 2. Use that vector for nearest neighbor search (exclude source doc)
    search_results = await client.search(
        collection_name="movies",
        query_vector=source_vector,
        limit=size + 1, # Fetch one extra to exclude the source itself
        query_filter=Filter(must_not=[FieldCondition(key="movie_id", match=MatchValue(value=movie_id))]),
        with_payload=True
    )

    results = []
    for hit in search_results:
        payload = hit.payload or {}
        # Ensure we don't accidentally include the source movie if filter somehow fails
        if str(payload.get("movie_id")) == movie_id:
            continue

        results.append(
            SearchResult(
                id=str(payload.get("movie_id", hit.id)),
                title=payload.get("title", ""),
                score=hit.score,  # Cosine similarity score
                overview=payload.get("overview", ""),
                genres=payload.get("genres", []),
                year=payload.get("year", 0),
                explain_data=None
            )
        )
    await client.close()

    return results[:size] # Ensure only 'size' results are returned
