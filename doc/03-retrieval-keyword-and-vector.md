# Retrieval: keyword (BM25) and vector

## Shared result model

Both retrievers return dicts shaped for the API layer:

```python
{"results": list[SearchResult], "total_hits": int, "query_time_ms": float}
```

`SearchResult` carries `id` (TMDB `movie_id`), `title`, `score`, `overview`, `genres`, `year`, optional `explain_data`.

---

## Keyword search — `app/search/bm25.py`

### Mechanism

Async Elasticsearch client runs a `bool` query:

- **must:** `multi_match` on `title^2` and `overview`, `english` analyzer, `fuzziness` (default `AUTO`).
- **filter:** optional `genre`, `year_from`, `year_to`.

Title boost (`^2`) nudges navigational behavior without a dedicated `match_phrase` clause.

### Strengths

- Fast inverted index.
- Strong when query tokens appear in title.
- Filters (when field names are correct) narrow genre/year.

### Weaknesses (current implementation)

1. **No phrase / exact title channel** — `The Dark Knight` can match any “Knight” title if 155 is missing from index.
2. **Fuzziness on all queries** — can hurt precision on short titles.
3. **Genre filter bug risk** — code uses `genres.keyword` but mapping defines `genres` as `keyword` only → filter may be ineffective in ES 8.

### When to use `mode=keyword`

Debugging BM25, A/B against hybrid, eval `mode=keyword` in MRR harness.

---

## Vector search — `app/search/vector.py`

### Mechanism

1. Load bi-encoder once at import: `all-MiniLM-L6-v2`.
2. `embed_query_async(query)` via thread pool.
3. `AsyncQdrantClient.query_points(collection="movies", query=vector, limit, offset)`.
4. Map hits to `SearchResult` using payload fields.

**API note:** `qdrant-client` ≥ 1.18 uses `query_points`, not deprecated `search`.

### Similar movies — `get_similar_movies`

1. `scroll` with payload filter `movie_id == {id}`, `with_vectors=True`.
2. Use that vector as query; `must_not` same `movie_id`.
3. Return top `size` neighbors.

Returns 404 at API layer when step 1 finds no point — usually **movie not in Qdrant**.

### Strengths

- Paraphrase and exploratory queries.
- Item-to-item recommendations without a second model.

### Weaknesses

- **total_hits** uses collection point count, not query-specific relevance count — misleading for pagination UX.
- New ES connection per request in bm25; new Qdrant client per vector call — connection overhead at scale.
- Embeddings lack structured metadata (actors, tags).

---

## Retrieval comparison table

| Dimension | BM25 | Dense vector |
|-----------|------|----------------|
| Index | ES inverted | Qdrant HNSW |
| Scoring | TF-IDF family | Cosine similarity |
| Exact title | Good (if doc exists) | Moderate |
| Paraphrase | Poor | Good |
| OOV tokens | Weak | Better |
| Filters | Native in ES | Qdrant payload filters (not wired in main search) |

---

## Article alignment

The article’s **query encoding** step matches this repo: same encoder family at index and query time for vectors.

The article’s **pre-filtering** (category, geo) has partial analog here: BM25 supports genre/year filters on `mode=keyword` only, not on hybrid `auto`.