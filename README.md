# Movie Search Engine: Hybrid RRF + Intent Routing

A high-performance search engine implementation using a hybrid retrieval architecture (BM25 + Dense Vector) with Reciprocal Rank Fusion (RRF) and rule-based intent routing. Built as a demonstration of production-grade search patterns.

**Full technical documentation:** [`doc/README.md`](doc/README.md) (problem statement, architecture, ByteByteGo article mapping, per-component reference, engineering Q&A). Short summary: [`ARCHITECTURE.md`](ARCHITECTURE.md).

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

## Setup & Execution

### 1. Zero to Search
```bash
# 1. Start Infrastructure
docker compose up -d

# 2. Install Dependencies
pip install -r requirements.txt

# 3. Load & Index Data (Assumes data/movies_metadata.csv exists)
# Default CORPUS_PROFILE=local_5k indexes the first 5k cleaned rows (fast).
# For full corpus: set CORPUS_PROFILE=full and INDEX_LIMIT=0, then embed (longer).
python scripts/load_data.py
python scripts/embed.py
python scripts/build_golden_local.py   # when using local_5k eval labels

# 4. Verify Setup
python scripts/verify_setup.py
python scripts/verify_golden_coverage.py
```

**Eval:** `GET /eval/run?corpus=local_5k` (default) or `?corpus=full` after full re-index. Regression playbook: [`doc/12-eval-baseline-and-regression.md`](doc/12-eval-baseline-and-regression.md).

### 2. Run API
```bash
uvicorn app.main:app --reload
```