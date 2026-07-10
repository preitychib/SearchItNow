"""
app/search/fusion.py

Reciprocal Rank Fusion (RRF) as described in:
  Cormack, G. V., Clarke, C. L. A., & Buettcher, S. (2009).
  "Reciprocal rank fusion outperforms condorcet and individual rank learning methods."
  SIGIR '09. https://doi.org/10.1145/1571941.1572114

NOTE: This file intentionally implements ONLY unweighted RRF.
Weighted linear combination of scores is NOT implemented here because:
  1. Score scales differ across retrieval systems (BM25 scores are unbounded,
     cosine similarity is [0, 1]), making direct combination misleading without
     careful per-corpus calibration.
  2. Weighted sum requires tuning a mixing parameter that is brittle across query
     types and dataset shifts.
  3. The whole point of RRF is that it is parameter-free (beyond k) and normalises
     for score distribution differences by operating on ranks instead.
  If you later need score fusion, do it in a separate file after profiling.
"""

from collections import defaultdict
from typing import List

from app.models.schemas import SearchResult

# k=60 is the value used in the original Cormack et al. 2009 paper.
# Higher k reduces the penalty for lower-ranked documents across all lists,
# flattening the score distribution. The authors showed k=60 is robust across
# retrieval tasks without tuning.
RRF_K: int = 60


def rrf(
    ranked_lists: List[List[SearchResult]],
    k: int = RRF_K,
) -> List[SearchResult]:
    """Reciprocal Rank Fusion over multiple ranked result lists.

    Score for each document d:
        RRF(d) = Σ  1 / (k + rank_i(d))
                 i
    where rank_i(d) is the 1-based position of d in ranked list i.
    Documents that do not appear in a given list contribute 0 from that list.

    Parameters
    ----------
    ranked_lists:
        A list of ordered SearchResult lists.  Each inner list is the output
        of one retrieval system (e.g. BM25, dense vector), most-relevant first.
    k:
        Smoothing constant.  Defaults to 60 per Cormack et al. 2009.

    Returns
    -------
    list[SearchResult]
        Merged, deduplicated results sorted by RRF score descending.
        Each result's ``explain_data`` field is populated with:
            {
              "rrf_score": <float>,
              "source_scores": {<list_index>: {"rank": int, "original_score": float}},
            }
        so that callers can inspect each system's contribution.
    """
    # rrf_scores maps document id → accumulated RRF score
    rrf_scores: dict[str, float] = defaultdict(float)

    # source_contributions maps document id → per-list rank/score metadata
    source_contributions: dict[str, dict] = defaultdict(dict)

    # canonical holds the first-seen SearchResult object for each document id
    canonical: dict[str, SearchResult] = {}

    for list_idx, result_list in enumerate(ranked_lists):
        for rank, result in enumerate(result_list, start=1):  # ranks are 1-based
            doc_id = result.id
            contribution = 1.0 / (k + rank)
            rrf_scores[doc_id] += contribution

            source_contributions[doc_id][list_idx] = {
                "rank": rank,
                "original_score": result.score,
                "contribution": contribution,
            }

            # Keep the first-encountered SearchResult as the canonical record;
            # it carries title, overview, genres, year from whichever system
            # returned it first.
            if doc_id not in canonical:
                canonical[doc_id] = result

    # Build the fused result list sorted by RRF score descending
    fused: List[SearchResult] = []
    for doc_id, rrf_score in sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True):
        base = canonical[doc_id]
        fused.append(
            SearchResult(
                id=base.id,
                title=base.title,
                score=rrf_score,
                overview=base.overview,
                genres=base.genres,
                year=base.year,
                explain_data={
                    "rrf_score": rrf_score,
                    "source_scores": source_contributions[doc_id],
                },
            )
        )

    return fused
