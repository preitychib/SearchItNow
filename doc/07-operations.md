# Operations and runbook

## Prerequisites

- Docker Compose for ES, Qdrant, Postgres, Redis
- Python 3.11+ venv, `pip install -r requirements.txt`
- Kaggle CSV at `data/movies_metadata.csv` (not in git)

## Environment — `.env`

| Variable | Purpose |
|----------|---------|
| `ES_URL` | Elasticsearch HTTP |
| `QDRANT_URL` | Qdrant HTTP |
| `POSTGRES_DSN` | asyncpg DSN; also drives SQLAlchemy `database_url` |
| `REDIS_URL` | Cache |

`app/config.py` loads via pydantic-settings.

---

## Bootstrap sequence

```bash
docker compose up -d
pip install -r requirements.txt
python scripts/load_data.py
python scripts/embed.py
python scripts/verify_setup.py
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

---

## Health verification

```bash
curl -s localhost:8000/health
curl -s localhost:9200/_cluster/health
curl -s localhost:6333/collections/movies
docker exec postgres pg_isready -U postgres
redis-cli ping
```

---

## Debugging a missing movie

```bash
# Elasticsearch
curl -s "localhost:9200/movies/_doc/155"

# Qdrant
curl -s -X POST "localhost:6333/collections/movies/points/scroll" \
  -H "Content-Type: application/json" \
  -d '{"filter":{"must":[{"key":"movie_id","match":{"value":"155"}}]},"limit":1}'
```

If `found: false` / empty points → re-index or expand beyond `head(5000)`.

---

## Logs

| Component | How |
|-----------|-----|
| API | uvicorn stdout |
| ES / Qdrant / PG / Redis | `docker logs -f <container>` |
| Query errors | stderr from `app.logging.query_logger` |
| Embed job | `python scripts/embed.py 2>&1 \| tee logs/embed.log` |

---

## Postgres inspection

```bash
docker exec -it postgres psql -U postgres -d searchdb \
  -c "SELECT query, mode, result_count, cache_hit, created_at FROM query_logs ORDER BY id DESC LIMIT 10;"
```

---

## Common failures

| Symptom | Likely cause |
|---------|----------------|
| `InvalidPasswordError admin` | Stale API process or old `database_url` default — restart API after config fix |
| Qdrant `search` attribute error | Upgrade qdrant-client; use `query_points` |
| Vector MRR 0 | Broken eval artifact or empty Qdrant |
| `/similar/155` 404 | Movie not embedded |
| Knight titles for Dark Knight | Title missing from index |