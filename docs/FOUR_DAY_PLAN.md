# SKILLORA V6 — Four-Day Completion Plan (Phase 1–4 Execution Roadmap)

> **Constraint Guardrails:** No rebuild from scratch; preserve V6 visual design; preserve locked 5-D scoring weights/formula (`spec/constants.yaml`); zero paid APIs; zero fabricated scores or silent mock fallbacks in live mode; every milestone gated by real command & test execution.

---

## Day 1 — Infrastructure, Database Migrations, Security & De-Mocking Foundations (Phase 1 — Code Complete / Owner DB Gated)

### Goals
Unblock PostgreSQL 18 + Alembic, lock down authentication/RBAC/WS security, enforce secret hygiene, and strip silent mock fallbacks from live frontend/backend flows.

### Tasks (Phase 1 Execution Record)
1. **Environment & Toolchain Hygiene — COMPLETED**
   - Audited actual imports across `backend/` (`app`, `scripts`, `tests`, `eval`); split clean dependency files into `backend/requirements.txt`, `backend/requirements-dev.txt`, and `backend/requirements-optional.txt`; updated `backend/.github/workflows/ci.yml` to install `requirements-dev.txt`.
   - Removed the external `frontend/node_modules` junction pointing to `manus_sample2` (target untouched) and ran self-contained `pnpm install --frozen-lockfile` (`+458` packages); added `".agents/**"` ignore to `frontend/eslint.config.mjs`. Playwright CLI `1.64.0` lists 4 E2E tests (browser revision `1248` download remains for live/full E2E step).
2. **Database, Extensions, RLS, Secrets & Alembic Unblock — CODE COMPLETE (OWNER PG SETUP PENDING)**
   - Added PostgreSQL-only enforcement (SQLite prohibited across `config.py`, `database.py`, `alembic/env.py`, `rotate_pii_key.py`), bounded `DB_CONNECT_TIMEOUT=5`s startup/readiness checks with sanitized errors, and gated `SEED_DEMO_DATA=false` / `SEED_DEMO_ADMIN=false` by default in `config.py` / `seed.py`.
   - Demoted Redis to optional (`REDIS_URL=None`, compose `profiles: ["optional"]`) and disabled the nonexistent `app.worker.celery_app` target in `backend/Dockerfile`.
   - Archived legacy unused `backend/data/skillora_v5.db` cleanly to `backend/data/archive/skillora_v5.db.legacy.bak`.
   - Initialized `backend/alembic.ini`, `backend/alembic/env.py`, and `backend/alembic/versions/0001_baseline_schema_and_rls.py` (16 tables, RLS, `audit_logs` trigger, `SECURITY DEFINER` helpers) and replaced `AUTO_CREATE_TABLES` default to `False`.
   - Cleared hardcoded secrets/passwords across `config.py`, compose files, `k8s/manifests.yaml`, scripts, and tests (`production`/`staging` fail-closed; dev/test ephemeral secret synthesis), created root `.gitignore`, and migrated `psycopg2` references to `psycopg` v3.
   - **Remaining Owner Action:** Local `postgresql-x64-18` on `5432` rejects `.env` credentials (`5433` closed, Docker stopped); owner must provision PG credentials or start Docker Postgres before running `alembic upgrade head` online.
3. **Auth, RBAC & Silent Mock Removal — COMPLETED**
   - Removed `skillora-demo` cookie auth & `get_optional_current_user` demo fallback; enforced `get_current_user` on protected routes including `/resumes/download-tailored`, `/skills/{id}/assessment`, `/dashboard`, `/gaps`, `/recommendations`, `/roadmaps`.
   - Locked `POST /auth/register` to `"candidate"`, removed hardcoded password bypasses, disabled OAuth/password-reset stubs (`501`), enforced `token_type` (`access` vs `refresh`) and refresh hash verification.
   - Enforced Casbin `require_permission("admin", "read")` on all 6 `/admin/*` endpoints and `/outcomes/admin/analytics`, restricted `/jobs/paste` `is_public`, removed duplicate `DELETE /jobs/{job_id}`, and enforced single-use `ws_ticket` + `verify_run_ownership` on `/ws/agents/{run_id}`.
   - Defaulted `frontend/lib/api.ts` `useMocks` to `false` and removed catch/`>= 500` `mockRequest()` and fake `Blob` fallbacks, removed `"sample-analysis-01"` fallback in `analyses.py`, and fixed `Simulator`/`WorkspaceScreen`/`ReportsScreen` live fallbacks in `screen-growth.tsx`.

### Day 1 Verification Gate Status
- **Passed (`exit 0`):** `python scripts/check_spec_lock.py`, `python scripts/audit.py`, `python -m alembic upgrade head --sql` (`446` lines), `pytest -v tests/test_phase1_security.py tests/test_golden_anchor.py tests/test_multi_agent_pipeline.py` (`21/21`), `node --test tests/api-real-mode.test.mjs` (`3/3`), `pnpm typecheck` (`0` errors), `pnpm lint` (`0` errors, `1` warning), `pnpm build`.
- **Blocked Pending Owner PostgreSQL Setup:** `alembic upgrade head` online execution, `/health/ready -> 200` against PostgreSQL 18, and the `8/32` live-PostgreSQL tests in `pytest -v tests/` (`24/32` pass without live PG).

---

## Day 2 — Taxonomy, Real Market & Job Data, Orchestrator & Scoring Integrity (**COMPLETED — VERIFIED IN PHASE 2**)

### Goals
Eliminate hardcoded market/job/agent payloads, make `/agents/run` genuinely asynchronous with real WebSocket telemetry & replay, ingest real free job datasets, and wire PostgreSQL market/taxonomy signals cleanly into `ScoringEngine` and Hybrid RRF retrieval.

### Completed Deliverables & Verified Checks
1. **Taxonomy & Reversible Schema Migration (`0002_phase2_schema_extensions`):**
   - Cleaned `backend/data/taxonomy/skills.json` (`529` canonical skills, `735` aliases, `263` directed edges, `0` cycles, `0` collisions) and verified PostgreSQL seeding via `scripts/data/seed_taxonomy.py --verify` and `tests/test_taxonomy_task_a.py` (`6/6`).
   - Added Alembic revision `0002_phase2_schema_extensions` (`Job` provenance/salary/URL/dedup columns + partial unique indexes, `Skill.canonical_id` unique, `MarketTrend` extensions, Class C RLS-protected `AgentRun`) and verified `upgrade -> downgrade -1 -> upgrade`.
2. **Free Idempotent Job Ingestion (`test_job_ingestion_task_c.py` `4/4`):**
   - Built `app/services/job_ingestion.py` (`LocalCsvJobAdapter`, `LocalSampleJsonAdapter`, `RemotiveFeedAdapter`, `ArbeitnowFeedAdapter`) and `scripts/data/ingest_jobs.py`; seeded `678` public jobs (`161 historical`, `14 public_feed`, `500 synthetic`, `3 manual`) and `11,936` requirements without fabricating salary/experience defaults.
3. **Real Market Demand Intelligence & Chronological Holt Forecasting (`test_market_task_d.py` `4/4`):**
   - Replaced static constants in `market.py` and `MarketAgent` with `app/services/market_service.py` and `holt_forecast_with_status` (`>= 4` chronological observations or explicit `unavailable`); `eval/forecast_backtest.py` passes (`0.66` MAE Holt vs `4.66` Naive, `85.8%` reduction).
4. **5-D Scoring Integrity & Hybrid RRF (`k=60`) Retrieval (`test_scoring_task_e.py` `4/4`, `test_job_matching_task_f.py` `3/3`):**
   - Connected DB market demand maps & NetworkX PageRank centrality ($Q$) into `ScoringEngine`, enforced `unavailable`/`None` dimension semantics & `INV-006`/`INV-007` readiness withholding, weighted `evidence_quality`, separated `retrieval_score` from `skill_match_pct`, and aligned `check_spec_lock.py` + `test_golden_anchor.py` (`5/5`).
5. **Canonical 10-Agent Async Execution & WS Replay (`test_agents_task_g.py` `4/4`):**
   - Unified `AGENT_PIPELINE` from `orchestrator.get_agent_definitions()`, added persisted `AgentRun` async background execution, removed synthetic `100%` unexecuted statuses, replaced hardcoded `RecommendationAgent`/`LearningRoadmapAgent` stubs, and added PostgreSQL `AgentRunEvent` WS replay.

### Day 2 Verification Gate (**ALL PASSED ON 2026-11-12**)
- `python scripts/audit.py` -> **PASS (`0` violations)** | `python scripts/check_spec_lock.py` -> **PASS**
- `python -m pytest -v tests/` -> **`57 passed, 0 failed`** across all 12 test suites against live PostgreSQL 16 + `pgvector`
- `pnpm typecheck`, `pnpm lint`, `pnpm build`, `node --test tests/api-real-mode.test.mjs` -> **ALL PASS (`3/3` real-mode tests)**
- Live `python run_server.py` -> `/health/live -> 200`, `/health/ready -> 200` (`database: connected`).

---

## Day 3 — End-to-End Candidate Intelligence & Missing Candidate Features (Layer 4)

### Goals
Wire every candidate screen to real backend persistence and implement Project Recommendations, Skill Validation Studio persistence, Kahn topological roadmaps, grounded Copilot, and Portable Skill Passport.

### Tasks
1. **Profile, JD Analyzer & Job Compare (#2, #7)**
   - Add persistent `CandidateProfile` fields/endpoints (name, title, years experience, education, projects) wired to `ProfileScreen` and `Settings`.
   - Persist `POST /jobs/manual` analyses into `Job`/`Analysis`/`SkillGap` (remove `78` / `max(60, ...)` dummy math) and implement real multi-job comparison in `POST /jobs/compare`, wiring `JobCompare` UI to it.
2. **Career Transitions, Simulator & Explainability (#11, #12, #13, #15)**
   - Replace hardcoded `88.0/74.0/68.0` roles in `RecommendationAgent` & `/recommendations` with real 5-D scoring across candidate profile and active DB `Job` corpus + gap rationales.
   - Fix `analyses.py:500` (`candidate_years` from candidate's extracted resume), replace frontend `"sample-analysis-01"` with user's active `analysis_id`, unlock dynamic skills in `Simulator` UI, and remove `localScore` live fallback.
3. **Adaptive Learning Roadmap (Kahn Sort) & Project Recommendations (#16, #17)**
   - Implement genuine Kahn topological sort over `TaxonomyGraph` prerequisite edges in `LearningRoadmapAgent` (removing `"LangGraph"` and fake URL fallbacks), add `PATCH /roadmaps/{item_id}` to persist completion, and wire `RoadmapScreen` to `GET/PATCH /roadmaps` (replacing mock `roadmap` + `sessionStorage`).
   - Add `ProjectRecommendation` generation (agent/service + `GET /projects/recommendations` + UI card integration) grounded in the candidate's critical/missing `SkillGap`s.
4. **Skill Validation Studio & Portable Skill Passport (#18, #19)**
   - Add DB-backed skill assessment questions/attempts (`GET/POST /skills/{id}/assessment`) generating real taxonomy/evidence-aligned questions, computing measured proficiency, updating `CandidateSkill.measured_proficiency`, and wiring `Assessment` UI away from mock `quiz`.
   - Build Portable Skill Passport (`GET /passport` + signed/scoped shareable JSON/verification token endpoint + frontend view/export) summarizing verified skills, evidence spans, assessment scores, and target role readiness snapshots.
5. **Career Copilot & Reports (#20)**
   - Refactor `backend/app/api/v1/chat.py`: delete dead code (`112-180`), remove fabricated `74/100` & `Benchmark standard-01`, ground responses strictly against persisted `Resume`/`Analysis`/`SkillGap`/`RoadmapItem`/`MarketTrend` (returning clear "upload resume / run analysis first" guidance when absent), add conversation persistence + feedback, and verify `reports.py` PDF export without `"74/100"` fake fallback or unauthenticated `tailor` defaults.

### Day 3 Verification Gate
- Candidate full journey tested via live API: Register -> Upload Resume -> Ingest/Select Job -> Multi-Agent Run -> Gaps -> Simulator -> Transitions -> Roadmap (Kahn + persistent check) -> Assessment (persisted measured score) -> Copilot (verified citations) -> PDF Report & Skill Passport.

---

## Day 4 — Governance, Outcomes, Notifications, Recruiter & Admin, Evals & Full E2E (Layer 5)

### Goals
Complete Notifications, Settings/Privacy, Outcomes empirical analytics, Recruiter Workspace, Admin Intelligence, replace synthetic eval scripts, and pass full Backend + Live Frontend E2E suites.

### Tasks
1. **Notifications, Settings & Privacy (#24, #25)**
   - Add `Notification` & user preference models (`GET /notifications`, `PATCH /notifications/{id}/read`, preference persistence `PATCH /settings/preferences`) wired to topbar bell popover and `Settings` toggles.
   - Implement real `DELETE /auth/me` (or PII anonymization/cascade delete) and data export (`GET /auth/me/export`) enabling the disabled Settings account action, and confirm `pgcrypto` PII encryption roundtrip (`test_pgcrypto_aes256_roundtrip`, `test_pii_key_rotation`).
2. **Application Outcome Intelligence (#22)**
   - Remove default `"analysis-default-01"`, `78.0`, fake performance dicts, and `"rem-01"` from `outcomes.py`; compute real due reminders (`14` days post-roadmap/analysis) and real statistical correlation/MAE in `/admin/outcomes/analytics` & `/outcomes/admin/analytics` when `n >= 30` (explicitly returning `insufficient_sample: true` / `null` when `n < 30`).
3. **Recruiter Workspace & Admin Intelligence (#26, #27)**
   - Add RBAC-protected `/recruiter/*` endpoints (role job posting management, anonymized candidate fit ranking via 5-D engine, cohort gap aggregation) and Recruiter UI route/workspace preserving V6 design.
   - Strip hardcoded fallbacks from `admin.py` (`/admin/users`, `/admin/tenants`, `/admin/audit`, `/admin/agents/runs`, `/admin/outcomes/analytics`), enforcing strict admin RBAC & audit logging.
4. **Honest ML Evaluations & Full Test Verification**
   - Fix `eval/calibration_eval.py` (evaluate real `ScoringEngine` output rather than `np.random`) and `eval/forecast_backtest.py` (backtest over ingested `MarketTrend` series rather than 5 hardcoded arrays); regenerate `eval/results/*.json` honestly.
   - Run full `pytest -v backend/tests/` (`17/17` + new feature/authz tests passing against PostgreSQL 18).
   - Run frontend `tsc --noEmit`, `eslint .`, `next build`, and Playwright E2E suite (covering live API mode with real backend + PostgreSQL + mock preview mode separately).

### Day 4 Exit Gate (**VERIFIED COMPLETE ON 2026-11-12**)
- **PASSED:** Zero P0/P1 blockers open; zero mock fallbacks in live mode (`api-real-mode.test.mjs` `3/3`); `0004_phase4_governance (head)` migrated; `scripts/encrypt_existing_uploads.py` (`97` files encrypted, `0` plaintext remaining); `scripts/audit.py` & `scripts/check_spec_lock.py` clean; `pytest -v tests/` **`64 passed, 0 failed`**; `pnpm typecheck && pnpm lint && pnpm build` clean; Playwright Chromium `phase4-live.spec.ts` **`1 passed (16.2s)`**; E1–E11 evaluations saved in `backend/eval/results/*.json`; fresh evidence recorded in [TEST_EVIDENCE.md](TEST_EVIDENCE.md) & [EVALUATION.md](EVALUATION.md).

