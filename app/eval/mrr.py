"""
MRR (Mean Reciprocal Rank) evaluation module.

MRR@K Formula
-------------
Given a set of Q queries, for each query i:
  - Retrieve the top-K results as an ordered list of document IDs.
  - Find the rank r_i of the first relevant document within those K results.
    If no relevant document appears in the top K, the reciprocal rank is 0.
  - Reciprocal Rank (RR) for query i = 1 / r_i   (or 0 if no hit in top K)

MRR@K = (1 / Q) * sum(RR_i for i in 1..Q)

Example:
  retrieved = ["A", "B", "C", "D"]
  relevant  = {"C"}
  K = 10
  First relevant doc "C" appears at rank 3 → RR = 1/3 ≈ 0.333

A perfect MRR@10 of 1.0 means every query's first relevant result
was ranked #1. An MRR of 0.5 means it was ranked #2 on average.
"""

import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, List, Optional


@dataclass
class QueryEvalResult:
    """Evaluation outcome for a single golden query."""

    query: str
    query_type: str
    reciprocal_rank: float
    first_relevant_rank: Optional[int]  # None if no relevant doc found in top-K
    retrieved_ids: List[str]
    relevant_ids: List[str]
    latency_ms: float


@dataclass
class EvalResult:
    """Aggregated evaluation result over the full golden set.

    Attributes
    ----------
    mrr_at_10:
        Mean Reciprocal Rank at cut-off K=10 across all queries.
    per_query_results:
        Individual QueryEvalResult for each golden query.
    zero_result_count:
        Number of queries that returned zero documents from the engine.
    avg_latency_ms:
        Average per-query search latency in milliseconds.
    mode:
        The search mode used (e.g. "keyword", "vector", "hybrid").
    timestamp:
        ISO-8601 UTC timestamp of when the evaluation run completed.
    corpus_profile:
        Corpus slice the golden set targets (``local_5k`` or ``full``).
    golden_path:
        Path to the golden JSON file used for this run.
    index_limit:
        Row cap used when building the ``local_5k`` slice; ``None`` for full corpus.
    query_count:
        Number of queries evaluated (equals len(per_query_results)).
    """

    mrr_at_10: float
    per_query_results: List[QueryEvalResult]
    zero_result_count: int
    avg_latency_ms: float
    mode: str
    timestamp: str
    corpus_profile: str = "full"
    golden_path: str = ""
    index_limit: Optional[int] = None
    query_count: int = 0


def reciprocal_rank(
    retrieved_ids: List[str],
    relevant_ids: List[str],
    k: int = 10,
) -> float:
    """Compute the Reciprocal Rank for a single query.

    Scans the first *k* entries of *retrieved_ids* in order and returns
    ``1 / rank`` at the position of the first document that appears in
    *relevant_ids*.  Returns ``0.0`` when no relevant document is found
    within the top-k cut-off.

    Parameters
    ----------
    retrieved_ids:
        Ordered list of document IDs returned by the search engine,
        most relevant first.  Only the first *k* entries are considered.
    relevant_ids:
        Collection of document IDs that are considered relevant for this
        query.  Order does not matter; membership is checked via a set.
    k:
        Cut-off rank.  Documents beyond position *k* are ignored.

    Returns
    -------
    float
        A value in [0.0, 1.0].  ``1.0`` means the very first retrieved
        document was relevant; ``0.0`` means no relevant document appeared
        in the top-k results.

    Examples
    --------
    >>> reciprocal_rank(["A", "B", "C"], ["C"], k=10)
    0.3333333333333333
    >>> reciprocal_rank(["A", "B", "C"], ["A"], k=10)
    1.0
    >>> reciprocal_rank(["A", "B", "C"], ["Z"], k=10)
    0.0
    """
    relevant_set = set(relevant_ids)
    for rank, doc_id in enumerate(retrieved_ids[:k], start=1):
        if doc_id in relevant_set:
            return 1.0 / rank
    return 0.0


def compute_mrr(
    all_retrieved: List[List[str]],
    all_relevant: List[List[str]],
    k: int = 10,
) -> float:
    """Compute Mean Reciprocal Rank at cut-off *k* over a set of queries.

    MRR@K is the arithmetic mean of the Reciprocal Rank scores for every
    query in the evaluation set:

        MRR@K = (1 / |Q|) * Σ RR_i(K)   for i = 1 … |Q|

    Parameters
    ----------
    all_retrieved:
        One ordered list of retrieved document IDs per query.
    all_relevant:
        One list of relevant document IDs per query, aligned with
        *all_retrieved* by index.
    k:
        Rank cut-off applied uniformly to every query.

    Returns
    -------
    float
        MRR@K in [0.0, 1.0].  Returns ``0.0`` when the input lists are
        empty.

    Raises
    ------
    ValueError
        When *all_retrieved* and *all_relevant* have different lengths.
    """
    if len(all_retrieved) != len(all_relevant):
        raise ValueError(
            f"all_retrieved ({len(all_retrieved)} queries) and "
            f"all_relevant ({len(all_relevant)} queries) must have the same length."
        )
    if not all_retrieved:
        return 0.0

    total_rr = sum(
        reciprocal_rank(retrieved, relevant, k)
        for retrieved, relevant in zip(all_retrieved, all_relevant)
    )
    return total_rr / len(all_retrieved)


async def run_eval(
    search_fn: Callable,
    golden_path: str,
    mode: str = "keyword",
    k: int = 10,
    corpus_profile: str = "full",
    index_limit: Optional[int] = None,
) -> EvalResult:
    """Run MRR@K evaluation against a golden query set.

    Loads golden queries from *golden_path*, calls *search_fn* for each
    one, collects the ranked IDs, and computes MRR@K together with
    auxiliary diagnostics (zero-result count, average latency).

    Parameters
    ----------
    search_fn:
        An async callable with signature ``async (query: str) ->
        list[str]``, where the returned list contains document IDs in
        ranked order (most relevant first).  The caller is responsible
        for binding any additional parameters (page size, filters, etc.)
        via ``functools.partial`` or a wrapper closure before passing the
        function here.
    golden_path:
        Path to a JSON file containing a list of golden query objects.
        Each object must have at minimum the keys ``"query"``,
        ``"relevant_ids"``, and ``"query_type"``.
    mode:
        Label for the search mode under evaluation (e.g. ``"keyword"``,
        ``"vector"``, ``"hybrid"``).  Stored in the returned
        :class:`EvalResult` for traceability.
    k:
        Rank cut-off for MRR computation.  Defaults to ``10``.

    Returns
    -------
    EvalResult
        Aggregated evaluation metrics and per-query breakdowns.
    """
    with open(golden_path, "r", encoding="utf-8") as fh:
        golden_queries = json.load(fh)

    per_query_results: List[QueryEvalResult] = []
    zero_result_count = 0
    total_latency_ms = 0.0

    for entry in golden_queries:
        query: str = entry["query"]
        relevant_ids: List[str] = entry["relevant_ids"]
        query_type: str = entry.get("query_type", "unknown")

        t0 = time.perf_counter()
        retrieved_ids: List[str] = await search_fn(query)
        latency_ms = (time.perf_counter() - t0) * 1000.0

        total_latency_ms += latency_ms

        if not retrieved_ids:
            zero_result_count += 1

        rr = reciprocal_rank(retrieved_ids, relevant_ids, k)

        # Determine the 1-based rank of the first relevant document, if any.
        relevant_set = set(relevant_ids)
        first_relevant_rank: Optional[int] = None
        for rank, doc_id in enumerate(retrieved_ids[:k], start=1):
            if doc_id in relevant_set:
                first_relevant_rank = rank
                break

        per_query_results.append(
            QueryEvalResult(
                query=query,
                query_type=query_type,
                reciprocal_rank=rr,
                first_relevant_rank=first_relevant_rank,
                retrieved_ids=retrieved_ids[:k],
                relevant_ids=relevant_ids,
                latency_ms=latency_ms,
            )
        )

    all_retrieved = [r.retrieved_ids for r in per_query_results]
    all_relevant = [r.relevant_ids for r in per_query_results]
    mrr = compute_mrr(all_retrieved, all_relevant, k)

    avg_latency_ms = total_latency_ms / len(golden_queries) if golden_queries else 0.0

    return EvalResult(
        mrr_at_10=mrr,
        per_query_results=per_query_results,
        zero_result_count=zero_result_count,
        avg_latency_ms=avg_latency_ms,
        mode=mode,
        timestamp=datetime.now(timezone.utc).isoformat(),
        corpus_profile=corpus_profile,
        golden_path=golden_path,
        index_limit=index_limit,
        query_count=len(per_query_results),
    )
