# Indexing and embeddings

## Overview

Indexing is **offline** and **batch-oriented**, unlike the ByteByteGo article’s Kafka fan-out to ES, Qdrant, and Metarank.

```text
movies_metadata.csv
       │
       ▼
  load_data.py  ──► Elasticsearch index "movies"
       │
       ▼
   embed.py      ──► Qdrant collection "movies"
```

---

## Stage 1: `scripts/load_data.py`

### What it does

1. Reads `data/movies_metadata.csv` with pandas.
2. **Cleans** rows:
   - Drops invalid `id` values (corrupted rows in Kaggle dump).
   - Requires `title`, `overview`, `genres`, `release_date`.
   - Parses genres from Python-literal or JSON strings.
   - Derives integer `year`.
3. Creates ES index `movies` with mappings:
   - `title`, `overview`: `text`, `english` analyzer
   - `genres`: `keyword`
   - `year`: `integer`
   - `movie_id`: `keyword`
   - `title_suggest`: `completion` (autocomplete)
4. Bulk-indexes documents with `_id = movie_id`.

### Why these field types

- **english analyzer**: stopword removal + stemming for recall on overviews.
- **keyword genres**: exact filter terms (when filters work).
- **completion**: prefix suggestions for UX.

### Critical limitation

```python
documents = df.head(5000).to_dict(orient="records")
```

Only the **first 5,000** surviving rows enter the index. Row order follows CSV order, **not popularity**. Blockbusters with high TMDB ids (e.g. `155` The Dark Knight) are often **excluded**.

**Fix:** index full `df`, or `ensure_ids(golden relevant_ids)`.

### Why Elasticsearch holds no vectors

Project convention: lexical search in ES, ANN in Qdrant. ES 8 can store `dense_vector`, but this stack keeps concerns separated for teaching clarity.

---

## Stage 2: `scripts/embed.py`

### What it does

1. Loads `SentenceTransformer("all-MiniLM-L6-v2")` — **384-dimensional** embeddings, cosine distance in Qdrant.
2. Ensures Qdrant collection `movies` exists (`VectorParams(size=384, distance=COSINE)`).
3. **Resume support**: scrolls Qdrant for existing `movie_id` payloads; skips already embedded.
4. **Scans** all documents from ES (`elasticsearch.helpers.scan`).
5. For each movie: `text = title + " " + overview` → `model.encode` batch (500) → `upsert` points.

### Point IDs

Qdrant requires UUID or integer point ids. The script uses:

```python
uuid.uuid5(NAMESPACE_DNS, f"movie_{movie_id}")
```

Stable across re-runs; decoupled from TMDB id in the vector index primary key.

### Why title + overview

Matches query-time encoding in `vector_search`: same string construction keeps train/serve symmetry for bi-encoder retrieval.

**Not included:** cast, crew, keywords, posters — limits actor/director golden queries to whatever appears in overview text.

### Encoder choice

| Option | This project | Article alternative |
|--------|--------------|---------------------|
| Self-hosted | all-MiniLM-L6-v2 | Same class of model |
| Cloud API | Not used | OpenAI `text-embedding-ada-002` |

MiniLM is smaller and CPU-friendly; quality is lower than larger models (`bge-large`, E5) but fine for demos.

---

## Indexing vs article “three processors”

| Article component | This repo |
|-------------------|-----------|
| Full-text indexer | `load_data.py` |
| Semantic indexer | `embed.py` |
| Ranking metadata updater | **Not implemented** |
| Kafka topic | **Not implemented** |
| Source-of-truth DB | CSV file (not MongoDB) |

**Suboptimal:** direct scripting is fine for MVP; **optimal at scale:** change-data-capture → queue → idempotent workers.

---

## Operational commands

```bash
python scripts/load_data.py    # Wipes and rebuilds ES index
python scripts/embed.py        # Incremental upsert to Qdrant
python scripts/verify_setup.py # Health checks
```

After `load_data.py`, always rerun or continue `embed.py` so Qdrant matches ES cardinality.