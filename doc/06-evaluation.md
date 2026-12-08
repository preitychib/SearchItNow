# Evaluation harness

## Metric: MRR@10

**Mean Reciprocal Rank** at cutoff 10:

For each query, find the rank \(r\) of the first **relevant** document ID in the top 10 results. Score \(1/r\), or 0 if none.

\[
\text{MRR@10} = \frac{1}{|Q|} \sum_i \text{RR}_i
\]

Implemented in `app/eval/mrr.py` with dataclasses `QueryEvalResult`, `EvalResult`.

### Why MRR for this project

- Golden set has explicit relevant IDs (often one, sometimes many).
- Navigational queries expect rank 1 → RR = 1.0.
- Sensitive to **first hit** — appropriate for search UX.

**Alternatives not used:** nDCG@10 (needs graded relevance), Precision@k (ignores rank depth).

---

## Golden set — `app/eval/golden.json`

~41 queries labeled with:

- `query_type`: navigational, exploratory, vague, genre_combo, actor_director
- `relevant_ids`: TMDB-style string ids
- `notes`: human rationale

**Requirement:** every `relevant_id` must exist in ES and Qdrant for eval to be meaningful.

Also present: `golden_local_5k.json` (in-corpus slice), `golden_smoke.json`, `golden_generated.json` (see scripts).

**Baseline and before/after regression:** [12-eval-baseline-and-regression.md](12-eval-baseline-and-regression.md).

---

## Running eval

| Entry | Command |
|-------|---------|
| CLI keyword | `python scripts/run_eval.py` |
| Three-way compare | `python scripts/compare_eval.py` |
| HTTP | `GET /eval/run?mode=auto\|keyword\|vector` |

Artifacts: `app/eval/results/{timestamp}_{commit\|suffix}.json` (gitignored).

`compare_eval.py` caches latest keyword/vector JSON on disk; **hybrid always re-runs** — stale vector files can mislead comparisons.

---

## Interpreting poor scores

Documented root causes (local spec `spec/EVAL_ROOT_CAUSE_ANALYSIS.md`):

1. **57% of golden relevant IDs missing** from 5k index slice.
2. **Historical vector eval** with broken Qdrant API → 0.0 MRR.
3. BM25 lacks phrase boost for titles.
4. Hybrid beats broken vector but may trail keyword on navigational when vector adds noise.

**Healthy eval workflow:**

```bash
# After full re-index
python scripts/verify_setup.py
python scripts/run_eval.py
python scripts/compare_eval.py  # delete stale *vector.json if needed
```

---

## PHASES.md

Tracks phase checkboxes and MRR table for keyword / vector / hybrid baselines. Updated optionally by eval scripts after user confirmation.