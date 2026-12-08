# System architecture (deep dive)

## Logical architecture

```mermaid
flowchart TB
    subgraph clients [Clients]
        UI[HTTP clients / Postman]
    end

    subgraph api [Application tier]
        FA[FastAPI app.main]
        R[Intent router]
        H[hybrid_search]
        RR[RRF fusion]
    end

    subgraph retrieval [Retrieval tier]
        ES[(Elasticsearch movies)]
        QD[(Qdrant movies)]
    end

    subgraph supporting [Supporting]
        RD[(Redis)]
        PG[(Postgres query_logs)]
    end

  UI --> FA
  FA --> RD
  FA --> H
  H --> R
  H --> ES
  H --> QD
  ES --> RR
  QD --> RR
  RR --> FA
  FA --> PG
```

## Physical deployment (local)

`docker-compose.yml` runs:

| Service | Image | Port | Responsibility |
|---------|-------|------|----------------|
| elasticsearch | ES 8.13 | 9200 | BM25, completion suggest |
| qdrant | latest | 6333 | Vector ANN |
| postgres | 16 | 5432 | Query logs, metrics SQL |
| redis | 7 | 6379 | Search response cache |

FastAPI runs **on the host** (or could be containerized later), reading `.env` for service URLs.

---

## Data architecture

### Two inverted views of the same catalog

| Store | Unit | Indexed text / vector | ID key |
|-------|------|------------------------|--------|
| Elasticsearch | JSON document | `title`, `overview`, `genres`, `year`, `title_suggest` | `movie_id` as `_id` |
| Qdrant | Point | 384-dim embedding of `title + " " + overview` | UUID derived from `movie_id`; payload holds `movie_id` |

There is **no** separate “item master” database for movies at query time. ES and Qdrant payloads are the hydration source for `SearchResult`.

### Consistency model

Indexing is **eventually consistent** only in the manual sense:

1. Run `load_data.py` (rebuild ES).
2. Run `embed.py` (read ES, upsert Qdrant).

If you update ES without re-embedding, vector search serves stale or missing movies. There is no version vector or index alias swap.

---

## Query modes

| `mode` | Code path | Fusion |
|--------|-----------|--------|
| `auto` | `hybrid_search` | RRF |
| `keyword` | `keyword_search` | None |
| `vector` | `vector_search` | None |

`detect_intent()` runs inside hybrid for **telemetry** (`intent_detected`, `matched_rule`). Today **RRF does not weight lists by `bm25_weight` / `vector_weight`** — both retrievers always run with equal fusion. That is an important gap documented in [04-hybrid-fusion-and-routing.md](04-hybrid-fusion-and-routing.md).

---

## Concurrency model

- FastAPI async endpoints.
- `hybrid_search` uses `asyncio.gather` for parallel ES + Qdrant.
- SentenceTransformer encode runs in a **thread pool** inside `vector_search` to avoid blocking the event loop.
- Postgres logging uses **fire-and-forget** `asyncio.create_task` — failures do not fail the search response.

---

## Security posture (current)

- Elasticsearch: `xpack.security.enabled=false` in Compose (dev only).
- No API authentication.
- CORS not customized in code.

For anything beyond local dev, enable ES security, secrets management, and auth on admin/eval endpoints.

---

## Failure modes

| Failure | Behavior |
|---------|----------|
| ES down at startup | Process exits (`os._exit(1)`) |
| Redis down at startup | Process exits |
| Qdrant error in vector search | Empty results, logged to stdout |
| Postgres log write fails | Logged at ERROR in query_logger |
| Cache hit | Skips retrieval; `reason_type=cache_hit` |

---

## Extension points

1. **Weighted RRF** or intent-gated retrieval (skip vector for pure navigational).
2. **Elasticsearch only** dense vectors (native `dense_vector`) to collapse stores — tradeoff: ops simplicity vs specialized ANN.
3. **Kafka + index workers** for incremental updates.
4. **Click logs → Metarank / LightGBM LTR** for re-ranking layer after RRF.