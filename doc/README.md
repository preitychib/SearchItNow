# Technical documentation — Movie Hybrid Search Engine

This folder is the **in-depth engineering guide** for the repository. It explains what the system does, how it maps to industry patterns (including ByteByteGo’s hybrid semantic search article), how each component works, and what you could improve.

Start here if you are onboarding, preparing for a system design review, or debugging eval / relevance.

---

## How to read these docs

1. **[00-problem-and-vision.md](00-problem-and-vision.md)** — User problems and product goals.  
2. **[01-system-architecture.md](01-system-architecture.md)** — Services, data flows, sync vs async.  
3. **[02-indexing-and-embeddings.md](02-indexing-and-embeddings.md)** — Offline pipeline: CSV → ES → Qdrant.  
4. **[03-retrieval-keyword-and-vector.md](03-retrieval-keyword-and-vector.md)** — BM25 and dense retrieval internals.  
5. **[04-hybrid-fusion-and-routing.md](04-hybrid-fusion-and-routing.md)** — RRF, intent router, fallbacks.  
6. **[05-api-cache-observability.md](05-api-cache-observability.md)** — FastAPI, Redis, Postgres metrics.  
7. **[06-evaluation.md](06-evaluation.md)** — Golden set, MRR@10, scripts.  
8. **[07-operations.md](07-operations.md)** — Docker, env, verify, troubleshooting.  
9. **[08-bytebytego-parallels.md](08-bytebytego-parallels.md)** — Article ↔ this project checklist.  
10. **[09-design-alternatives.md](09-design-alternatives.md)** — Optimal vs suboptimal design choices.  
11. **[10-engineering-qa.md](10-engineering-qa.md)** — Q&A to test your understanding.  
12. **[12-eval-baseline-and-regression.md](12-eval-baseline-and-regression.md)** — MRR baseline, per-query regression, isolated checks.  
13. **[COMPONENT_INDEX.md](COMPONENT_INDEX.md)** — One section per source file / script.

**Short summary at repo root:** [../ARCHITECTURE.md](../ARCHITECTURE.md).

---

## File manifest

| File | Audience | Depth |
|------|----------|-------|
| `00-problem-and-vision.md` | PM + engineer | Conceptual |
| `01-system-architecture.md` | Engineer | System |
| `02-indexing-and-embeddings.md` | ML + backend | Pipeline |
| `03-retrieval-keyword-and-vector.md` | Search engineer | Algorithm |
| `04-hybrid-fusion-and-routing.md` | Search engineer | Algorithm |
| `05-api-cache-observability.md` | Backend | Runtime |
| `06-evaluation.md` | ML quality | Metrics |
| `07-operations.md` | DevOps / local dev | Runbook |
| `08-bytebytego-parallels.md` | Architect | Comparison |
| `09-design-alternatives.md` | Architect | Tradeoffs |
| `10-engineering-qa.md` | Interview prep | Quiz |
| `12-eval-baseline-and-regression.md` | Search + ML quality | Regression playbook |
| `COMPONENT_INDEX.md` | Code navigation | Reference |