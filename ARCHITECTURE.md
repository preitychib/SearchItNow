# Architecture (summary)

This repository implements a **Netflix-style movie search API**: hybrid **BM25 + dense vector** retrieval, fused with **Reciprocal Rank Fusion (RRF)**, plus rule-based **intent detection**, **Redis** caching, and **Postgres** query logging. Evaluation is driven by a golden query set and **MRR@10**.

For full technical documentation (problem statement, ByteByteGo-style parallels, per-component deep dives, alternatives, and engineering Q&A), see **[`doc/README.md`](doc/README.md)**.

---

## Problem this system solves

Users search for movies with **different intent shapes**:

| Query style | Example | What “good” looks like |
|-------------|---------|-------------------------|
| Navigational | `The Godfather` | Exact title at rank 1 |
| Exploratory | `astronaut stranded in space` | Semantically similar plot, not keyword overlap |
| Vague | `revenge` | Reasonable ranking among many weak matches |

Keyword-only search (BM25) excels at titles and rare tokens but struggles with paraphrases and mood. Pure vector search captures meaning but can miss exact titles. **Hybrid search** combines both and re-ranks by **rank position** (RRF), not incompatible raw scores.

---

## Runtime topology

```text
                         +------------------+
                         |  FastAPI (app)   |
                         +--------+---------+
                                  |
         +------------------------+------------------------+
         |                        |                        |
   +-----v------+           +-----v-----+           +------v------+
   | Elasticsearch |        |  Qdrant   |           |    Redis    |
   |  BM25 index   |        |  vectors  |           | result cache|
   +---------------+        +-----------+           +-------------+
                                  |
                           +------v------+
                           |  Postgres   |
                           | query_logs  |
                           +-------------+
```

**Source of truth for catalog text:** Elasticsearch `movies` index (loaded from Kaggle TMDB CSV).  
**Embeddings:** Qdrant `movies` collection (384-dim cosine, `all-MiniLM-L6-v2`).  
**Indexing is batch/offline** (`scripts/load_data.py`, `scripts/embed.py`) — not event-driven Kafka.

---

## Request path (`mode=auto`)

```text
GET /search?q=...
    → Redis cache lookup (300s TTL)
    → hybrid_search()
         → detect_intent()     [metadata for response; see doc for fusion note]
         → parallel: keyword_search (ES) + vector_search (Qdrant)
         → rrf() merge
         → optional zero-result BM25 fallback
    → fire-and-forget log to Postgres
    → JSON SearchResponse
```

`mode=keyword` and `mode=vector` bypass fusion and hit a single backend.

---

## API surface (implemented)

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/health` | Liveness |
| GET | `/search` | Search; `mode=auto\|keyword\|vector`, filters, `debug` |
| GET | `/autocomplete` | ES completion suggest on titles |
| GET | `/similar/{movie_id}` | Qdrant k-NN from stored movie vector |
| GET | `/metrics` | Aggregates from `query_logs` |
| GET | `/eval/run` | Run MRR@10 on `golden.json`, save JSON artifact |

There is **no** `POST /admin/index` endpoint; indexing is done via scripts.

---

## Key directories

| Path | Role |
|------|------|
| `app/search/` | BM25, vector, hybrid, RRF, router, autocomplete |
| `app/eval/` | `mrr.py`, `golden.json`, result artifacts |
| `app/logging/` | Async SQLAlchemy → Postgres |
| `scripts/` | Load, embed, verify, eval, compare |
| `doc/` | In-depth documentation and Q&A |

---

## Constraints (from project rules)

- Fusion: **RRF only** — no naive weighted sum of BM25 + cosine scores.
- Query routing: **rule-based heuristics** — no ML intent classifier.
- Embedding model: **all-MiniLM-L6-v2** (384 dimensions).
- Eval metric: **MRR@10** on golden set; benchmark changes.

---

## Known operational caveat

`load_data.py` currently indexes only the **first 5,000** cleaned CSV rows unless changed. Many blockbuster IDs in `golden.json` may be absent from ES/Qdrant, which tanks navigational eval and `/similar/{id}`. See `spec/EVAL_ROOT_CAUSE_ANALYSIS.md` (local, gitignored) or `doc/06-evaluation.md`.

---

## Documentation map

| Document | Contents |
|----------|----------|
| [doc/00-problem-and-vision.md](doc/00-problem-and-vision.md) | Why hybrid search exists |
| [doc/01-system-architecture.md](doc/01-system-architecture.md) | End-to-end design |
| [doc/08-bytebytego-parallels.md](doc/08-bytebytego-parallels.md) | Mapping Cococart / semantic-search article → this repo |
| [doc/09-design-alternatives.md](doc/09-design-alternatives.md) | Better / worse choices |
| [doc/10-engineering-qa.md](doc/10-engineering-qa.md) | Interview-style Q&A |
| [doc/COMPONENT_INDEX.md](doc/COMPONENT_INDEX.md) | Per-file what / why / how |