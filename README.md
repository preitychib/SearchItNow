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