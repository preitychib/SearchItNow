# Architecture

## Services (docker-compose)
- elasticsearch:8.13 — BM25 + dense vector field
- qdrant:latest — vector store (added Phase 3)
- postgres:16 — query logs, golden test set
- redis:7 — query cache

## API Endpoints
- GET /search?q=&mode=auto|keyword|vector&page=
- GET /autocomplete?q=
- GET /similar/{movie_id}
- POST /admin/index
- GET /metrics
- GET /eval/run

## Data Flow
Query → Intent Router → [BM25 | Vector | Both] → RRF Fusion → Cache → Response

## Key Files
- app/main.py
- app/config.py
- app/search/
  - bm25.py — ES multi_match queries
  - autocomplete.py
  - vector.py — Qdrant nearest neighbor
  - fusion.py — RRF implementation
  - router.py — intent routing heuristics
- app/eval/
  - mrr.py — MRR@10 evaluation
  - golden.json — 30-50 labeled queries
- app/logging/
- app/models/
  - schemas.py
- scripts/
  - verify_setup.py
  - load_data.py
  - embed.py
- data/
- tests/
- .env.example
- requirements.txt
- docker-compose.yml