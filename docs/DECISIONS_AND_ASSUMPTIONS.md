# SKILLORA V6 — Decisions and Assumptions (Phase 7 Final)

> **Governing Policy:** Governed by the 10 Absolute Rules (no rebuild from scratch, preserve working code and locked 5-D scoring methodology, no paid APIs, no hardcoded metrics/scores/user data, no mock data as proof, no secret exposure, strengthen rather than weaken auth/authz/DB security, only report executed tests, preserve V6 visual design).

---

## 1. Core Architectural Decisions

1. **PostgreSQL + `pgcrypto` + RLS is the Sole Persistent Store (Phases 1–7 Completed)**
   - Archived unused `backend/data/skillora_v5.db` cleanly to `backend/data/archive/skillora_v5.db.legacy.bak`; `config.py`, `database.py`, `alembic/env.py`, and `scripts/rotate_pii_key.py` strictly prohibit SQLite.
   - `skillora_app` runs least-privilege DML under `FORCE ROW LEVEL SECURITY` (`app.current_tenant`), `skillora_owner` owns schema/DDL migrations (`ALEMBIC_DATABASE_URL`), and `skillora_ingest` owns public job ingestion (`INGEST_DATABASE_URL`).
   - Pooled async SQLAlchemy connections re-assert transaction-local `SELECT set_config('app.current_tenant', :tid, true)` before commits/flushes (`commit_and_rearm()` across services and background agent workers) to eliminate cross-request RLS leakage or refresh misses.
2. **Genuine Alembic Migrations & `psycopg` v3 Unification (Phases 1–7 Completed)**
   - Schema changes flow strictly through Alembic (`0001_baseline_schema_and_rls.py` -> `0002_phase2_schema_extensions.py` -> `0003_phase3_candidate_intelligence.py` -> `0004_phase4_governance.py` -> `0005_phase5_indexes_governance.py` -> `0006_phase6_advanced_intelligence.py` -> `0007_phase7_institutional.py`).
   - On Windows, `backend/run_server.py` supplies `asyncio.SelectorEventLoop` so `psycopg` v3 async pooling runs without `ProactorEventLoop` errors.
3. **Redis & Celery Kept Strictly Optional (Phase 1 Completed)**
   - Core FastAPI API and `MultiAgentOrchestrator` execute in-process with zero mandatory Redis or Celery broker dependencies.
4. **Canonical Taxonomy & Shared Normalization (`529` Unique Skills — Phase 2 Completed)**
   - Cleaned duplicate/cyclic entries in `backend/data/taxonomy/skills.json` down to `529` unique canonical skills, `735` aliases, `263` directed edges, `0` cycles, and `0` alias collisions (`scripts/data/seed_taxonomy.py --verify`).
   - Consolidated skill extraction & normalization across `taxonomy.py`, `extractor.py`, `normalizer.py`, `JobAgent`, `/jobs/paste`, and `/jobs/manual` using cached boundary-safe patterns (`C++`, `C#`, `.NET`, `Node.js`, standalone `C`/`R`).
5. **Free, Idempotent Job Ingestion & Explicit Provenance (Phase 2 Completed)**
   - `app/services/job_ingestion.py` implements `LocalCsvJobAdapter`, `LocalSampleJsonAdapter`, `RemotiveFeedAdapter`, and `ArbeitnowFeedAdapter` with SHA-256 deduplication fingerprints (`ix_jobs_source_external_id_unique`, `ix_jobs_public_fingerprint_unique`), `data_provenance` (`historical`, `synthetic`, `public_feed`, `manual`), and strict nullable parsing for `salary_min/max` and `years_required` (zero synthetic multipliers).
6. **Preserve Locked 5-D Scoring Weights (`spec/constants.yaml` & `spec/decisions.yaml`) (Phase 2 Completed)**
   - Preserves weights (`0.35, 0.30, 0.15, 0.10, 0.10`), $\alpha = 0.40$, $\beta = 0.50$, and $c=0$ ceiling (`scripts/check_spec_lock.py` passes).
   - Wired `ScoringEngine` to DB market demand maps (`S_market`), NetworkX PageRank centrality ($Q$), explicit `unavailable` / `None` semantics (`INV-006`/`INV-007` readiness withholding + weight renormalization), and weighted `evidence_quality` (`0.30/0.25/0.25/0.20`).
7. **Chronological Forecasting & Hybrid RRF (`k=60`) Retrieval (Phase 2 Completed)**
   - `holt_linear_forecast` / `holt_forecast_with_status` sort period labels chronologically (`_period_sort_key`), enforce `holt_min_observations: 4`, and return explicit `unavailable` status on sparse history.
   - `search_and_rank_jobs` fuses dense cached `all-MiniLM-L6-v2` cosine similarity with lexical/canonical coverage via RRF (`k=60`) while keeping `retrieval_score` strictly separate from `skill_match_pct`.
8. **Canonical 10-Agent Async Execution & DB Event Replay (Phase 2 Completed)**
   - Unified `AGENT_PIPELINE` directly from `orchestrator.get_agent_definitions()` (`ResumeAgent` .. `ValidationAgent`). `POST /agents/run` persists `AgentRun`, executes the pipeline asynchronously, writes real `AgentRunEvent` rows, saves `Analysis` outputs, and fails cleanly when required inputs are absent. `/ws/agents/{run_id}` replays persisted DB events before streaming live updates.
9. **Zero-Trust Auth, RBAC, Live API Mode & Secrets Hygiene (Phases 1–7 Completed)**
   - Live API mode (`NEXT_PUBLIC_USE_MOCKS=false`), Argon2id auth, Casbin RBAC on `/admin/*`, strict tenant/user ownership, and single-use 30s `ws_ticket` remain enforced and tested.
10. **Phase 3 Candidate Intelligence Architecture & Guardrails (Phase 3 Completed)**
    - **Deterministic Tool-Calling Career Copilot (`copilot_service.py`, `chat.py`):** Queries real candidate profile, latest `Analysis`, `SkillGap`, `RoadmapItem`, market demand, and transitions; attaches explicit `citations`, `tools_invoked`, and `grounding_mode`.
    - **DAG Topological Roadmaps (`roadmap_service.py`):** Runs Kahn's topological sort over taxonomy prerequisite edges with explicit cycle detection.
    - **Non-Certification Skill Validation & Project Evidence (`assessment_service.py`, `project_service.py`):** Practice questions without answer key leakage on `GET`, deterministic grading persisted to `skill_assessment_attempts` with `is_validated_exam=False`.
11. **Phase 4 Governance & Security (Phase 4 Completed)**
    - ORM `PgpEncryptedText` PII columns, AES-256-GCM `.enc` upload encryption, `Notification` inbox, `CareerOutcome` lifecycle, independent `ConsentRecord` flags, `DELETE /auth/me`, scoped `CandidateShare` + Recruiter Workspace.
12. **Phase 5 Production-Grade Resilience & Scalability (Phase 5 Completed)**
    - Sliding-window rate limiting, idempotency keys, dead-letter monitoring, in-memory stamp caching, vector index query optimization.
13. **Phase 6 Advanced Intelligence & Ecosystem Decisions (Phase 6 Completed)**
    - **Candidate Skill Evidence Graph & Decay:** Time-weighted evidence graph where decay follows $w(t) = e^{-\lambda \Delta t}$ with $\lambda = \ln(2) / 730$ (half-life of 2 years). Conflicting skill claims trigger human-in-the-loop resolution without silent overwrite.
    - **Multi-Horizon Strategy & Knapsack Scenario Optimization:** Career planning splits into Immediate (0-3mo), Tactical (3-12mo), and Aspirational (1-3yr). Greedy Knapsack optimization selects maximum gain within candidate time budget while respecting prerequisite dependencies.
    - **Verifiable Skill Passport v2 with HMAC Integrity:** Canonical JSON payload hashing with SHA-256 and HMAC-SHA256 signature generation using application cryptographic keys. Tamper verification rejects any modified payload or invalid signature.
    - **Signed Webhook Delivery Engine:** Outbound webhooks signed via HMAC-SHA256 with timestamp header `X-Skillora-Timestamp` to prevent replay attacks (5-minute tolerance window). Failed deliveries retry with exponential backoff and persist to delivery logs.
    - **Privacy-Preserving Outcome Learning ($k \ge 30$):** Continuous outcome learning requires an absolute minimum of 30 unique opted-in candidates per cohort before calculating aggregate transition success probabilities. No individual outcome is ever disclosed or accessible.
    - **Zero-Cost External Adapters & Encrypted Vault:** External tool credentials and webhook secrets are encrypted at rest using AES-256 (`encrypt_vault_secret`). All external integrations operate with zero paid third-party API dependencies.
14. **Phase 7 Institutional Career Intelligence & Multi-Tenant Workspaces (Phase 7 Completed)**
    - **Multi-Tenant PostgreSQL Row-Level Security (RLS) Isolation:** All Class C institutional tables (`institutions`, `departments`, `academic_programs`, `cohorts`, `cohort_memberships`, `courses`, `curriculum_skills`, `market_gap_analyses`, `advisor_notes`, `institutional_roadmaps`, `institutional_data_shares`) strictly enforce `FORCE ROW LEVEL SECURITY` filtered by `institution_id = current_setting('app.current_tenant', true)::uuid`. Session connection pooling automatically clears `app.current_tenant` on checkin.
    - **Dual-Tenant Sharing Policy & Candidate Sovereignty:** `institutional_data_shares` enables bidirectional evaluation without data duplication. Candidates grant granular permissions (`skills`, `profile`, `roadmaps`, `analyses`, `evidence_summary`) with explicit expiration dates (`expires_at`) and instant revocation. Students retain 100% control over their personal career intelligence; institutions cannot view candidate data without explicit active consent.
    - **Deterministic & LLM-Assisted Curriculum Skill Extraction:** Syllabus text analysis extracts canonical taxonomy skills with verbatim evidence snippets and confidence scores. Human-in-the-loop review queue (`pending_review`, `approved`, `rejected`) ensures faculty oversight before curriculum skill approval.
    - **Empirical Market Gap Analyzer:** Curriculum skills are benchmarked directly against active PostgreSQL job postings for target roles. Computes taxonomy coverage percentage, identifies critical missing skills (high market frequency, zero curriculum coverage), important gaps, foundational prerequisites, curriculum surplus, and actionable syllabus enhancement recommendations.
    - **Small-Cell Suppression ($< 5$) & Anonymity Thresholds:** Cohort skill aggregations suppress any skill possessed by fewer than 5 students (`count < 5 -> suppressed = true`) to prevent re-identification. Cross-cohort comparison requires minimum cohort size $n \ge 10$.
    - **Career Advisor Workspace with AES-256 PII Encryption:** Confidential advisor guidance notes are encrypted at rest using `PgpEncryptedText` / AES-256 with application secret keys. Scoped advisor views display only consented candidate data.
    - **Institutional Roadmap Templates:** Faculty and advisors publish structured learning paths that students can adopt and personalize without overwriting personal roadmaps.
    - **Differential Privacy & $n \ge 30$ Placement Intelligence:** Institutional placement and salary outcome analytics strictly enforce $n \ge 30$ consented students per reporting cell. Cells with $n < 30$ return explicit `insufficient_sample` status.

---

## 2. Explicit Assumptions & Verified Boundaries

- **A1 (PostgreSQL Container / Local Owner Setup):** Runtime verification in Phases 1–7 executed against containerized PostgreSQL 16 (`pgvector`) on `127.0.0.1:5433/skillora_v5`.
- **A2 (Zero Paid External Job APIs / Optional Local LLM):** External job ingestion uses keyless public feeds (`Remotive`, `Arbeitnow`) plus curated local datasets (`jobs_sample.csv`, `sample_jobs.json`). Optional Ollama enhancement in Copilot degrades cleanly to deterministic grounded templates when offline.
- **A3 (OCR Availability):** `pytesseract` & `Pillow` remain optional (`backend/requirements-optional.txt`; `tesseract=None`, `PyMuPDF=True` on verified host); scanned image PDFs without Tesseract raise explicit HTTP `422` (`ExtractionError`).
- **A4 (Non-Hiring Predictor Invariant):** All recommendations, compatibility scores, and career projections are career-development decision aids and must never be represented as hiring probabilities or automated selection decisions.
- **A5 (Institutional Non-Admissions & Non-Grading Boundary):** Institutional analytics, cohort heatmaps, and curriculum gap scores are academic development and curriculum optimization tools. They must never be used for student grading, admissions filtering, academic disciplinary action, or automated hiring decisions.
