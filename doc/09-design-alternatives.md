# Design alternatives: optimal vs suboptimal

## Corpus and indexing

| Choice | This repo | Assessment | Better alternative |
|--------|-----------|------------|-------------------|
| Index first 5k CSV rows | Yes | **Suboptimal** for eval/popular titles | Full corpus or golden-closed index |
| CSV as source of truth | Yes | OK for demo | Postgres + admin API |
| Batch scripts | Yes | OK for MVP | Kafka consumers |
| ES + Qdrant dual write | Manual order | Risk of drift | Orchestrated pipeline + index version |

---

## Embeddings

| Choice | Assessment | Alternative |
|--------|------------|-------------|
| all-MiniLM-L6-v2 | **Good** for CPU/latency | `bge-small`, OpenAI embeddings for quality |
| title + overview only | **OK** | Add credits, keywords, tags |
| Bi-encoder | **Good** baseline | Cross-encoder rerank top-50 |
| Cosine in Qdrant | **Standard** | Dot product if normalized |

---

## Keyword retrieval

| Choice | Assessment | Alternative |
|--------|------------|-------------|
| multi_match + fuzziness AUTO | **Suboptimal** for titles | `dis_max` + `match_phrase` on title |
| english analyzer on title | **Mixed** | `keyword` subfield for exact title |
| genres.keyword filter | **Bug-prone** | Filter on `genres` field name from mapping |

---

## Fusion and routing

| Choice | Assessment | Alternative |
|--------|------------|-------------|
| Unweighted RRF k=60 | **Good** default | Tune k on golden set |
| Router weights unused | **Suboptimal / incomplete** | Weighted RRF or gating |
| Always run both retrievers | Higher latency | Skip vector when navigational |
| No cross-encoder | **OK** at scale | Rerank top-k with mini cross-encoder |

---

## Re-ranking stack

| Layer | This repo | Article-style upgrade |
|-------|-----------|------------------------|
| Fusion | RRF | Keep |
| LTR | None | Metarank, LightGBM, LambdaMART |
| Business rules | Zero-result fallback | Boost new releases, diversity |

---

## Caching

| Choice | Assessment | Alternative |
|--------|------------|-------------|
| Redis JSON blob | **Good** | Cache retriever ids only, hydrate fresh |
| No query normalization | **Suboptimal** | Lowercase + strip for key |
| Don’t cache empty | **Good** | Also don’t cache errors |

---

## API and clients

| Choice | Assessment | Alternative |
|--------|------------|-------------|
| New ES client per search | **Suboptimal** | Connection pool singleton |
| Fail startup on ES+Redis | **Good** strict | Degrade gracefully in prod |
| Sync `/eval/run` | **OK** dev | Background job + poll |

---

## Evaluation

| Choice | Assessment | Alternative |
|--------|------------|-------------|
| MRR@10 | **Good** for rank-1 focus | Add nDCG, slice by query_type |
| Golden manual labels | **Good** | Click logs + human audit |
| compare_eval disk cache | **Risky** | `--fresh` flag, embed index version in JSON |

---

## Security / multi-tenant

| Choice | Assessment |
|--------|------------|
| Open ES on localhost | Dev only |
| No auth on API | Dev only |

---

## Recommended roadmap (engineering order)

1. **Index full dataset** + golden coverage gate.  
2. **BM25 navigational path** (phrase match).  
3. **Wire router weights** into fusion or retrieval gating.  
4. **Shared async clients** + Qdrant startup health check.  
5. **Click/impression logging** → offline LTR.  
6. **Event-driven reindex** when catalog changes.