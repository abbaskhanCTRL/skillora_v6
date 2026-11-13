# SKILLORA V6 — Feature Dependency Map

---

## Dependency Architecture

```mermaid
flowchart TD
    L0["Layer 0: Infra & Tooling\n(Postgres 18 + pgvector + pgcrypto + RLS,\nAlembic, Redis, Python deps, local node_modules)"]
    L1["Layer 1: Zero-Trust Auth, RBAC & API Boundary\n(Remove mock fallbacks, demo cookie bypass,\nself-admin signup, protect /admin/* & WS tickets)"]
    L2A["Layer 2A: Skill Taxonomy\n(Seed 548 ESCO/O*NET skills + DAG)"]
    L2B["Layer 2B: Resume Upload & Intelligence\n(PDF/DOCX/TXT/OCR + Evidence Extractor)"]
    L2C["Layer 2C: Job Ingestion & Schema\n(salary_range, is_active, MarketTrend aggregation)"]
    L3A["Layer 3A: Multi-Agent Orchestrator & WS\n(Async background execution + DB event replay)"]
    L3B["Layer 3B: Hybrid Retrieval & 5-D Scoring\n(RRF, real S_market, PageRank, unavailable semantics)"]
    L4["Layer 4: Candidate Core Intelligence\n(Profile, Gaps, Explainability, Simulator,\nTransitions, Roadmap Kahn Sort, Projects,\nSkill Validation, Copilot, Reports, Passport)"]
    L5["Layer 5: Platform & Governance\n(Outcomes, Notifications, Settings & Privacy,\nRecruiter Workspace, Admin Intelligence,\nReal Evals + Full Pytest + Live Playwright E2E)"]

    L0 --> L1
    L1 --> L2A & L2B & L2C
    L2A --> L2B & L2C
    L2B & L2C --> L3A & L3B
    L3A --> L3B
    L3B --> L4
    L4 --> L5
```

---

## Strict Implementation Order Matrix

| Layer | Feature / Foundation | Hard Prerequisites | Status (Phase 2) | Unlocks |
|-------|----------------------|--------------------|------------------|---------|
| **0** | PostgreSQL + Extensions + RLS + Alembic + Env/Deps | Local Postgres port/creds alignment or Docker Postgres (`127.0.0.1:5433`, PG16+`pgvector`); `requirements.txt` sync; local `frontend/node_modules` | **Done (Phases 1–2)** | All DB-backed tests (`57/57`), schema migrations (`0002_phase2_schema_extensions`), clean build/typecheck |
| **1** | Authentication (#1), Authz/RBAC, Silent Mock Removal | Layer 0 DB + `RefreshTokenSession` + Casbin policy | **Done (Phase 1)** | Secure Candidate Profile (#2), Resume Upload (#3), Settings (#25), Admin Intelligence (#27), WS Auth |
| **2** | Skill Taxonomy (#5) | Layer 0 + `skills.json` (`529` canonical skills, `735` aliases, `263` DAG edges) seeding | **Done (Phase 2)** | Evidence Extractor (#4/#6), Job Parsing (#7/#8), PageRank centrality in Scoring (#10), Roadmap DAG (#16) |
| **2** | Resume Upload (#3) & Intelligence (#4) & Evidence (#6) | Layer 1 (auth ownership) + Layer 2 (Taxonomy) + `pytesseract`/`nh3` | **Core Done (Phase 2)** | Candidate Profile (#2), Hybrid Matching (#9), 5-D Compatibility (#10), Multi-Agent Run (#21), Passport (#19) |
| **2** | Job Ingestion (#8) & JD Analysis (#7) & Market Demand (#14) | Layer 0 (`Job` schema update + `MarketTrend` / live DB aggregation) + Layer 2 (Taxonomy) | **Done (Phase 2)** | Hybrid Skill Matching (#9), `S_market` in 5-D Compatibility (#10), Career Transitions (#13), Job Compare |
| **3** | Multi-Agent Orchestration (#21) | Layer 1 (WS ticket auth) + Layer 2 (Resume, Job, Taxonomy) | **Done (Phase 2)** | Live `/workspace` UI trace, async persisted `AgentRun`, `Analysis`, `SkillGap`, `RoadmapItem` |
| **3** | Hybrid Skill Matching (#9) & 5-D Compatibility (#10) | Layer 2 (Embeddings, Market aggregation, Taxonomy PageRank, Evidence) + Layer 3 (Orchestrator) | **Done (Phase 2)** | Skill Gap Analysis (#11), Explainability (#12), What-If Simulator (#15), Transitions (#13), Reports |
| **4** | Skill Gap (#11), Explainability (#12), Dashboard (#23) | Layer 3 (5-D Compatibility & Orchestrator) | **Done (Phases 3–4)** | Roadmap (#16), Simulator (#15), Copilot (#20), Projects (#17), Reports, Passport (#19) |
| **4** | What-If Simulator (#15), Career Transitions (#13) | Layer 3 (5-D Compatibility) + Layer 2 (`Job` corpus, `Resume` years) | **Done (Phase 3)** | Grounded scenario planning and non-hardcoded role recommendations |
| **4** | Adaptive Roadmap (#16) & Project Recommendations (#17) | Layer 2 (Taxonomy DAG edges) + Layer 4 (Skill Gaps) | **Done (Phase 3)** | Persistent milestone progress, project portfolio guidance, outcome check-in readiness |
| **4** | Skill Validation Studio (#18) & Portable Skill Passport (#19) | Layer 2 (Candidate Profile/Evidence) + Layer 4 (Skill Gaps / Roadmap / Assessments) | **Done (Phase 3)** | Verified measured proficiency updates feeding re-scoring (#10) and sharable Passport artifact |
| **4** | Career Copilot (#20) | Layer 2–4 persisted `Resume`, `Analysis`, `SkillGap`, `RoadmapItem`, `MarketTrend` | **Done (Phase 3)** | Non-fabricating grounded Q&A with real DB citations |
| **5** | Outcomes (#22), Notifications (#24), Settings & Privacy (#25) | Layer 1 (Auth/Crypto/RLS) + Layer 4 (Analyses, Roadmaps, Reports) | **Done (Phase 4)** | Empirical cohort `n >= 30` gating, due reminders, real account/PII deletion, `.enc` encryption & preferences |
| **5** | Recruiter Workspace (#26) & Admin Intelligence (#27) | Layer 1 (RBAC) + Layer 4/5 (Candidate consent shares, Jobs, AuditLog, Outcomes) | **Done (Phase 4)** | Role-isolated consent sharing (`/recruiter`), masked admin telemetry (`/admin`), full `64/64` pytest + Chromium E2E |

