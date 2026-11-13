# SKILLORA V6 — Final Build Context (Phase 7 Final Release)

> **Phase 0 Audit Date:** 2026-11-12  
> **Phase 1–4 Release Date:** 2026-11-12  
> **Phase 5 Productization Date:** 2026-11-12  
> **Phase 6 Ecosystem Release Date:** 2026-11-12  
> **Phase 7 Institutional Release Date:** 2026-11-13  
> **Workspace:** `D:\Major Project - Resources\Skillora_V6`  
> **Scope:** Authoritative architectural, runtime, security, governance, scoring, retrieval, multi-agent, institutional career intelligence, curriculum benchmarking, and workforce analytics baseline observed directly in source code and executed commands.

---

## 1. Repository Overview & Current Architecture

Skillora V6 pairs a **FastAPI modular backend** with a **Next.js 15 frontend** backed by **PostgreSQL 16 + `pgvector` + `pgcrypto` + `FORCE ROW LEVEL SECURITY`**.

### Backend (`backend/`)
- **Entrypoint & Windows Launcher:** `backend/app/main.py` (`title="Skillora"`, `version="1.0.0"`) and `backend/run_server.py` (configures `asyncio.SelectorEventLoop` on Windows so `psycopg` v3 async pooling runs reliably).
- **Bounded Startup & Readiness (`app/main.py`, `app/api/v1/health.py`):** Runs `check_database_readiness(timeout_seconds=settings.DB_CONNECT_TIMEOUT)` (default `5s`). HTTP `/health/live -> 200` even if DB is down; `/health/ready -> 200` (`503` otherwise) with `scoring_version="1.0"` and `model="all-MiniLM-L6-v2 (lazy_ready)"`. `AUTO_CREATE_TABLES=False`, `SEED_DEMO_DATA=False`, `SEED_DEMO_ADMIN=False`.
- **Authentication, Security & Pre-Auth RLS (`app/api/v1/auth.py`, `scripts/setup_rls.py`):**
  - Argon2id password hashing, HMAC blind-index lookup via `SECURITY DEFINER` `lookup_user_for_auth`, typed JWT access tokens + rotating refresh sessions verified via `SECURITY DEFINER` `lookup_refresh_session_for_auth` (owned by `skillora_definer`, executed by `skillora_app`), single-use WS tickets, Casbin RBAC (`candidate`, `recruiter`, `admin`), and strict `POST /auth/register` candidate-only lock (`403` on elevated self-registration).
  - Account lifecycle: `POST /auth/change-password`, `DELETE /auth/me` (cascades tenant/user rows, unlinks encrypted upload artifacts, preserves tamper-proof blind-indexed `DELETE` audit log).
- **PII & Upload Encryption (`app/core/crypto.py`, `app/models/models.py`, `app/core/storage.py`, `scripts/encrypt_existing_uploads.py`):**
  - ORM-level `PgpEncryptedText` (`pgcrypto` symmetric AES-256 hex) encrypts `User.email`, `Resume.raw_text`, `CareerOutcome.comment`, `RecruiterReviewNote.note_text`, and Phase 7 `AdvisorNote.note_text`.
  - External integration tokens are stored encrypted via `encrypt_vault_secret()` using `APP_PII_KEY`.
  - Uploaded resume files are stored encrypted on disk (`.enc`, AES-256-GCM via `APP_PII_KEY` / `PII_ENCRYPTION_KEY`); `scripts/encrypt_existing_uploads.py` backfilled `97` legacy files and updated `116` resume DB paths (`0` plaintext upload files remaining).
- **Canonical 10-Agent Async Orchestrator (`app/agents/orchestrator.py`, `app/agents/agents.py`, `app/api/v1/agents.py`, `app/main.py`):**
  - Unified 10-agent registry (`ResumeAgent` -> `SkillAgent` -> `JobAgent` -> `GapAgent` -> `MarketAgent` -> `RecommendationAgent` -> `LearningRoadmapAgent` -> `ExplainabilityAgent` -> `ReportAgent` -> `ValidationAgent`).
  - `POST /api/v1/agents/run` persists `AgentRun`, executes `orchestrator.run_pipeline()` via `asyncio.create_task`, persists `AgentRunEvent`, `Analysis`, `SkillGap`, and `RoadmapItem` records, and emits completion/failure notifications cleanly.
  - Background async execution utilizes `commit_and_rearm()` to preserve transaction-local `app.current_tenant` context under PostgreSQL 16 `FORCE ROW LEVEL SECURITY`.
- **Phase 3–7 Services & Routers (`app/services/`, `app/api/v1/`):**
  - Phase 3: `profile_service.py`, `candidate_context.py`, `recommendation_service.py`, `roadmap_service.py` (Kahn topological sort + cycle detection), `project_service.py`, `assessment_service.py` (`is_validated_exam=False`), `passport_service.py`, `copilot_service.py`.
  - Phase 4: `notification_service.py` (`/notifications/*`), `outcomes.py` (CRUD, status workflow, milestones, archive, search/filter, 14-day reminders, research opt-in consent, RBAC-gated `/outcomes/admin/analytics` alias), `recruiter_service.py` & `recruiter.py` (`CandidateShare` `/shares/*`, scoped `/recruiter/candidates`, `/recruiter/jobs`, `/recruiter/compare` advisory 5-D scoring, `RecruiterReviewNote`, raw resume & PII strictly withheld), `settings.py` (independent `/settings/consents`, `/settings/preferences`, `/settings/api-keys`, `/settings/export`), and `admin.py` (`/admin/metrics`, `/admin/health/ready`, `/admin/agents/runs`, `/admin/audit`, `/admin/users` masked PII, `/admin/tenants`, `/admin/outcomes/analytics` gated at `n >= 30` unique opted-in candidates).
  - Phase 5: Rate-limiting, caching, idempotency, dead-letter monitoring, circuit breaker, query performance optimizations.
  - Phase 6: `evidence_service.py`, `strategy_service.py`, `resources_service.py`, `portfolio_service.py`, `integrations_service.py`, `analytics_service.py`.
  - Phase 7:
    - `institution_service.py` & `app/api/v1/institutions.py`: Multi-tenant organization lifecycle, RBAC memberships (`org_owner`, `inst_admin`, `career_advisor`, `faculty`, `inst_analyst`, `placement_officer`), academic hierarchy (departments, academic programs, cohorts), bulk RFC-4180 CSV student onboarding, candidate-controlled granular data shares (`/institutions/shares/*`).
    - `curriculum_service.py`: Course catalog management, syllabus AI skill extraction with evidence snippets & confidence, human-in-the-loop review queue (`pending_review`, `approved`, `rejected`), program taxonomy coverage calculation, and empirical Curriculum-to-Market Gap Analyzer benchmarking against live database job postings (`/institutions/{org_id}/programs/{id}/market-gap`).
    - `institutional_analytics_service.py`: Privacy-preserving cohort skill intelligence with small-cell suppression ($< 5$), cross-cohort competency heatmaps, career advisor workspace with AES-256 encrypted confidential guidance notes, departmental roadmap templates personalizable by candidates, consented placement analytics ($n \ge 30$ protection gate), and institutional report bundles (JSON preview + RFC-4180 CSV exports).

### Frontend (`frontend/`)
- **Framework:** Next.js `15.5.27`, React `19.3.0`, TypeScript `5.9.3`, Tailwind CSS `3.4.19`, Zustand `5.0.15`, TanStack React Query `5.104.1`, Recharts `3.10.1`, jsPDF `4.2.1`, Playwright `1.64.0`.
- **Live API Default (`frontend/lib/api.ts`):** `useMocks = process.env.NEXT_PUBLIC_USE_MOCKS === "true"` (`false` in `.env.example` & `.env.local`); propagates network and `>= 500` errors cleanly (`tests/api-real-mode.test.mjs` `3/3` pass).
- **Phase 3–7 UI Integration:**
  - Routes: `/dashboard`, `/resume`, `/profile`, `/jobs`, `/analyzer`, `/gaps`, `/workspace`, `/roles`, `/simulator`, `/assessment`, `/roadmap`, `/projects`, `/resources`, `/market`, `/evidence`, `/strategy`, `/portfolio`, `/integrations`, `/reports`, `/passport`, `/copilot`, `/outcomes`, `/settings`, `/recruiter`, `/admin`, and `/institutional` (Institutional Career Intelligence Workspace).
  - Component: `screen-institutional.tsx` with 9 dedicated workspaces: Overview & Structure, Cohorts & CSV Onboarding, Curriculum Intelligence & AI Extraction, Market Gap Analyzer, Cohort Heatmap ($< 5$ suppression), Career Advisor Workspace (AES-256 encrypted notes), Roadmap Templates, Placement Intelligence ($n \ge 30$), and Reports & CSV Exports.

---

## 2. Database, Migrations & Seeded Corpus State

- **Active PostgreSQL Instance:** Containerized PostgreSQL 16 + `pgvector` (`pgvector/pgvector:pg16`) on `127.0.0.1:5433/skillora_v5` (`skillora_app` runtime role, `skillora_owner` schema owner, `skillora_ingest` ingestion writer, `skillora_definer` pre-auth definer).
- **Alembic Migration History (`backend/alembic/versions/`):**
  - `0001_baseline_schema_and_rls.py`: 16 baseline ORM tables, Class B/C `FORCE ROW LEVEL SECURITY`, `audit_logs` immutability trigger, `SECURITY DEFINER` auth helpers.
  - `0002_phase2_schema_extensions.py`: Job provenance/salary/URL/dedup columns + partial unique indexes, unique `Skill.canonical_id`, `MarketTrend` extensions, Class C RLS-protected `AgentRun`.
  - `0003_phase3_candidate_intelligence.py`: Extended `roadmap_items` + 7 Class C RLS tables.
  - `0004_phase4_governance.py`: `career_outcomes` governance fields and 4 Class C RLS tables.
  - `0005_phase5_indexes_governance.py`: Scalability indexes, idempotency keys, rate limit records, dead-letter queue tables.
  - `0006_phase6_advanced_intelligence.py`: 11 Class C RLS tables and 2 operational tables.
  - `0007_phase7_institutional.py` (**CURRENT HEAD `0007_phase7_institutional (head)`**): Adds 13 institutional models: `organizations`, `organization_memberships`, `departments`, `academic_programs`, `cohorts`, `cohort_memberships`, `institutional_data_shares`, `courses`, `course_skill_mappings`, `advisor_notes`, `institutional_roadmap_templates`, `curriculum_gap_cache`, `institutional_import_logs`.
- **Verified Live Corpus Counts (`skillora_v5`):**
  - `skills`: `529` canonical skills (`735` aliases, `263` directed DAG edges, `0` cycles, `0` alias collisions).
  - `jobs`: `761` total rows (`681` public `tenant_id IS NULL`).
  - `job_requirements`: `12,252` rows.
  - `educational_resources`: 6 curated foundational open-access learning platforms.
- **Archived SQLite Artifact:** `backend/data/archive/skillora_v5.db.legacy.bak`. SQLite is strictly prohibited across application config, DB, Alembic, and scripts.

---

## 3. Locked 5-D Scoring, Retrieval, Forecasting & Evaluations

- **Scoring (`backend/app/ml/scoring.py`, `spec/constants.yaml`):** Weights `(0.35, 0.30, 0.15, 0.10, 0.10)`, $\alpha = 0.40$, $c = 0$ ceiling, NetworkX PageRank centrality ($Q$), `unavailable` / `None` semantics, `INV-006`/`INV-007` withholding + weight renormalization, and weighted `evidence_quality` (`check_spec_lock.py` PASS).
- **Backend Tests:** 87 passed backend tests (`tests/test_*.py`) verifying cryptographic audit immutability, RLS isolation, scoring invariants, passport integrity, webhook authenticity, and institutional multi-tenancy (`12/12` passed in `test_phase7_institutional.py`).
- **Evaluations Executed (`backend/eval/results/*.json`):**
  - E1–E10: Offline evaluations covering skill extraction, retrieval, calibration, fairness, forecast backtesting, and taxonomy coverage.
  - E11: Live `load_test.py` (`1604.61`–`2010.97` RPS on `/health/live`, `110.39` RPS on `/api/v1/resumes`, `0.0%` error rate).
  - E13: `phase6_intelligence_eval.py` (`all_invariants_passed=True`).
  - E14: `phase7_institutional_eval.py` (`1.799s`, `overall_status=PASSED`, 18/18 verified invariants covering multi-tenant cross-org isolation, unconsented student blocking, consented profile scoping, immediate revocation, AES-256 advisor ciphertext storage, AI curriculum extraction, market gap detection, $< 5$ small-cell suppression, $n \ge 30$ placement protection, and JSON/CSV report exports).
- **Security & Vocabulary Audit:** `python scripts/audit.py` returns 0 violations (clean codebase, zero prohibited terms).
- **Frontend Verifications:** `tsc --noEmit` (0 errors), `eslint .` (0 errors), `next build` (exit code 0, successfully compiled).
