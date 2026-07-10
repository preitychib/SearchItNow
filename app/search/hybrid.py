import asyncio
import time
import re
from typing import List, Tuple, Optional

import nltk
from nltk.corpus import stopwords

from app.models.schemas import Intent, SearchResult
from app.search import bm25, vector
from app.search.fusion import rrf
from app.search.router import detect_intent

# Download NLTK stopwords if not already downloaded
try:
    stopwords.words('english')
except LookupError:
    nltk.download('stopwords')

ENGLISH_STOPWORDS = set(stopwords.words('english'))


async def hybrid_search(
    query: str,
    size: int = 10,
    page: int = 1,
    debug: bool = False,
) -> Tuple[List[SearchResult], Intent, str]: # Added reason_type to return signature
    """Run hybrid BM25 + vector search fused with RRF.

    Parameters
    ----------
    query:
        Raw user query string.
    size:
        Number of results to return after fusion.
    page:
        Result page (applied after fusion on the merged list).
    debug:
        When True, each result's ``explain_data`` is enriched with
        per-source rank, original score, RRF contribution, and the
        router's matched_rule.

    Returns
    -------
    (results, intent, reason_type)
        ``results`` is the RRF-fused list truncated to ``size`` items
        for the requested ``page``.
        ``intent`` is the routing decision from ``detect_intent``.
        ``reason_type`` indicates if fallback was used.
    """
    intent = detect_intent(query)
    reason_type = "normal"

    # Fetch more candidates than `size` from each system so RRF has enough
    # items to merge from; over-fetching by 3× is a common heuristic.
    candidate_size = size * 3

    bm25_task = bm25.keyword_search(query=query, size=candidate_size, page=1)
    vector_task = vector.vector_search(query=query, size=candidate_size, page=1)

    bm25_result, vector_result = await asyncio.gather(bm25_task, vector_task)

    bm25_results: List[SearchResult] = bm25_result["results"]
    vector_results: List[SearchResult] = vector_result["results"]

    # Build a rank-lookup table for debug enrichment before fusion mutates order
    if debug:
        bm25_rank_map = {r.id: rank for rank, r in enumerate(bm25_results, start=1)}
        vector_rank_map = {r.id: rank for rank, r in enumerate(vector_results, start=1)}

    fused = rrf([bm25_results, vector_results])

    if debug:
        enriched: List[SearchResult] = []
        for result in fused:
            existing_explain = result.explain_data or {}
            enriched.append(
                SearchResult(
                    id=result.id,
                    title=result.title,
                    score=result.score,
                    overview=result.overview,
                    genres=result.genres,
                    year=result.year,
                    explain_data={
                        **existing_explain,
                        "bm25_rank": bm25_rank_map.get(result.id),
                        "vector_rank": vector_rank_map.get(result.id),
                        "rrf_score": result.score,
                        "matched_rule": intent.matched_rule,
                    },
                )
            )
        fused = enriched

    # Apply pagination on the fused list
    offset = (page - 1) * size
    page_results = fused[offset: offset + size]

    # Zero-result fallback logic
    if not page_results:
        reason_type = "zero_result_fallback"
        # 1. Strip stop words from query
        words = query.lower().split()
        filtered_words = [word for word in words if word not in ENGLISH_STOPWORDS]
        fallback_query = " ".join(filtered_words)

        if fallback_query:
            # 2. Retry keyword_search with fuzziness=2
            fallback_bm25_result = await bm25.keyword_search(
                query=fallback_query, size=size, page=page, fuzziness=2
            )
            fallback_results = fallback_bm25_result["results"]

            if fallback_results:
                page_results = fallback_results
            else:
                # 2. If still empty: return empty list with reason_type="no_results"
                reason_type = "no_results"
        else:
            # If query was all stopwords, then fallback_query would be empty
            reason_type = "no_results"

    return page_results, intent, reason_type
