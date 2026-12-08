# API, cache, and observability

## `app/main.py` — FastAPI application

### Lifecycle

**Startup:**

1. Ping Elasticsearch — fail hard if unavailable.
2. `init_db()` — create `query_logs` table if missing.
3. Connect Redis — fail hard if unavailable.

Qdrant is **not** checked at startup; vector failures surface per request.

### `GET /search`

**Parameters:**

| Param | Role |
|-------|------|
| `q` | Query string |
| `page`, `size` | Pagination |
| `mode` | `auto`, `keyword`, `vector` |
| `genre`, `year_from`, `year_to` | Keyword filters only |
| `debug` | ES explain + hybrid fusion metadata |

**Cache key:** full parameter tuple including `debug`. TTL **300 seconds** via `SETEX`.

**Cache semantics:**

- Only caches non-empty `response.results` (empty results are not cached).
- Cache hit bypasses retrieval and logging path still... actually fire_and_forget still runs on miss only - on cache hit it returns early before logging. Check main.py - cache hit returns before log_query. So **cache hits are under-reported in metrics**.

**Response fields:** `mode_used`, `intent_detected`, `matched_rule`, `reason_type`, `cache_hit`, `query_time_ms`.

### Other endpoints

- **`/autocomplete`** — ES completion suggester.
- **`/similar/{movie_id}`** — Qdrant k-NN; 404 if no vector.
- **`/metrics`** — SQL aggregates over `query_logs`.
- **`/eval/run`** — synchronous full golden eval (can be slow).

---

## Logging — `app/logging/query_logger.py`

### Schema `query_logs`

| Column | Purpose |
|--------|---------|
| query | Raw query text |
| mode | keyword / hybrid / vector |
| intent | From router (hybrid only) |
| result_count | Hit count returned |
| latency_ms | Client-measured |
| reason_type | normal, cache_hit, fallback, etc. |
| cache_hit | Boolean |
| created_at | Timestamp |

### Design choices

- **async SQLAlchemy** + asyncpg via `database_url` derived from `POSTGRES_DSN`.
- **Fire-and-forget** logging so Postgres slowness does not block search.
- Errors logged at ERROR level only — silent drop from user perspective.

### Metrics endpoint queries

- Cache hit rate (1h)
- Zero result rate (24h)
- Latency percentiles p50/p95/p99
- Top queries (7d)

This is a **minimal internal dashboard**, not Metarank or a data lake.

---

## Article: tracking and feedback loop

| Article tracking | This repo |
|------------------|-----------|
| Clicks, likes → Kafka | **Not implemented** |
| Metarank feedback | **Not implemented** |
| Query logs | **Yes** — Postgres |
| Session metadata for LTR | **No** |

You have the **hook** (query_logs) to build toward LTR later.

---

## Caching vs article “hydrate + cache”

Article caches **hydrated item lists** after re-ranking. This repo caches **serialized `SearchResponse` JSON** including embedded movie fields — no separate hydration step because payloads already contain display fields.

**Suboptimal:** cache key includes raw query string case-sensitivity — `Batman` vs `batman` = two entries.

**Better:** normalize query for cache key; use canonical lowercasing or hash.