# SKILLORA V6 — Phase 5 Product Maturity Audit & Implementation Plan

> **Audit Date:** 2026-11-12 (Pre-Phase 5 Baseline Inspection)
> **Scope:** Independent maturity review of all 27 features, backend/frontend code structure, PostgreSQL 16 + `pgvector` schema and query execution, E11 load-test bottlenecks, security & RLS hygiene, multi-agent orchestration, AI/ML governance, observability, CI/CD, and operations.
> **Functional Status Vocabulary:** `TESTED`, `IMPLEMENTED_NOT_TESTED`, `PARTIAL`, `DEFERRED`, `BLOCKED`, `NOT_STARTED`.
> **Maturity Vocabulary:** `PROTOTYPE`, `FUNCTIONAL`, `HARDENED`, `OPERATIONALLY_VERIFIED`.

---

## 1. Executive Summary

At the completion of Phase 4, SKILLORA V6 is a **working multi-tenant full-stack application** backed by PostgreSQL 16 (`pgvector 0.8.6`, `pgcrypto 1.3`, `pg_trgm 1.6`, `FORCE ROW LEVEL SECURITY` on user tables, `64/64` passing backend tests, `0` violations in `scripts/audit.py`, passing `check_spec_lock.py`, clean `pnpm typecheck`/`lint`/`build`, and live Chromium Playwright E2E coverage). However, product maturity inspection shows the codebase sits predominantly between **`FUNCTIONAL`** and early **`HARDENED`**, with clear bottlenecks and operational gaps separating it from **`OPERATIONALLY_VERIFIED`**:

1. **Critical Performance & Database Bottleneck (`P0`):** E11 load testing (`backend/eval/results/load_test.json`) measured `GET /api/v1/jobs` at **4.57 RPS (`p50 = 3121.64 ms`, `p95 = 3588.80 ms`, `p99 = 3849.67 ms`)** under 15 concurrent users, compared to `GET /api/v1/resumes` at **110.39 RPS (`p50 = 112.83 ms`)**. Source inspection confirms `search_and_rank_jobs` (`backend/app/services/job_matching.py`) loads up to 400 `Job` rows with `selectinload(Job.requirements)` and executes synchronous CPU-bound `rank_documents_hybrid` / `get_text_embeddings_batch` inside an `async def` handler, without persisted `pgvector` job embeddings or async thread offloading. Similarly, `compute_skill_demand_context` (`backend/app/services/market_service.py`) loads all `681` active public jobs and `12,252` `JobRequirement` rows into Python per call instead of SQL aggregation + bounded TTL caching.
2. **Database Operational & Security Hygiene (`P0`):**
   - `10` call sites across `main.py`, `agents.py`, `auth.py`, `resumes.py`, `dependencies.py`, and `pipeline_service.py` execute `set_config('app.current_tenant', :tid, false)` (session-scoped `is_local=false`) rather than transaction-scoped `true` or explicit pool reset, creating pooled-connection RLS bleed risk on un-reset sessions.
   - `docs/OPERATIONS.md` references `"C:\Program Files\PostgreSQL\18\bin\pg_dump.exe"` and a non-existent `app/core/exceptions.py`, while the actual runtime database runs inside Docker (`pgvector/pgvector:pg16` on `127.0.0.1:5433/skillora_v5`) and no backup/restore test has been executed yet.
3. **Security Hardening Gaps (`P1`):**
   - `upload_resume` (`backend/app/api/v1/resumes.py`) buffers `await file.read()` with no byte-size cap and relies only on filename extension without magic-byte MIME validation.
   - No request rate limiting exists on auth (`login`/`register`), resume upload, or Copilot chat endpoints.
   - `copilot_service.py` does not strip or quarantine prompt-injection strings from user queries or uploaded text before optional LLM synthesis, and `docs/security/THREAT_MODEL.md` does not exist yet.
4. **Architecture & Maintainability Debt (`P1`–`P2`):**
   - Frontend UI contains two massive monolithic files: `frontend/components/app/screen-growth.tsx` (**3,410 lines**) and `frontend/components/app/screen-core.tsx` (**2,752 lines**), with duplicated `MiniScore` and page-header components and low ARIA/landmark coverage (`aria-*`: 8 in `screen-growth.tsx`, 16 in `screen-core.tsx`, 3 in `screen-phase3.tsx`, 2 in `screen-phase4-account.tsx`).
   - Backend contains `~40+` unbounded `.all()` queries across endpoints/services (`admin.py`, `outcomes.py`, `resumes.py`, `settings.py`, `market_service.py`, `recruiter_service.py`) that lack explicit limits or pagination bounds.
5. **AI/Agent Governance, Observability & CI/CD Gaps (`P1`–`P2`):**
   - `MultiAgentOrchestrator` (`backend/app/agents/orchestrator.py`) runs a static 10-step loop without a typed tool registry, per-agent timeout/retry budget, conditional stage skipping, run cancellation, or structured tool-call/model-version traces.
   - `Analysis` persists `scoring_version` (`"1.0"`) but omits `embedding_model`, `taxonomy_version`, `extractor_version`, and `prompt_version`; no persisted user feedback table for extraction/recommendation quality review exists; Copilot grounding/prompt-injection/retrieval-regression suites are missing from `backend/eval/`.
   - `/metrics` (`backend/app/api/v1/health.py`) exports only 3 gauges (`uptime`, `scoring_version`, `healthy`), with no HTTP latency/error counters, agent duration/failure counters, or structured `X-Request-ID` logging/global sanitized exception handler.
   - `.github/workflows/ci.yml` does not exist; `docker-compose.yml` configures `backend` with privileged `skillora_owner` instead of runtime `skillora_app` and sets browser `NEXT_PUBLIC_API_URL` to internal Docker DNS `http://backend:8000/api/v1`.

---

## 2. Complete 27-Feature Maturity Audit Matrix

| # | Feature | Functional Status | Current Maturity | Target Maturity | Key Empirical Gaps Identified |
|---|---|---|---|---|---|
| 1 | Authentication | `TESTED` | `HARDENED` | `OPERATIONALLY_VERIFIED` | Session-scoped `set_config(..., false)` in `auth.py` & `dependencies.py`; lacks auth brute-force rate limiting and formal threat-model trace. |
| 2 | Candidate Profile | `TESTED` | `HARDENED` | `OPERATIONALLY_VERIFIED` | Coexists inside monolithic `screen-core.tsx`; ARIA labeling sparse; relies on unbounded `CandidateSkill` fetches. |
| 3 | Resume Upload | `PARTIAL` | `FUNCTIONAL` | `HARDENED` | Unbounded `await file.read()`, no magic-byte MIME validation, session-scoped `set_config(..., false)`, optional `tesseract=None` on host. |
| 4 | Resume Intelligence | `PARTIAL` | `FUNCTIONAL` | `HARDENED` | No extractor version stamped per analysis/extraction, no persisted user extraction-error feedback loop, optional `tesseract=None` on host. |
| 5 | Skill Taxonomy | `TESTED` | `HARDENED` | `OPERATIONALLY_VERIFIED` | Taxonomy version & DAG hash not persisted on `Analysis` snapshots for historical auditability. |
| 6 | Evidence Intelligence Engine | `PARTIAL` | `FUNCTIONAL` | `HARDENED` | Review endpoint exists, but extraction feedback is not logged as structured review telemetry and inline dispute/reason guidance can be clearer. |
| 7 | Job Description Analysis | `TESTED` | `FUNCTIONAL` | `HARDENED` | Synchronous `compute_skill_demand_context` inside `compare_jobs` reloads full public jobs/requirements; prompt-injection sanitization needed for pasted JDs. |
| 8 | Job Ingestion | `TESTED` | `HARDENED` | `OPERATIONALLY_VERIFIED` | Does not compute/persist `pgvector` 384-d embeddings into `jobs` on ingestion, forcing runtime CPU re-encoding. |
| 9 | Hybrid Skill Matching | `TESTED` | `FUNCTIONAL` | `OPERATIONALLY_VERIFIED` | **Primary `P0` bottleneck:** `GET /api/v1/jobs` takes `3121.64ms` p50 (`4.57` RPS) re-encoding up to 400 jobs inline on the event loop; `Vector(384)` unused. |
| 10 | Five-Dimensional Compatibility | `TESTED` | `HARDENED` | `OPERATIONALLY_VERIFIED` | Weights/bounds spec-locked (`check_spec_lock.py`), but `Analysis` lacks `embedding_model`, `taxonomy_version`, `extractor_version`, and `prompt_version` metadata. |
| 11 | Skill Gap Analysis | `TESTED` | `FUNCTIONAL` | `OPERATIONALLY_VERIFIED` | Lives inside monolithic `screen-core.tsx`; unbounded `.all()` queries in gap/analysis lookups. |
| 12 | Explainability Engine | `TESTED` | `FUNCTIONAL` | `HARDENED` | Clear limitation disclosures exist, but model/version lineage is incomplete in UI and exports. |
| 13 | Career Transition Intelligence | `TESTED` | `FUNCTIONAL` | `HARDENED` | Component embedded inside 3,410-line `screen-growth.tsx`; lacks offline transition-ranking regression eval + persisted relevance feedback. |
| 14 | Market Demand Intelligence | `TESTED` | `FUNCTIONAL` | `HARDENED` | `market_service.py` scans all `681` jobs + `12,252` `job_requirements` into Python (`10.68ms` in SQL aggregation vs repeated full-table ORM loads). |
| 15 | Career What-If Simulator | `TESTED` | `FUNCTIONAL` | `HARDENED` | UI inside monolithic `screen-growth.tsx`; ARIA attributes incomplete on range/toggle controls. |
| 16 | Adaptive Learning Roadmap | `TESTED` | `FUNCTIONAL` | `HARDENED` | UI inside monolithic `screen-growth.tsx`; roadmap generation runs unconditionally even if target skills unchanged. |
| 17 | Project Recommendations | `TESTED` | `FUNCTIONAL` | `HARDENED` | No structured user helpfulness feedback capture or regression check verifying project-gap relevance. |
| 18 | Skill Validation Studio | `TESTED` | `FUNCTIONAL` | `HARDENED` | Embedded inside 3,410-line `screen-growth.tsx`; accessible keyboard semantics need polish. |
| 19 | Portable Skill Passport | `TESTED` | `HARDENED` | `OPERATIONALLY_VERIFIED` | Strong PII/raw-resume boundary; needs threat-model verification and PDF/JSON version metadata completeness. |
| 20 | Career Copilot | `TESTED` | `FUNCTIONAL` | `HARDENED` | Needs explicit prompt-injection detection/neutralization, typed tool registry alignment, and offline grounding + injection eval suite. |
| 21 | Multi-Agent Orchestration | `TESTED` | `FUNCTIONAL` | `HARDENED` | Linear loop with `set_config(..., false)`, no typed tool registry, no per-agent timeouts/retries/conditional skipping/cancellation, no structured trace metadata. |
| 22 | Application Outcome Intelligence | `TESTED` | `HARDENED` | `OPERATIONALLY_VERIFIED` | High-growth query endpoints lack explicit pagination bounds (`limit` defaults missing on list/filter queries). |
| 23 | Dashboard and Analytics | `TESTED` | `FUNCTIONAL` | `HARDENED` | Lives in 2,752-line `screen-core.tsx`; depends on slower market/jobs aggregation paths. |
| 24 | Notifications | `TESTED` | `HARDENED` | `OPERATIONALLY_VERIFIED` | Functional Class C RLS notifications; needs explicit query caps and accessibility focus handling on bell popover. |
| 25 | Settings and Privacy | `TESTED` | `HARDENED` | `OPERATIONALLY_VERIFIED` | Data retention policies undocumented in a formal runbook; PG 16 backup/restore never verified on a test DB. |
| 26 | Recruiter Workspace | `TESTED` | `HARDENED` | `OPERATIONALLY_VERIFIED` | Needs explicit role/ownership authorization matrix tests for new endpoints and threat model coverage. |
| 27 | Admin Intelligence | `TESTED` | `HARDENED` | `OPERATIONALLY_VERIFIED` | Operational `/metrics` too sparse; `admin/metrics` lacks HTTP/agent error/latency telemetry and version inventory. |

---

## 3. Prioritized Technical Debt Backlog (`P0`–`P3`)

### `P0` — Blocking Operational Integrity, Performance & Security Hygiene
- **`TD-001` (`backend/app/services/job_matching.py`, `backend/app/ml/retrieval.py`, `backend/app/models/models.py`):** Persist `Vector(384)` job embeddings in PostgreSQL (`pgvector 0.8.6`) with indexed/vectorized retrieval and offloaded async query encoding, eliminating per-request 400-job CPU encoding (`3121.64ms` -> `<150ms` target).
- **`TD-002` (`backend/app/services/market_service.py`):** Replace full-table Python loads of `Job` (`681` rows) + `JobRequirement` (`12,252` rows) with SQL `GROUP BY` / aggregate queries plus short bounded in-memory caching invalidated on ingest.
- **`TD-003` (`10` backend call sites + `database.py`):** Eliminate unsafe `set_config('app.current_tenant', :tid, false)` across `main.py`, `agents.py`, `auth.py`, `resumes.py`, `dependencies.py`, and `pipeline_service.py` (standardize on transaction-scoped `true` or validated single helper + safe cleanup).
- **`TD-004` (`docs/OPERATIONS.md`, `docs/BACKUP_AND_RECOVERY.md`):** Fix incorrect `PostgreSQL 18` / `app/core/exceptions.py` references, define data retention schedules, and verify real `pg_dump` -> restore -> RLS/row verification -> cleanup on `pgvector/pgvector:pg16`.

### `P1` — High-Value Reliability, Security, Multi-Agent & AI Governance
- **`TD-005` (`backend/app/api/v1/resumes.py`, `backend/app/ml/extractor.py`):** Enforce bounded upload size checks (`MAX_UPLOAD_BYTES`), magic-byte content sniffing (`%PDF-`, ZIP/OOXML `PK\x03\x04`, UTF-8 text validation), filename sanitization, and clean `413`/`415`/`422` errors.
- **`TD-006` (`backend/app/core/rate_limit.py`, `backend/app/api/v1/{auth,resumes,chat}.py`):** Add lightweight in-process sliding-window rate limiting on login/register/refresh, resume uploads, and Copilot chat, with PII-redacted structured logging.
- **`TD-007` (`backend/app/services/copilot_service.py`, `docs/security/THREAT_MODEL.md`):** Add prompt-injection boundary checks & untrusted-text sanitization before optional LLM calls, and publish formal STRIDE Threat Model.
- **`TD-008` (`backend/app/agents/{orchestrator,agents,state,tool_registry}.py`):** Introduce typed `ToolRegistry`, bounded per-agent timeouts + retry with exponential backoff, conditional stage skipping (e.g., skipping redundant resume parsing if parsed sections already supplied or skipping market step cleanly on timeout), explicit run cancellation support, and persisted execution trace details (duration, retries, tool calls, skipped stages, config version).
- **`TD-009` (`models.py`, Alembic `0005`, `analyses.py`, `pipeline_service.py`, `feedback.py`):** Record `embedding_model`, `taxonomy_version`, `extractor_version`, and `prompt_version` on `Analysis` (non-breaking nullable/defaulted columns so historical scores stay untouched), add user feedback table (`user_feedback`) for non-mutating extraction/recommendation quality review, and create Copilot grounding + injection + retrieval regression evals (`backend/eval/`).
- **`TD-010` (`backend/app/main.py`, `backend/app/api/v1/health.py`, `backend/app/core/observability.py`):** Add `X-Request-ID` propagation, PII-safe `structlog` request middleware, sanitized global exception handler (fixing `OPERATIONS.md` discrepancy), and Prometheus metrics for HTTP requests, latency sums, agent failures, and upload rejections.

### `P2` — Maintainability, DevOps & Accessibility Polish
- **`TD-011` (`frontend/components/app/screen-growth.tsx`, `screen-core.tsx`, `shared.tsx`):** Extract shared `PageHeading`/`MiniScore` components and modularize cohesive feature subviews out of `screen-growth.tsx` (3,410 lines) and `screen-core.tsx` (2,752 lines) without changing Obsidian V6 styling or breaking client routes.
- **`TD-012` (Unbounded `.all()` queries across routers/services):** Bound list queries with safe `limit` / offset parameters on high-growth tables (`outcomes`, `audit_logs`, `resumes`, `analyses`, `agent_run_events`).
- **`TD-013` (`docker-compose.yml`, `frontend/Dockerfile`, `.github/workflows/ci.yml`):** Fix Compose least-privilege role (`skillora_app` + `migrate` service) and browser-reachable `NEXT_PUBLIC_API_URL`, add cross-platform Next `start` support (`next start -H 0.0.0.0`), and author CI pipeline covering pytest, `check_spec_lock.py`, `audit.py`, `typecheck`, `lint`, `build`, and E2E smoke.
- **`TD-014` (`frontend` a11y + feedback UI):** Upgrade ARIA labels, roles, focus rings, keyboard interactions, limitation disclosures, and add persisted user feedback submission UI on extracted skills / recommendations.

### `P3` — Strategic Documentation & Beta Operations
- **`TD-015` (`docs/architecture/decisions/*.md`, `BETA_TESTING_PLAN.md`, `PRODUCTION_READINESS.md`, `PRODUCT_ROADMAP.md`):** Document ADRs, real host hardware/SLA ceilings, cohort rollout plan, and honest phase roadmap.

---

## 4. Phase 5 Dependency & Execution Plan

```
[Audit Complete (This Doc)]
        │
        ├──► Task B (DB Performance Indexes + pgvector Job Embeddings + Backup/Restore Test + 0005 Migration)
        │         └──► Task A (Backend/Frontend Modularity + Duplication Cleanup + Bounded Queries + ADRs)
        │                   └──► Task C (Orchestrator ToolRegistry + Timeouts/Retries/Cancel + Trace)
        │                             └──► Task D (Model/Prompt Version Lineage + User Feedback API + Grounding/Injection Evals)
        │                                       ├──► Task E (Threat Model + Upload MIME/Size + Rate Limit + Prompt Injection + PII Log Redaction)
        │                                       ├──► Task G (Request-ID Telemetry + /metrics + Global Error Handler)
        │                                       └──► Task H (Compose + Dockerfile + CI Workflow)
        │                                                 └──► Task I (Frontend Accessibility + Feedback UI + Explainability Polish)
        │                                                           └──► Task F (Re-Benchmark E11 Load Test + Recovery Tests)
        │                                                                     └──► Tasks J, K, L (Beta/Prod Docs + Full Verification Suite + Gate Check)
```

