# SKILLORA V6 — Four-Day Blockers

> Ranked strictly by architectural severity and tracking resolution status across Phases 1–4.

---

## P0 — Immediate System Showstoppers (**ALL RESOLVED IN PHASES 1–2**)

1. **PostgreSQL Port / Credential Mismatch & Startup Hang** — **RESOLVED (Phases 1–2)**
   - **Resolution:** Containerized PostgreSQL 16 + `pgvector` running on `127.0.0.1:5433/skillora_v5`; bounded `DB_CONNECT_TIMEOUT=5`s startup/readiness checks active; `run_server.py` configures Windows `SelectorEventLoop`; `/health/ready` returns `200` and all 57 backend tests pass against PostgreSQL.
2. **Missing Alembic Migration Setup (`alembic/` & `alembic.ini`)** — **RESOLVED (Phases 1–2)**
   - **Resolution:** Migrations `0001_baseline_schema_and_rls` and `0002_phase2_schema_extensions` (`head`) verified reversible (`upgrade -> downgrade -1 -> upgrade`); `scripts/setup_rls.py` configures Class B/C `FORCE ROW LEVEL SECURITY`; unused `skillora_v5.db` archived cleanly.
3. **Authentication & Authorization Bypass / Privilege Escalation** — **RESOLVED (Phase 1)**
   - **Resolution:** Removed `skillora-demo` bypasses, locked registration roles, enforced Argon2id + Casbin RBAC + strict user/tenant ownership + single-use WS tickets (`test_phase1_security.py`, `test_auth_rbac.py`, `test_rls_security.py` pass).
4. **Silent Mock Fallbacks in Live Frontend Mode** — **RESOLVED (Phase 1)**
   - **Resolution:** Default `NEXT_PUBLIC_USE_MOCKS=false` with error propagation verified (`tests/api-real-mode.test.mjs` `3/3`).

---

## P1 — Core Data, Orchestration & Scoring Fabrication (**RESOLVED IN PHASE 2**)

5. **`POST /agents/run`, `GET /agents/status/{run_id}` & WebSocket Trace** — **RESOLVED (Phase 2)**
   - Unified `AGENT_PIPELINE` from `orchestrator.get_agent_definitions()`, added `AgentRun` persistence (`0002`), real async `asyncio.create_task` background execution, honest `pending`/failure states (no fake `100%` completion), and PostgreSQL `AgentRunEvent` WS replay (`test_agents_task_g.py` `4/4`).
6. **Hardcoded Market Data & `ScoringEngine` Hardcoded `S_market` / `evidence_quality`** — **RESOLVED (Phase 2)**
   - `market_service.py` computes real DB-backed Laplace demand maps, chronological Holt forecasts (`holt_forecast_with_status`), and currency-safe salary bands. `ScoringEngine` uses NetworkX PageRank centrality ($Q$), real DB market frequencies, explicit `unavailable` / `None` semantics (`INV-006`/`INV-007` withholding + weight renormalization), and dynamic weighted `evidence_quality` (`test_scoring_task_e.py` `4/4`, `test_market_task_d.py` `4/4`).
7. **Hardcoded RecommendationAgent, Job Ingestion/Matching & Admin Stubs** — **RESOLVED (Phase 2)**
   - Replaced `RecommendationAgent` hardcoded `88/74/68` roles and `LearningRoadmapAgent` fake URLs/`"LangGraph"` fallback with PostgreSQL `search_and_rank_jobs` RRF (`k=60`) and taxonomy-adjacent expansion (`test_job_matching_task_f.py` `3/3`, `test_agents_task_g.py`).
   - Built modular free ingestion pipeline (`LocalCsvJobAdapter`, `LocalSampleJsonAdapter`, `RemotiveFeedAdapter`, `ArbeitnowFeedAdapter`) with `data_provenance` tracking (`test_job_ingestion_task_c.py` `4/4`).
   - Removed fake fallback rows in `admin.py` (`/admin/agents/runs`, `/admin/audit`, `/admin/outcomes/analytics`).

---

## Remaining P1/P2 Items — **ALL CORE ITEMS RESOLVED IN PHASES 3–4**

8. **Candidate Feature Routes & Frontend Wiring (**RESOLVED IN PHASE 3**):**
   - `chat.py` & `copilot_service.py`: Removed dead code and `"74/100"` / `"Benchmark standard-01"` fallback; grounded multi-table Copilot with `tools_invoked`, `grounding_mode`, SSE/JSON output, session history (`/chat/history`), and feedback (`/chat/feedback`).
   - `skills.py` & `assessment_service.py`: Added curated practice rubrics, key-stripped `GET /skills/{id}/assessment`, persisted `SkillAssessmentAttempt` grading, and wired `Assessment` UI + `/skills/assessments/history`.
   - `roadmaps.py`, `analyses.py`, `jobs.py`, `recommendations.py`, `reports.py`, `resumes.py`: Implemented Kahn topological sort (`roadmap_service.py`), What-If scenario persistence (`SimulationScenario`), structured manual JD + inline requirement editing + 5-D `/jobs/compare`, `/recommendations/transitions`, null-safe PDF reports, and source-grounded tailored resume drafting/export — all wired in the frontend.
9. **Governance, Privacy, Recruiter/Admin, Evals & E2E (**RESOLVED IN PHASE 4**):**
   - **Resolved in Phase 4 (`0004_phase4_governance`):** `PgpEncryptedText` ORM encryption (`email`, `raw_text`, `comment`, `note_text`), AES-256-GCM `.enc` upload storage + `97`-file backfill (`0` plaintext remaining), persisted `Notification` inbox + UI bell, `CareerOutcome` lifecycle & `n >= 30` cohort gate, `ConsentRecord` defaults & `DELETE /auth/me`, scoped `CandidateShare` + `/recruiter/*` UI (raw resume withheld), `/admin/*` live metrics + masked users, `lookup_refresh_session_for_auth` RLS refresh fix, E1–E11 executed cleanly, **`64/64` backend pytest pass**, and Chromium Playwright E2E (`1 passed (16.2s)`).
   - **Explicitly Deferred Optional Extras (Non-Blocking):** External `tesseract` OCR binary for image-only scanned PDFs (`requirements-optional.txt`), external OAuth/email reset providers (`501`), and `< 30` opted-in real users awaiting empirical production cohort accumulation.
