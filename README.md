# SKILLORA V6 – Autonomous Multi-Agent Career Intelligence System
## Evidence-Grounded, Explainable, Genuine Multi-Agent Workforce Architecture

Skillora V6 is a production-grade, evidence-grounded AI multi-agent platform designed for workforce and career intelligence. It bridges candidate profiles and industry requirements through a deterministic, explainable 5-Dimensional scoring engine, 10 collaborative AI agents, and a high-performance Next.js 15 frontend.

---

## 1. System Architecture Overview

```mermaid
flowchart TD
    User([Candidate / Recruiter]) --> NextJS[Next.js 15 Frontend<br/>:3000]
    NextJS -->|REST API & SSE / WebSocket| FastAPI[FastAPI Backend Engine<br/>:8000]
    
    subgraph MultiAgentPlane [10 Autonomous AI Agents & Control Plane]
        Orchestrator[Control Plane Orchestrator]
        A1[1. ResumeAgent - Document & Section Parsing]
        A2[2. SkillAgent - Canonical Taxonomy Normalization]
        A3[3. JobAgent - Requirement Decomposition]
        A4[4. GapAgent - 5-D Engine & Critical Set Q]
        A5[5. MarketAgent - Holt Exponential Demand Forecast]
        A6[6. RecommendationAgent - Career Pathway Strategy]
        A7[7. LearningRoadmapAgent - Kahn Topological Graph]
        A8[8. ExplainabilityAgent - Grounded Natural Language]
        A9[9. ReportAgent - Dossier & Radar PDF Synthesis]
        A10[10. ValidationAgent - Invariant & Zero-Ceiling Auditor]
        
        Orchestrator --> A1 --> A2 --> A3 --> A4 --> A5 --> A6 --> A7 --> A8 --> A9 --> A10
    end
    
    FastAPI --> Orchestrator
    FastAPI --> Postgres[(PostgreSQL 16 + pgvector + pgcrypto + RLS<br/>:5433)]
```

---

## 2. Key Differentiators & Principles

1. **Genuine 10-Agent Collaboration:** Each agent has a distinct bounded role, system prompt, input/output contract, and progress target (10% to 100%).
2. **Exact 5-Dimensional Scoring Engine:**
   $$\text{Readiness} = 0.35 \cdot S_{\text{skill}} + 0.30 \cdot S_{\text{critical}} + 0.15 \cdot S_{\text{semantic}} + 0.10 \cdot S_{\text{exp}} + 0.10 \cdot S_{\text{market}}$$
   - **Zero-Credit Ceiling:** If base evidence is 0, effective credit remains strictly 0 regardless of self-reported proficiency.
   - **Monotonicity:** Increasing proficiency never decreases score.
   - **Critical Requirement Set $Q$:** Identified dynamically via labor market frequency ($\ge 60\%$) and NetworkX PageRank centrality ($\ge 60\text{th}$ percentile).
3. **Statutory Non-Hiring Disclaimer:**
   > *"This score is a job-specific compatibility indicator, not a hiring probability or a guarantee of employment."*
4. **Governance, Privacy, Vector Scaling & Operations (Phase 5 Hardened):**
   - **Database & Vector Indexing:** PostgreSQL 16 (`pgvector`, `pgcrypto`, `pg_trgm`) under Alembic revision `0005_phase5_indexes_governance` with HNSW `pgvector(384)` job embeddings (`761/761` backfilled), composite/partial indexes, SQL `GROUP BY` market aggregation (`GET /api/v1/jobs` improved from `4.57 RPS` to `32.01 RPS` / `p50 3121.64ms -> 342.42ms`), and `FORCE ROW LEVEL SECURITY` across `26` protected tables (`skillora_app`, `skillora_ingest`, `skillora_definer`).
   - **Controlled Multi-Agent Execution & Lineage:** Typed `ToolRegistry`, `asyncio.wait_for` stage timeouts, bounded retries, conditional stage skip, cooperative `POST /api/v1/agents/cancel/{run_id}`, `execution_trace`, per-analysis AI/ML lineage (`embedding_model`, `taxonomy_version`, `extractor_version`, `prompt_version`, `config_hash`), and `FeedbackWidget` review queue (`POST /api/v1/feedback`).
   - **Security, Rate Limiting & Telemetry:** Casbin RBAC, append-only `audit_logs`, AES-256 `PgpEncryptedText` PII columns, AES-256-GCM `.enc` uploads with `10 MiB` + magic-byte verification, `SlidingWindowRateLimiter`, `prompt_guard.py` (`E12`: `5/5` injection cases neutralized), `X-Request-ID` PII-redacted `structlog` logs, and Prometheus `/metrics`.
   - **Architecture, Readiness & DR Docs:** [ARCHITECTURE.md](docs/ARCHITECTURE.md), [THREAT_MODEL.md](docs/security/THREAT_MODEL.md), [BACKUP_AND_RECOVERY.md](docs/BACKUP_AND_RECOVERY.md), [BETA_TESTING_PLAN.md](docs/BETA_TESTING_PLAN.md), [PRODUCTION_READINESS.md](docs/PRODUCTION_READINESS.md), and [PRODUCT_ROADMAP.md](docs/PRODUCT_ROADMAP.md).
5. **Obsidian & Amber UI/UX:** Built on Next.js 15 (`screen-core.tsx`, `screen-growth.tsx`, `screen-market-reports.tsx`, `screen-shared.tsx`, `screen-recruiter.tsx`, `screen-phase4-account.tsx`), Tailwind CSS, GSAP, Recharts, Lucide icons, live API mode (`NEXT_PUBLIC_USE_MOCKS=false`), topbar Notification bell inbox, Outcomes lifecycle tracker, Scoped Recruiter Workspace (`/recruiter`), and Admin Governance view (`/admin`).

---

## 3. Active Local Host URLs

- **Skillora Frontend Web App:** [http://localhost:3000](http://localhost:3000)
- **Skillora Backend API:** [http://127.0.0.1:8000](http://127.0.0.1:8000)
- **Interactive OpenAPI Docs:** [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- **Health Check Endpoints:**
  - Liveness: [http://127.0.0.1:8000/health/live](http://127.0.0.1:8000/health/live)
  - Readiness: [http://127.0.0.1:8000/health/ready](http://127.0.0.1:8000/health/ready)
  - Prometheus Metrics: [http://127.0.0.1:8000/metrics](http://127.0.0.1:8000/metrics)

---

## 4. Seeded Demo Accounts (Opt-In Only via `SEED_DEMO_DATA=true`)

Public self-registration (`POST /api/v1/auth/register`) is restricted to `"candidate"` accounts (`403` for elevated roles). When demo seeding is explicitly enabled via `SEED_DEMO_DATA=true`, the seeded accounts follow [docs/TEST_EVIDENCE.md](docs/TEST_EVIDENCE.md). In default mode (`SEED_DEMO_DATA=false`), candidates register interactively via `/signup`.

---

## 5. Startup & Verification Commands

### Run Backend (PowerShell — Windows `SelectorEventLoop`)
```powershell
cd "d:\Major Project - Resources\Skillora_V6\backend"
python run_server.py
```

### Run Frontend (PowerShell)
```powershell
cd "d:\Major Project - Resources\Skillora_V6\frontend"
pnpm run dev
```

### Verification Suite
- **Backend Audit & Spec Lock:** `python scripts/audit.py` and `python scripts/check_spec_lock.py`
- **Backend Pytest (`69/69` pass):** `python -m pytest -v tests/` (with `TEST_OWNER_DATABASE_URL` and `TEST_INGEST_DATABASE_URL`)
- **Offline & Live ML Evaluations & Load Test:** `backend/eval/*.py` (E1–E12) and `eval/load_test.py` (results in [docs/EVALUATION.md](docs/EVALUATION.md))
- **Frontend Checks & Playwright E2E (`5/5` pass):** `pnpm typecheck`, `pnpm lint`, `node tests/api-real-mode.test.mjs`, `pnpm build`, `pnpm exec playwright test`
- **CI Pipeline:** [.github/workflows/ci.yml](.github/workflows/ci.yml)

