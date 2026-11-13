# ADR-002: Precomputed `pgvector(384)` Job Embeddings & SQL-Aggregated Market Demand

- **Status:** Accepted (2026-11-12)
- **Context:** E11 benchmarking recorded `GET /api/v1/jobs` at `4.57 RPS` (`p50 = 3121.64ms`, `p95 = 3588.80ms`) under 15 concurrent workers because `search_and_rank_jobs` loaded up to 400 `Job` rows with `selectinload(Job.requirements)` and ran inline synchronous CPU encoding via `all-MiniLM-L6-v2` on every uncached call, while `compute_skill_demand_context` loaded all `681` jobs and `12,252` requirement rows into Python memory.
- **Decision:** Add a `vector(384)` column (`Job.embedding`) indexed with `HNSW (vector_cosine_ops)` via migration `0005_phase5_indexes_governance`, populate embeddings at ingestion/creation time plus backfill existing rows, offload single-query encoding with `asyncio.to_thread`, reuse stored job vectors when available (falling back cleanly to lazy encoding when `embedding IS NULL`), and push skill-frequency counting into PostgreSQL `GROUP BY` queries with bounded short-TTL caching invalidated on job writes.
- **Consequences:**
  - Eliminates repeated full-corpus CPU re-encoding on the FastAPI event loop while keeping deterministic compatibility scoring and identical hybrid RRF (`k=60`) mathematical semantics.
  - Trade-off: Newly ingested jobs require ~20ms embedding generation on insert; tests inserting raw ORM `Job` rows without embeddings automatically use the lazy fallback path.

