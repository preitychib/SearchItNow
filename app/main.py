import time
import json
import subprocess
import dataclasses
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Literal, Optional

import redis.asyncio as redis
from elasticsearch import AsyncElasticsearch
from fastapi import FastAPI, Request, status, HTTPException

from app.config import settings
from app.models.schemas import SearchResponse, SearchResult
from app.search.autocomplete import get_autocomplete_suggestions
from app.search.bm25 import keyword_search
from app.search.hybrid import hybrid_search
from app.search.vector import vector_search, get_similar_movies
from app.logging.query_logger import init_db, fire_and_forget_log_query, get_metrics
from app.eval.mrr import run_eval


app = FastAPI()
redis_client: Optional[redis.Redis] = None


@app.middleware("http")
async def add_process_time_header(request: Request, call_next):
    start_time = time.time()
    response = await call_next(request)
    response.headers["X-Response-Time"] = str(time.time() - start_time)
    return response


@app.on_event("startup")
async def startup_event():
    es = AsyncElasticsearch(hosts=[settings.es_url])
    try:
        if not await es.ping():
            raise RuntimeError("Elasticsearch ping returned False")
        await es.close()
        print("Elasticsearch: connected")
    except Exception as exc:
        print(f"Elasticsearch: failed to connect — {exc}")
        import os
        os._exit(1)  # noqa: SLF001
    
    await init_db()

    # Initialize Redis client
    global redis_client
    redis_client = redis.from_url(settings.redis_url)
    try:
        await redis_client.ping()
        print("Redis: connected")
    except Exception as exc:
        print(f"Redis: failed to connect — {exc}")
        import os
        os._exit(1)  # noqa: SLF001


@app.on_event("shutdown")
async def shutdown_event():
    if redis_client:
        await redis_client.close()


@app.get("/health")
async def health_check():
    return {"status": "ok"}


@app.get("/search", response_model=SearchResponse)
async def search(
    q: str,
    page: int = 1,
    size: int = 10,
    mode: Literal["auto", "keyword", "vector"] = "auto",
    genre: Optional[str] = None,
    year_from: Optional[int] = None,
    year_to: Optional[int] = None,
    debug: bool = False,
):
    t0 = time.perf_counter()
    intent_detected: Optional[str] = None
    matched_rule: Optional[str] = None
    reason_type: Optional[str] = None
    cache_hit: Optional[bool] = False

    cache_key = f"search:{q}:{mode}:{page}:{size}:{genre}:{year_from}:{year_to}:{debug}"
    if redis_client:
        cached_response = await redis_client.get(cache_key)
        if cached_response:
            response_data = json.loads(cached_response)
            # Re-inflate SearchResponse from dict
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
                cache_hit=True
            )

    if mode == "auto":
        results, intent, reason_type = await hybrid_search(query=q, size=size, page=page, debug=debug)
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
        raw = await keyword_search(query=q, page=page, size=size, filters=filters, debug=debug)
        results = raw["results"]
        total_hits = raw["total_hits"]
        mode_label = "keyword"
        reason_type = "normal"

    else:  # mode == "vector"
        raw = await vector_search(query=q, page=page, size=size)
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
        cache_hit=False
    )

    if redis_client and response.results:
        await redis_client.setex(cache_key, 300, response.model_dump_json())

    # Log the query (fire and forget)
    fire_and_forget_log_query(
        query=q,
        mode=mode_label,
        intent=intent_detected,
        result_count=response.total_hits,
        latency_ms=response.query_time_ms,
        reason_type=response.reason_type,
        cache_hit=response.cache_hit,
    )

    return response


@app.get("/autocomplete", response_model=List[str])
async def autocomplete(q: str, size: int = 5):
    return await get_autocomplete_suggestions(prefix=q, size=size)


@app.get("/metrics")
async def metrics():
    return await get_metrics()


@app.get("/eval/run")
async def run_evaluation(mode: Literal["auto", "keyword", "vector"] = "auto"):
    """Runs the full evaluation suite and saves results with git commit hash."""
    
    async def internal_search(query: str) -> List[str]:
        if mode == "auto":
            results, _, _ = await hybrid_search(query=query, size=10, page=1)
            return [r.id for r in results]
        elif mode == "keyword":
            raw = await keyword_search(query=query, page=1, size=10)
            return [r.id for r in raw["results"]]
        else: # vector
            raw = await vector_search(query=query, page=1, size=10)
            return [r.id for r in raw["results"]]

    # Run evaluation
    golden_path = "app/eval/golden.json"
    eval_result = await run_eval(
        search_fn=internal_search,
        golden_path=golden_path,
        mode=mode,
        k=10
    )

    # Capture git commit hash
    try:
        commit_hash = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"]).decode("ascii").strip()
    except Exception:
        commit_hash = "unknown"

    # Save to file
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    results_dir = Path("app/eval/results")
    results_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{timestamp}_{commit_hash}.json"
    filepath = results_dir / filename
    
    with open(filepath, "w") as f:
        json.dump(dataclasses.asdict(eval_result), f, indent=2)

    return eval_result


@app.get("/similar/{movie_id}", response_model=List[SearchResult])
async def similar_movies(movie_id: str, size: int = 10):
    similar = await get_similar_movies(movie_id, size=size)
    if not similar:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Movie with ID {movie_id} not found or has no similar movies.")
    return similar
