# Hybrid fusion and intent routing

## Hybrid pipeline — `app/search/hybrid.py`

```text
query
  ├─► keyword_search(size = 3 × page_size)  ──┐
  └─► vector_search(size = 3 × page_size)  ──┼─► rrf() ─► slice page ─► results
```

`candidate_size = size * 3` over-fetches so RRF has overlap across lists — standard heuristic.

### Zero-result fallback

If fused page is empty:

1. Strip English stopwords (NLTK).
2. Retry `keyword_search` with `fuzziness=2`.
3. Set `reason_type` to `zero_result_fallback` or `no_results`.

This satisfies the project rule: **always handle zero-result fallback**.

---

## RRF — `app/search/fusion.py`

### Formula

For document \(d\) appearing at rank \(r_i\) in list \(i\):

\[
\text{RRF}(d) = \sum_i \frac{1}{k + r_i}
\]

Default \(k = 60\) per Cormack et al., SIGIR 2009.

### Why not weighted score sum?

BM25 scores are unbounded and corpus-dependent; cosine is often \([0,1]\). Adding \(0.7 \cdot s_{\text{vec}} + 0.3 \cdot s_{\text{bm25}}\) requires calibration and breaks across query types. **RRF uses ranks only** — intentionally parameter-light.

### Deduplication

Same `movie_id` in both lists accumulates contributions from both ranks. Documents in only one list can still win if rank is high enough.

### Debug mode

Enriches `explain_data` with `bm25_rank`, `vector_rank`, `rrf_score`, `matched_rule`.

---

## Intent router — `app/search/router.py`

Rule stack (first match wins):

| Rule | Trigger | Intent type | bm25 / vec weights* |
|------|---------|-------------|---------------------|
| 1 | Quotes in query | navigational | 0.9 / 0.1 |
| 2 | 1–2 title-case words | navigational | 0.8 / 0.2 |
| 3 | > 6 words | exploratory | 0.2 / 0.8 |
| 4 | Mood word | exploratory | 0.25 / 0.75 |
| 5 | Genre word | genre_based | 0.35 / 0.65 |
| 6 | default | balanced | 0.5 / 0.5 |

\*Weights are returned on the `Intent` model and exposed in API metadata.

### Important implementation gap

**`hybrid_search` does not apply `bm25_weight` / `vector_weight`.** It always runs full parallel retrieval and **unweighted RRF**.

Implications:

- Router is useful for **analytics and eval stratification** today.
- Product behavior does not yet “route” traffic the way comments in `router.py` suggest.
- **Improvement:** weighted RRF (scale contributions), or skip a retriever when weight ≈ 0, or use intent to set `candidate_size` asymmetrically.

This is a common mid-project state: instrumentation precedes behavior.

---

## Article: re-ranking layer

| Article | This repo |
|---------|-----------|
| Metarank learn-to-rank | Not present |
| “Top 3 semantic + rest BM25” cold start | Not present |
| RRF | **Yes** — simpler, no training data |

RRF is a strong **non-learned** fusion baseline. Metarank would sit **after** RRF if you add click logs.

---

## Mental model for interviews

**RRF** = democratic rank aggregation.  
**Intent router (future-weighted)** = query-dependent retrieval budget.  
**LTR** = second stage using behavioral features.