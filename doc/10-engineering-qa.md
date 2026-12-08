# Engineering Q&A — self-test

Use these to check understanding of this codebase and the search patterns behind it. Try answering without looking at code first; then verify in `doc/COMPONENT_INDEX.md` and source files.

---

## A. Problem and product (1–8)

**Q1.** Why combine BM25 and dense retrieval instead of using only one?  
**A.** Lexical search excels at exact tokens and rare words; dense retrieval excels at paraphrase and conceptual similarity. User queries mix both modes; hybrid reduces worst-case failure for either alone.

**Q2.** What user query types does `golden.json` explicitly label?  
**A.** navigational, exploratory, vague, genre_combo, actor_director — used to reason about per-type MRR, not to change runtime behavior today.

**Q3.** What does `/similar/{movie_id}` implement at a high level?  
**A.** Item-to-item retrieval: fetch the movie’s stored embedding from Qdrant, run k-NN excluding that id, return neighbors.

**Q4.** Why is movie search a good domain for hybrid demos?  
**A.** Titles are keyword-friendly; overviews are semantic; dataset is public; labels can be curated by known TMDB ids.

**Q5.** What is *not* solved by this MVP?  
**A.** Personalization, click-based LTR, incremental catalog updates, cast-aware search, multi-language, federated security.

**Q6.** What happens on a zero-result hybrid query?  
**A.** Stopwords stripped, BM25 retry with higher fuzziness; `reason_type` reflects fallback or `no_results`.

**Q7.** Why log queries to Postgres if we don’t train rankers yet?  
**A.** Operational metrics (latency, zero-rate, cache hit rate, top queries) and future LTR dataset.

**Q8.** How does autocomplete differ from `/search`?  
**A.** ES completion suggester on `title_suggest` — prefix UX, not full ranked search.

---

## B. Indexing and data (9–16)

**Q9.** What text is embedded for each movie?  
**A.** Concatenation `title + " " + overview` with all-MiniLM-L6-v2.

**Q10.** Why are Qdrant point IDs UUIDs instead of TMDB ids?  
**A.** Qdrant accepts UUID/int ids; UUID5 from `movie_id` gives stability; TMDB id lives in payload.

**Q11.** What causes `/similar/155` and golden misses for The Dark Knight?  
**A.** Movie 155 not in the indexed 5k slice — absent from ES and Qdrant.

**Q12.** What is the ordering risk of `df.head(5000)`?  
**A.** CSV row order ≠ popularity; blockbuster ids often excluded.

**Q13.** How does `embed.py` support resume?  
**A.** Scrolls existing Qdrant payloads for `movie_id` set; skips already embedded.

**Q14.** Why index genres as `keyword` in ES?  
**A.** Exact match filtering/faceting; not stemmed.

**Q15.** If you run `embed.py` without `load_data.py`, what happens?  
**A.** Exits if ES index `movies` missing.

**Q16.** What would break if title and overview embedding differed between index and query?  
**A.** Embedding space mismatch — retrieval quality collapse (always use same model and text template).

---

## C. Retrieval (17–26)

**Q17.** Explain `title^2` in BM25 multi_match.  
**A.** Field boost — matches in title contribute more to score than overview.

**Q18.** Why is fuzziness harmful for `Inception`?  
**A.** Short exact titles need precision; AUTO fuzziness can promote edit-distance neighbors.

**Q19.** What API does Qdrant use for vector search in current code?  
**A.** `AsyncQdrantClient.query_points` with the query vector.

**Q20.** Why run `model.encode` in a thread pool?  
**A.** SentenceTransformer is CPU-bound sync code; avoids blocking asyncio event loop.

**Q21.** Is `total_hits` from vector search accurate for relevance?  
**A.** No — it often reflects collection size, not matched count.

**Q22.** What cosine distance assumption does MiniLM + Qdrant COSINE imply?  
**A.** Geometry of normalized embeddings; rank by angular similarity.

**Q23.** When is `mode=keyword` strictly better for debugging?  
**A.** Isolating ES query, filters, and BM25 explain output.

**Q24.** Why might actor/director golden queries fail even with full corpus?  
**A.** No structured cast index — only if names appear in overview text.

**Q25.** What ES analyzer tokenizes `The Godfather`?  
**A.** `english` — may drop “The”, stem tokens; usually still finds “Godfather”.

**Q26.** How would you add year filter to hybrid auto mode?  
**A.** Extend hybrid to pass filters to BM25 and/or Qdrant payload filters on vector path.

---

## D. Fusion and routing (27–34)

**Q27.** Write the RRF score contribution for rank 1 with k=60.  
**A.** `1 / (60 + 1) = 1/61`.

**Q28.** Why does the project ban naive weighted sum of BM25 and cosine scores?  
**A.** Scores are on incomparable scales; miscalibrated weights hurt more than RRF’s rank-based merge.

**Q29.** A doc ranks #1 in BM25 and #10 in vector. Does RRF favor it?  
**A.** Yes — gets `1/61 + 1/70` from both lists; often beats single-list winners.

**Q30.** What does `detect_intent` return for a 8-word plot description?  
**A.** Rule 3: exploratory, weights 0.2/0.8 — but hybrid currently ignores weights for fusion.

**Q31.** What is the gap between router weights and `hybrid_search`?  
**A.** Router is metadata-only today; both retrievers always run; unweighted RRF merges.

**Q32.** Name two ways to use intent weights properly.  
**A.** Scale RRF contributions per list; or skip/disable weak retriever; or asymmetric `candidate_size`.

**Q33.** Why fetch `3 × size` candidates before fusion?  
**A.** More overlap between lists for RRF to find shared good docs beyond final page size.

**Q34.** Cite the RRF paper referenced in code.  
**A.** Cormack, Clarke, Buettcher, SIGIR 2009 — Reciprocal Rank Fusion.

---

## E. API, cache, ops (35–42)

**Q35.** What fails API startup vs what fails per-request?  
**A.** Startup: ES ping, Redis ping, DB init. Per-request: Qdrant errors → empty vector results.

**Q36.** Cache key components?  
**A.** query, mode, page, size, genre, year_from, year_to, debug.

**Q37.** Are cache hits written to `query_logs`?  
**A.** No — early return before `fire_and_forget_log_query` (metrics undercount hits).

**Q38.** How is `database_url` related to `POSTGRES_DSN`?  
**A.** Derived by replacing scheme with `postgresql+asyncpg://` for SQLAlchemy.

**Q39.** What git metadata does `/eval/run` store?  
**A.** Short commit hash in results filename and run context.

**Q40.** Why did `admin` postgres user errors happen historically?  
**A.** Separate hardcoded `database_url` default vs `.env` `POSTGRES_DSN` — fixed by deriving one from the other.

**Q41.** What does `verify_setup.py` check?  
**A.** ES, Qdrant, Redis, Postgres connectivity.

**Q42.** Docker Compose ES security setting in dev?  
**A.** `xpack.security.enabled=false` — must not ship to production as-is.

---

## F. Evaluation and quality (43–50)

**Q43.** RR = 0 for a query where relevant doc is rank 11?  
**A.** Correct for MRR@10 — outside cutoff.

**Q44.** Multiple relevant ids — how is RR computed?  
**A.** First relevant in top-k determines RR; any one hit counts.

**Q45.** Why can hybrid MRR exceed keyword on broken vector eval?  
**A.** It shouldn’t if vector returns empty — RRF ≈ BM25-only; stale artifacts and partial coverage distort history.

**Q46.** What metric should gate every ranking change?  
**A.** MRR@10 on golden set (project rule).

**Q47.** Difference between `run_eval.py` and `compare_eval.py`?  
**A.** run_eval: keyword-focused CLI + PHASES prompt; compare_eval: three-way table, loads cached keyword/vector.

**Q48.** What makes a golden query “exploratory” in this dataset?  
**A.** Plot paraphrase without title; expects overview/semantic match.

**Q49.** How would you add CI for search quality?  
**A.** `verify_golden_coverage` + MRR threshold on smoke golden + docker health in pipeline.

**Q50.** After full reindex, what three checks prove `/similar/155` works?  
**A.** ES doc 155 exists; Qdrant scroll finds payload 155; `GET /similar/155` returns list.

---

## G. Architecture comparison (51–55)

**Q51.** Map Metarank in the article to this repo.  
**A.** Not implemented; RRF is the fusion layer; Metarank would be stage 2 after clicks.

**Q52.** Map Kafka indexing to this repo.  
**A.** Batch scripts; no queue.

**Q53.** Why Qdrant *and* ES instead of ES dense_vector only?  
**A.** Separation of concerns, ANN tuning in Qdrant; article also used separate vector DB.

**Q54.** When would Algolia NeuralSearch beat this architecture?  
**A.** Small catalog, need hosted POC fast, moderate traffic, less ops burden.

**Q55.** One-sentence hybrid search pitch for a system design interview.  
**A.** “Parallel lexical and dense retrieval, merge with RRF to avoid score calibration, cache responses, measure MRR@10, extend with click LTR later.”

---

## Scoring rubric (self-grade)

| Score | Meaning |
|-------|---------|
| 45–55 | Ready to extend system and defend tradeoffs |
| 35–44 | Solid; review fusion + indexing gaps |
| < 35 | Read `doc/01`–`04` and re-run eval on full index |