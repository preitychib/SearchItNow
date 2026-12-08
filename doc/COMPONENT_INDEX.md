# Component index — per-file reference

Each entry: **what**, **why**, **how**, and **related files**.

---

## Application core

### `app/main.py`

| | |
|--|--|
| **What** | FastAPI app: routes, Redis cache, startup checks, eval endpoint. |
| **Why** | Single HTTP entry for search UX and ops endpoints. |
| **How** | `mode` switches hybrid vs single retrieval; middleware adds timing header; cache `SETEX` 300s. |
| **Watch** | Cache hit skips query logging; no Qdrant startup ping. |

### `app/config.py`

| | |
|--|--|
| **What** | Pydantic settings from `.env`. |
| **Why** | Centralize service URLs and DB DSN. |
| **How** | `database_url` computed from `POSTGRES_DSN` for SQLAlchemy asyncpg. |

### `app/models/schemas.py`

| | |
|--|--|
| **What** | `SearchResult`, `SearchResponse`, `Intent` Pydantic models. |
| **Why** | API contract and internal typing. |
| **How** | `Intent` carries router weights not yet applied in fusion. |

---

## Search layer

### `app/search/bm25.py`

| | |
|--|--|
| **What** | Async Elasticsearch keyword search. |
| **Why** | Lexical retrieval path. |
| **How** | `multi_match`, pagination, optional explain, genre/year filters. |
| **Improve** | Phrase match, fix `genres` filter field, shared ES client. |

### `app/search/vector.py`

| | |
|--|--|
| **What** | Dense retrieval + similar movies. |
| **Why** | Semantic matching and recommendations. |
| **How** | MiniLM embed, `query_points`, scroll for similar. |
| **Improve** | Accurate `total_hits`, client reuse, startup model warm optional. |

### `app/search/hybrid.py`

| | |
|--|--|
| **What** | Parallel BM25 + vector, RRF, fallback. |
| **Why** | Default `mode=auto` behavior. |
| **How** | `asyncio.gather` → `rrf` → paginate → stopword fuzzy retry. |

### `app/search/fusion.py`

| | |
|--|--|
| **What** | RRF implementation (k=60). |
| **Why** | Score-safe merging; project mandate. |
| **How** | Sum `1/(k+rank)` per list; sort by fused score; explain in `explain_data`. |

### `app/search/router.py`

| | |
|--|--|
| **What** | Rule-based `detect_intent`. |
| **Why** | Query typing for telemetry and future gating. |
| **How** | Ordered regex/heuristic rules, mood/genre vocabularies. |
| **Gap** | Weights not consumed by `hybrid.py`. |

### `app/search/autocomplete.py`

| | |
|--|--|
| **What** | Title prefix suggestions. |
| **Why** | Netflix-style typeahead. |
| **How** | ES completion on `title_suggest`. |

---

## Logging and eval

### `app/logging/query_logger.py`

| | |
|--|--|
| **What** | Async Postgres logging + metrics SQL. |
| **Why** | Observability without blocking search. |
| **How** | SQLAlchemy async engine; `fire_and_forget_log_query` spawns task. |

### `app/eval/mrr.py`

| | |
|--|--|
| **What** | MRR@k, `run_eval` orchestration. |
| **Why** | Regression testing for ranking changes. |
| **How** | Injects async `search_fn`, writes `EvalResult`. |

### `app/eval/golden.json`

| | |
|--|--|
| **What** | Labeled evaluation queries. |
| **Why** | Ground truth for MRR. |
| **How** | JSON list of query, relevant_ids, query_type, notes. |

---

## Scripts

### `scripts/load_data.py`

| | |
|--|--|
| **What** | CSV → Elasticsearch bulk index. |
| **Why** | Build BM25 + autocomplete index. |
| **How** | Pandas clean, mappings, `bulk`, **head(5000)** cap. |

### `scripts/embed.py`

| | |
|--|--|
| **What** | ES → embeddings → Qdrant upsert. |
| **Why** | Semantic index; resume-friendly. |
| **How** | scan ES, batch encode 500, uuid5 point ids. |

### `scripts/verify_setup.py`

| | |
|--|--|
| **What** | Rich console health checks. |
| **Why** | One command before demos. |
| **How** | Async ping ES, Qdrant, Redis, asyncpg DSN. |

### `scripts/run_eval.py`

| | |
|--|--|
| **What** | Keyword MRR CLI, save JSON, optional PHASES update. |
| **Why** | Phase 2 baseline workflow. |
| **How** | Wraps `keyword_search` adapter + `run_eval`. |

### `scripts/compare_eval.py`

| | |
|--|--|
| **What** | Keyword vs vector vs hybrid comparison table. |
| **Why** | Visualize mode tradeoffs. |
| **How** | Loads cached keyword/vector JSON; always runs hybrid. |

### `scripts/generate_golden.py` (if present)

| | |
|--|--|
| **What** | Helper to build/extend golden sets. |
| **Why** | Scale eval beyond hand-authored queries. |
| **How** | See script docstring when maintaining. |

---

## Infrastructure

### `docker-compose.yml`

| | |
|--|--|
| **What** | ES, Qdrant, Postgres, Redis. |
| **Why** | Local production-like stack. |
| **How** | Bridge network `search-net`, named volumes. |

### `requirements.txt`

| | |
|--|--|
| **What** | Python dependencies. |
| **Why** | Reproducible env. |
| **How** | FastAPI, ES async, qdrant-client, sentence-transformers, etc. |
| **Improve** | Pin qdrant-client major version. |

### `.env.example`

| | |
|--|--|
| **What** | Template env vars. |
| **Why** | Onboarding without secrets. |

---

## Docs and meta

### `ARCHITECTURE.md`

Short summary + link to `doc/`.

### `PHASES.md`

Build phase checklist and MRR table.

### `README.md`

Quick start diagram and commands.

### `.cursorrules`

Agent constraints: RRF, MRR, no ML router, stack list.

---

## File dependency graph (simplified)

```text
main.py → hybrid.py → bm25.py, vector.py, fusion.py, router.py
main.py → query_logger.py → config.py
hybrid.py → fusion.py → schemas.py
embed.py → load_data output (ES)
run_eval.py → mrr.py → keyword_search
compare_eval.py → mrr.py + all search modes
```