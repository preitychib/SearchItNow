# ByteByteGo semantic search article ↔ this project

Reference: *“Unlock Highly Relevant Search with AI”* (ByteByteGo newsletter) — Marcelo Wiermann on **semantic + full-text hybrid search**, indexing, querying, re-ranking, and tracking.

This doc maps each idea to what **this repository** has, partially has, or deliberately omits.

---

## Core ideas from the article

### 1. Semantic search

> Surface results by meaning, not just keywords.

| Article | This project |
|---------|--------------|
| Document embeddings | **Yes** — `all-MiniLM-L6-v2`, 384-d |
| Vector DB | **Yes** — Qdrant, cosine |
| Query embedding | **Yes** — same model at query time |
| Stored in ES dense field | **No** — vectors only in Qdrant |

**Verdict:** Full semantic retrieval path for movies.

---

### 2. Hybrid search

> Combine semantic and full-text because either alone may be insufficient.

| Article | This project |
|---------|--------------|
| ES full-text | **Yes** — BM25 `multi_match` |
| Qdrant semantic | **Yes** |
| Merge results | **Yes** — RRF |
| Heuristic “top 3 semantic + BM25” cold start | **No** |

**Verdict:** Hybrid implemented with a **research-grade fusion** (RRF) instead of a manual interleaving heuristic.

---

### 3. Indexing pipeline

> Source DB → queue → processors for FT index, semantic index, rank metadata.

| Article | This project |
|---------|--------------|
| Source of truth | CSV file (not MongoDB) |
| Kafka / queue | **No** — synchronous scripts |
| Full-text indexer | `load_data.py` |
| Semantic indexer | `embed.py` (reads ES, writes Qdrant) |
| Item ranking updater (Metarank) | **No** |
| Partial index safety | **No** — risk if only ES or only Qdrant updated |

**Verdict:** MVP batch indexing; **not** production incremental indexing.

---

### 4. Querying pipeline

> Search → re-rank → hydrate → cache → track impressions.

| Stage | Article | This project |
|-------|---------|--------------|
| Dual search | ES + Qdrant | **Yes** (parallel in hybrid) |
| Pre-filter (category, geo) | Yes | Partial — genre/year on keyword mode only |
| Re-rank (Metarank) | ML + heuristics | **RRF only** (no LTR) |
| Hydrate from item DB | Separate DB | **No** — payload in ES/Qdrant |
| Cache results | Yes, short TTL | **Yes** — Redis 300s |
| Track shown results to ranker | Yes | **No** |

**Verdict:** Query path matches **search + fuse + cache**; skips LTR and hydration.

---

### 5. Tracking and learn-to-rank

> Clicks → Kafka → Metarank → continuous improvement.

| Article | This project |
|---------|--------------|
| Click / impression events | **No** |
| Data lake / Segment | **No** |
| Metarank | **No** |
| Query logs | **Yes** — Postgres |

**Verdict:** Observability **foundation** without feedback loop.

---

### 6. Tool choices

| Tool | Article | This project |
|------|---------|--------------|
| Qdrant | Recommended | **Used** |
| Elasticsearch | Full-text | **Used** |
| OpenAI embeddings | Recommended for speed | **Self-hosted MiniLM** |
| Metarank | Re-ranking | **Not used** |
| Algolia NeuralSearch | Hosted alternative | **Not used** |

---

## What this project adds beyond the article MVP

1. **Intent router** — rule-based query typing (metadata + future weighted fusion).
2. **Explicit MRR@10 eval harness** with typed golden queries.
3. **Autocomplete** — ES completion suggester.
4. **Similar movies** — vector item-to-item API.
5. **Zero-result fallback** — stopword strip + fuzzy BM25.
6. **Project law:** RRF instead of score blending (documented in `fusion.py`).

---

## What the article has that you would add next

1. **Event-driven indexing** (Kafka + idempotent workers).
2. **Learn-to-rank** on click logs.
3. **Pre-filters** on vector branch (genre, year in Qdrant).
4. **Unified hosted search** (Algolia) for fastest POC.
5. **Impression logging** tied to result lists for offline training.

---

## One-paragraph interview answer

“This repo is a compact version of the ByteByteGo hybrid search story: Elasticsearch for BM25, Qdrant for MiniLM embeddings, Reciprocal Rank Fusion instead of Metarank, Redis for caching, and Postgres for query metrics. We skipped Kafka and click-through learning to ship a measurable MVP with MRR@10, but the extension path — behavioral re-ranking on top of RRF — is the same product arc the article describes.”