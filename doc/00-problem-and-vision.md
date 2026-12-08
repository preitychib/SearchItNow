# Problem and vision

## The user problem

Movie catalogs are large and heterogeneous. A single search box must serve:

1. **Navigational queries** — the user knows the title (`Inception`, `Pulp Fiction`).
2. **Exploratory queries** — the user describes a plot, mood, or scene without a title.
3. **Vague queries** — one or two common words (`revenge`, `survival`) with high ambiguity.
4. **Discovery** — “something like this movie” (`/similar/{id}`).

Traditional **inverted-index search** (BM25 / TF-IDF family) is strong when query terms appear literally in title or overview. It weakens when:

- The user paraphrases the plot.
- Rare proper nouns are missing from the index.
- English analysis strips or stems tokens in ways that hurt precision (`The Dark Knight` → generic “knight” hits).

**Semantic (dense) retrieval** encodes query and documents in a shared embedding space. Nearest-neighbor search returns items with similar *meaning*, even with low lexical overlap. It can still miss exact titles or be fooled by generic embedding geometry on short queries.

This project demonstrates **hybrid retrieval**: run both systems, then **fuse ranked lists** so each query type can benefit from both signals.

---

## What “production-grade” means here

This is a **learning / portfolio-scale** system with deliberate production patterns:

| Pattern | Implementation |
|---------|----------------|
| Separate lexical + vector stores | Elasticsearch + Qdrant |
| Score-scale-safe fusion | RRF (ranks, not raw scores) |
| Caching hot queries | Redis, 5-minute TTL |
| Observability hooks | Postgres `query_logs`, `/metrics` |
| Offline quality gate | Golden set + MRR@10 harness |
| Zero-result handling | Stopword strip + fuzzy BM25 retry |

It is **not** a full ecommerce search platform: no Kafka indexing, no learn-to-rank from clicks, no multi-tenant auth, no embedding API gateway.

---

## Success criteria (engineering)

1. **Navigational:** first relevant movie ID in top 3 for title-like queries (when that movie is in the index).
2. **Exploratory:** paraphrase queries beat keyword-only on MRR@10.
3. **Hybrid:** MRR@10 ≥ max(keyword-only, vector-only) on a corpus where golden labels are valid.
4. **Latency:** p95 search < ~100 ms on local Docker (hardware-dependent).
5. **Operability:** `verify_setup.py` green; eval artifacts reproducible with git hash.

---

## Dataset scope

**The Movies Dataset** (Kaggle / TMDB metadata): ~45k movies after cleaning; this repo’s loader historically indexes only **5,000** rows for fast local iteration. That choice is the dominant cause of bad golden-set scores for popular films. See [06-evaluation.md](06-evaluation.md).

---

## Vision vs ByteByteGo “semantic search MVP”

The ByteByteGo guest post describes Cococart-style search: **indexing → hybrid query → re-rank → track clicks → learn-to-rank**. This repo implements the **first half** of that story (index, hybrid query, simple cache, query logging) and defers **learn-to-rank** and **event-driven indexing**. See [08-bytebytego-parallels.md](08-bytebytego-parallels.md) for a line-by-line mapping.