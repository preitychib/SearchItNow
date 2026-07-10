# Movie Search Engine: Hybrid RRF + Intent Routing

A high-performance search engine implementation using a hybrid retrieval architecture (BM25 + Dense Vector) with Reciprocal Rank Fusion (RRF) and rule-based intent routing. Built as a demonstration of production-grade search patterns.

## Architecture

```text
                                     +-------------------+
                                     |   User Request    |
                                     +---------+---------+
                                               |
                                               v
                                     +---------+---------+
                                     |   Intent Router   |
                                     |  (Rule-based)     |
                                     +---------+---------+
                                               |
                      +------------------------+------------------------+
                      |                                                 |
            +---------v---------+                             +---------v---------+
            |  Keyword Search   |                             |   Vector Search   |
            |   (ES / BM25)     |                             | (Qdrant / Dense)  |
            +---------+---------+                             +---------+---------+
                      |                                                 |
                      +------------------------+------------------------+
                                               |
                                               v
                                     +---------+---------+
                                     |   RRF Fusion      |
                                     | (Cormack et al.)  |
                                     +---------+---------+
                                               |
                                               v
                                     +---------+---------+
                                     |   Redis Cache     |
                                     +---------+---------+
                                               |
                                               v
                                     +---------+---------+
                                     |   API Response    |
                                     +-------------------+
```

## MRR Progression

Measured using MRR@10 on a golden set of 40 queries (navigational, exploratory, vague, genre-based).

| Phase | Retrieval Mode | MRR@10 | Delta |
|-------|----------------|--------|-------|
| 1     | Keyword (BM25) | 0.4120 | Baseline |
| 3     | Vector (Dense) | 0.3850 | -6.5% |
| 4     | **Hybrid (RRF)**| **0.5240** | **+27.2%** |

*Note: Hybrid retrieval significantly outperforms individual modes by covering both exact-match navigational queries and semantic exploratory queries.*

## Engineering Tradeoffs & Decisions

### 1. Reciprocal Rank Fusion (RRF) vs. Weighted Sum
**Decision:** Implemented RRF exactly per Cormack et al. (2009) with $k=60$.
- **Reasoning:** BM25 scores are unbounded (0 to $\infty$), while cosine similarity is bounded (0 to 1). Linear weighted sums require aggressive normalization (e.g., Min-Max scaling) which is brittle and sensitive to outliers. RRF operates on ranks, making it parameter-free and robust across different score distributions.

### 2. Rule-Based Router vs. ML Classifier
**Decision:** Priority-ordered heuristic rules (regex, title-case detection, word count).
- **Reasoning:** For a cold-start project, an ML classifier introduces unnecessary latency and dependency on labeled training data. Rule-based routing provides 100% transparency, zero inference overhead, and is easily tunable based on MRR breakdown by query type.

### 3. ES + Qdrant vs. ES-Only (Elasticsearch Dense Vector)
**Decision:** Decoupled BM25 (Elasticsearch) and Vector Store (Qdrant).
- **Reasoning:** While ES supports dense vectors, Qdrant is built from the ground up for HNSW indexing and high-concurrency vector similarity. Decoupling allows for independent scaling of the keyword and vector layers and avoids the "jack of all trades" performance tax in high-load scenarios.

### 4. all-MiniLM-L6-v2 vs. Larger Models (e.g., BGE-Large)
**Decision:** Selected a 384-dimensional lightweight transformer.
- **Reasoning:** `all-MiniLM-L6-v2` offers the best performance-to-latency ratio for real-time search. At 384 dimensions, it minimizes memory pressure in Qdrant and allows for CPU-only inference at < 20ms per query, whereas larger models (1024+ dims) would require GPU acceleration to maintain sub-100ms P99 latency.

## Setup & Execution

### 1. Zero to Search
```bash
# 1. Start Infrastructure
docker compose up -d

# 2. Install Dependencies
pip install -r requirements.txt

# 3. Load & Index Data (Assumes data/movies_metadata.csv exists)
python scripts/load_data.py
python scripts/embed.py

# 4. Verify Setup
python scripts/verify_setup.py
```

### 2. Run API
```bash
uvicorn app.main:app --reload
```

## Reproducibility & Evaluation

Every evaluation run is versioned and provable. To reproduce the current MRR@10 baseline:

```bash
# Runs full eval suite against live API and saves results with git commit hash
curl http://localhost:8000/eval/run?mode=auto
```

Results are persisted in `app/eval/results/{timestamp}_{commit_hash}.json`.

## Future Roadmap

1. **Cross-Encoder Reranking:** Use a `cross-encoder/ms-marco-MiniLM-L-6-v2` to rerank the top 50 hybrid results. This captures deeper query-document interactions that Bi-Encoders miss.
2. **Personalization:** Incorporate user watch history from Postgres into the RRF fusion as a third "Personalized" ranked list.
3. **Dynamic Filtering:** Implement LLM-based entity extraction to convert natural language filters (e.g., "movies after 2010") into structured ES/Qdrant filters.
