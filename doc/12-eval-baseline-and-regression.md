# Eval baseline, isolated checks, and before/after regression

Living reference for **MRR@10** on the hybrid engine (`mode=auto`). Use it to benchmark retrieval changes **in isolation** and to avoid conflating **index coverage** with **ranking quality**.

Related: [06-evaluation.md](06-evaluation.md), [02-indexing-and-embeddings.md](02-indexing-and-embeddings.md).

---

## Corpus profiles (do not mix metrics)

| Profile | Index | Golden file | Queries | When to use |
|---------|-------|-------------|---------|-------------|
| **`local_5k`** | First 5k cleaned CSV rows | `app/eval/golden_local_5k.json` | 29 | Fast local dev; labels guaranteed in slice |
| **`full`** | Entire cleaned CSV | `app/eval/golden.json` | 41 | After full `load_data` + `embed` (~45–120 min CPU) |

**Rule:** Always record `corpus_profile`, `golden_path`, and `index_limit` in the eval JSON. Comparing `0.24` (full golden on 5k index) to `0.33` (local golden) is invalid — the former includes **12 queries with zero in-corpus labels**.

```bash
# Coverage gate (run before trusting MRR)
python scripts/verify_golden_coverage.py --corpus local_5k

# Full suite
curl -s "http://localhost:8000/eval/run?mode=auto&corpus=local_5k" | jq '.mrr_at_10, .corpus_profile, .query_count'

# CLI alternatives
python scripts/compare_eval.py --corpus local_5k
python scripts/run_eval.py --corpus local_5k   # keyword-only
```

---

## Snapshot baseline (2026-12-01, hybrid, `local_5k`)

| Metric | Value |
|--------|------:|
| **MRR@10** | **0.3348** |
| Queries | 29 |
| Zero-result queries | 0 |
| Avg latency | ~203 ms |
| Prior misleading score | ~0.237 on **41-query** `golden.json` with **5k index** |

### MRR by `query_type` (derived from same run)

| `query_type` | Queries | Sum RR | Type MRR |
|--------------|--------:|-------:|---------:|
| navigational | 6 | 5.50 | **0.917** |
| actor_director | 6 | 3.17 | **0.528** |
| exploratory | 5 | 0.74 | **0.149** |
| genre_combo | 5 | 0.20 | **0.040** |
| vague | 7 | 0.10 | **0.014** |

**Takeaway:** Hybrid is strong on **title navigational** and moderate on **person-in-overview** queries; weak on **vague**, **genre combo**, and **plot paraphrase**.

---

## Per-query regression matrix (`local_5k`)

Use as **before/after** rows. `Target id` is the primary label from golden (`relevant_ids[0]` when multiple).

| Query | Type | RR | 1st hit rank | Target id | Retrieved #1 | Failure / note |
|-------|------|---:|-------------:|----------:|--------------:|----------------|
| Pulp Fiction | navigational | 1.0 | 1 | 680 | 680 | — |
| Schindler's List | navigational | 1.0 | 1 | 424 | 424 | — |
| The Godfather | navigational | 0.5 | 2 | 238 | 240 | Sequel / part confusion; no phrase boost on title |
| Fight Club | navigational | 1.0 | 1 | 550 | 550 | — |
| Forrest Gump | navigational | 1.0 | 1 | 13 | 13 | — |
| The Silence of the Lambs | navigational | 1.0 | 1 | 274 | 274 | — |
| innocent man unjustly imprisoned… | exploratory | 0.0 | — | 278 | 29185 | Shawshank missed; vector + BM25 overview gap |
| animated toys secretly come alive… | exploratory | 0.167 | 6 | 862 | 1694 | Toy Story in tail of top 10 |
| hacker learns… simulation… | exploratory | 0.333 | 3 | 603 | 10428 | Matrix at rank 3 |
| veteran boxer seeks redemption… | exploratory | 0.1 | 10 | 1366 | 19348 | Edge of top 10 |
| man loses memory… wife's killer | exploratory | 0.143 | 7 | 77 | 10835 | Memento at rank 7 |
| time travel | vague | 0.0 | — | 105* | 438108 | Multi-relevant; none in top 10 |
| heist | vague | 0.0 | — | 680* | 11088 | In-corpus labels exist; RRF noise |
| revenge | vague | 0.0 | — | 680* | 27197 | Same |
| dystopia | vague | 0.1 | 10 | 603* | 9659 | Matrix only at rank 10 |
| betrayal | vague | 0.0 | — | 238* | 29193 | Same |
| love story | vague | 0.0 | — | 597 | 9062 | Titanic not surfaced |
| identity | vague | 0.0 | — | 550* | 1727 | Same |
| dark comedy crime thriller | genre_combo | 0.0 | — | 680* | 281289 | Genres not in BM25 fields |
| sci-fi space opera epic | genre_combo | 0.0 | — | 11* | 20115 | Same |
| psychological thriller serial killer FBI | genre_combo | 0.0 | — | 274* | 9717 | Silence not in top 10 |
| animated family adventure talking animals | genre_combo | 0.0 | — | 862* | 46929 | Same |
| biographical war drama Holocaust | genre_combo | 0.2 | 5 | 424 | 26949 | Schindler at rank 5 |
| romantic period drama ocean disaster | genre_combo | 0.0 | — | 597 | 30943 | Titanic miss |
| Christopher Nolan complex nonlinear thriller | actor_director | 1.0 | 1 | 27205* | 77 | Any of {27205,155,77}; Memento wins |
| Quentin Tarantino nonlinear crime anthology | actor_director | 0.167 | 6 | 680 | 10354 | Pulp at rank 6 |
| Steven Spielberg World War II true story | actor_director | 1.0 | 1 | 424 | 424 | — |
| Tom Hanks stranded alone isolated | actor_director | 0.0 | — | 4147* | 80713 | Cast not indexed; overview match fails |
| Brad Pitt underground fighting… | actor_director | 1.0 | 1 | 550 | 550 | — |

\*Multiple `relevant_ids` in golden; MRR uses **first** matching id in top 10.

---

## Queries dropped on `local_5k` (not in 29-query set)

These remain in `golden.json` for **`corpus=full`** only. Do not expect non-zero RR on 5k index:

- The Dark Knight (`155`), Inception (`27205`)
- Exploratory: mind-bending heist, astronaut, Mad Max, Spotlight, Revenant, 1917
- Vague: survival (all labels out of slice)
- Genre: superhero vigilante Gotham
- Actor: DiCaprio wilderness, Meryl Streep

Re-run `python scripts/build_golden_local.py` after changing `golden.json` or cleaning rules.

---

## Isolated evaluation (single datapoint)

Use when debugging **one fix** without noise from the full 29-query run.

### HTTP search (hybrid path)

```bash
# Navigational control — should stay RR=1
curl -s "http://localhost:8000/search?q=Pulp+Fiction&mode=auto&size=10" | jq '.results[:3] | .[].id'

# Godfather — target 238 at rank 1 (currently 240)
curl -s "http://localhost:8000/search?q=The+Godfather&mode=auto&size=10&debug=true" | \
  jq '.results[:5] | .[] | {id, title, explain: .explain_data}'

# Shawshank paraphrase — target 278 anywhere in top 10
curl -s "http://localhost:8000/search?q=innocent+man+unjustly+imprisoned&mode=auto&size=10" | \
  jq '[.results[].id] | index("278") // "miss"'

# Genre combo — target 597
curl -s "http://localhost:8000/search?q=romantic+period+drama+ocean+disaster&mode=auto&size=10" | \
  jq '.results[:10] | .[].id'
```

### Single-query MRR (Python)

```python
from app.eval.mrr import reciprocal_rank

retrieved = ["240", "238", ...]  # paste from API
relevant = ["238"]
assert reciprocal_rank(retrieved, relevant, k=10) == 0.5  # example before fix
```

### Mode isolation (keyword vs vector vs hybrid)

```bash
python scripts/compare_eval.py --corpus local_5k
```

Compare per-query columns: if **keyword** beats **hybrid**, vector list is likely hurting navigational (unweighted RRF).

### Router isolation (no ES)

```python
from app.search.router import detect_intent

assert detect_intent("The Dark Knight").type == "navigational"  # fails today: mood rule "dark"
```

---

## High-value test cases (visit before & after every retrieval change)

Prioritized by **impact on type MRR** and **clarity of pass/fail**.

| ID | Query | Assert | Baseline RR | Primary fix area |
|----|-------|--------|------------:|----------------|
| T1 | `The Godfather` | `238` rank 1 | 0.5 | BM25 `match_phrase` on title |
| T2 | `Pulp Fiction` | `680` rank 1 | 1.0 | Regression guard |
| T3 | innocent man unjustly imprisoned… | `278` in top 10 | 0.0 | Embeddings + vector weight |
| T4 | hacker learns… simulation… | `603` rank 1 | 0.333 | RRF / candidate depth |
| T5 | `romantic period drama ocean disaster` | `597` in top 10 | 0.0 | Genres in index + BM25 |
| T6 | `psychological thriller serial killer FBI` | `274` in top 10 | 0.0 | Genres + overview |
| T7 | `heist` | any of {680,161} in top 10 | 0.0 | Vague query policy (may stay hard) |
| T8 | Tom Hanks stranded alone isolated | `13` or `4147` in top 10 | 0.0 | Cast/crew or accept as known gap |
| T9 | `The Dark Knight` | `155` rank 1 | N/A local | Full corpus + router mood bug |
| T10 | `Inception` | `27205` rank 1 | N/A local | Full corpus + title BM25 |

**Automated unit tests today:** `tests/test_corpus_profile.py` (paths only). Add `tests/test_router_navigational.py` and `tests/test_mrr_reciprocal_rank.py` when fixing T1/T9.

---

## Root causes (analysis summary)

| Layer | Issue | Affects |
|-------|--------|---------|
| **Index** | `head(5000)` CSV order (fixed for local via profile) | Full golden on 5k index |
| **BM25** | No title phrase / exact channel; `genres` not searched | T1, T5–T6, genre_combo |
| **BM25** | `fuzziness: AUTO` on short queries | Title ambiguity |
| **Fusion** | Intent `bm25_weight` / `vector_weight` not applied | Navigational noise from vector |
| **Router** | Mood word `dark` before title heuristics | The Dark Knight on full corpus |
| **Vectors** | `title + overview` only; MiniLM-L6-v2 | T3, exploratory |
| **Data** | No cast/crew index | T8, actor_director |
| **Metric** | Vague queries, multiple relevant ids | Low type MRR by design |

---

## Action backlog (benchmark each on `local_5k`)

| # | Action | Files (typical) | Expected signal |
|---|--------|-----------------|-----------------|
| A1 | Title `dis_max`: `match_phrase` on `title` + existing `multi_match` | `app/search/bm25.py` | T1 ↑; navigational MRR → 1.0 |
| A2 | Index searchable `genres` (text or join field) | `load_data.py`, `bm25.py` | T5, T6, genre_combo MRR |
| A3 | Intent-weighted RRF contributions | `fusion.py`, `hybrid.py` | T2 stable; T3/T4 exploratory |
| A4 | Router: title-like patterns before mood words | `router.py` | T9 when on full corpus |
| A5 | Increase RRF candidate pool (`size * 3` → `* 5`) | `hybrid.py` | T4, borderline rank 10–15 |
| A6 | Full re-index + `corpus=full` eval | ops | 41-query headline MRR |
| A7 | Optional cross-encoder rerank top 50 | new module | exploratory / genre |

**Project rule:** After A1–A5, always run:

```bash
curl -s "http://localhost:8000/eval/run?mode=auto&corpus=local_5k" | jq '.mrr_at_10'
```

Save artifact under `app/eval/results/` and diff `per_query_results` for rows in the regression matrix above.

---

## Before / after checklist

1. `python scripts/verify_golden_coverage.py --corpus local_5k` → exit 0  
2. Note commit hash and baseline `mrr_at_10` (this doc: **0.3348**)  
3. Run isolated **T1–T4** HTTP checks; paste top-3 ids into PR notes  
4. Apply one logical change (A1–A5 scope)  
5. Re-run full `local_5k` eval; compare **per-query** RR, not only aggregate  
6. Ensure **T2** (Pulp Fiction) still 1.0 — no navigational regression  
7. If index mapping changed: re-run `load_data.py` + `embed.py` for affected slice  

---

## Full-corpus golden (`corpus=full`)

After A6, repeat this doc’s matrix for **41 queries** and add navigational rows for **The Dark Knight** and **Inception**. Target: both `/_doc/155` and `/_doc/27205` exist in ES before interpreting those RR values.

```bash
curl -s localhost:9200/movies/_doc/155 | jq .found
curl -s localhost:9200/movies/_doc/27205 | jq .found
curl -s "http://localhost:8000/eval/run?mode=auto&corpus=full" | jq '.mrr_at_10, .query_count'
```