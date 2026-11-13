# Skillora Architecture & System Design
**Document Version:** 3.0.0 (Phase 7 Final Release — 2026-11-13)  
**System:** Explainable Multi-Agent AI System for Skill-Gap Detection, Workforce Intelligence & Institutional Analytics

---

## 1. System Overview & Core Philosophy
Skillora is an explainable career-intelligence platform built on a deterministic multi-agent state graph. Rather than deploying black-box LLMs for scoring or authorization, Skillora employs **10 typed, specialized AI agents** that coordinate across an immutable state graph.

```mermaid
flowchart TD
    subgraph Client["Next.js 15 Client (Obsidian & Amber Glow)"]
        UI["Web UI: Dashboard, Analyzer, Simulator, Passport, Intelligence, Ecosystem"]
        WS["WebSocket Replay & Stream"]
    end

    subgraph API["FastAPI Modular Monolith (Phase 6 Final)"]
        Router["API Gateway / Routers + Rate Limiter + Upload Magic-Byte Guard"]
        Telemetry["RequestTelemetryMiddleware (X-Request-ID, PII Redaction, Prometheus /metrics)"]
        AuthMiddleware["Argon2id + Casbin RBAC"]
        RLSMiddleware["PostgreSQL RLS Context Injection + commit_and_rearm() Reset"]
    end

    subgraph Intelligence["Phase 6 Intelligence & Ecosystem Engines"]
        EGraph["Evidence Graph & Decay Engine"]
        Strategy["Multi-Horizon Strategy & Knapsack Optimizer"]
        PassportV2["Verifiable Passport v2 + HMAC Integrity"]
        Webhooks["Signed Webhooks & Ecosystem Adapters"]
        LearnOpt["Continuous Outcome Learning (k >= 30)"]
    end

    subgraph Agents["10-Agent Controlled Orchestration Engine"]
        Orchestrator["MultiAgentOrchestrator (ToolRegistry, Timeout, Retry, Skip, Cancel, Trace)"]
        A1["1. ResumeAgent"]
        A2["2. SkillAgent"]
        A3["3. JobAgent"]
        A4["4. GapAgent"]
        A5["5. MarketAgent"]
        A6["6. RecommendationAgent"]
        A7["7. LearningRoadmapAgent"]
        A8["8. ExplainabilityAgent"]
        A9["9. ReportAgent"]
        A10["10. ValidationAgent"]
    end

    subgraph Database["PostgreSQL 16 + pgvector Multi-Tenant Engine"]
        ClassA["Class A: Global Reference (Skills, ESCO/ONET, Open Resources)"]
        ClassB["Class B: Hybrid Jobs (Public / Private)"]
        ClassC["Class C: Tenant-Isolated RLS (Resumes, Analyses, Evidence, Strategy, Portfolios)"]
        Crypto["pgcrypto AES-256 PII + AES-256-GCM Uploads + Encrypted Vault"]
    end

    UI --> Router
    WS <--> Router
    Router --> Telemetry
    Telemetry --> AuthMiddleware
    AuthMiddleware --> RLSMiddleware
    RLSMiddleware --> Orchestrator
    RLSMiddleware --> Intelligence
    Orchestrator --> A1 --> A2 --> A3 --> A4 --> A5 --> A6 --> A7 --> A8 --> A9 --> A10
    Agents <--> Database
    Intelligence <--> Database
```

---

## 2. 10-Agent State Graph Workflow
The multi-agent workflow operates over an immutable `AnalysisState` object. Each agent executes discrete state transitions and returns typed state patches:

```mermaid
sequenceDiagram
    autonumber
    actor User as Candidate / Recruiter
    participant Orch as MultiAgentOrchestrator
    participant R as ResumeAgent
    participant S as SkillAgent
    participant J as JobAgent
    participant G as GapAgent
    participant M as MarketAgent
    participant Rec as RecommendationAgent
    participant L as LearningRoadmapAgent
    participant E as ExplainabilityAgent
    participant Rep as ReportAgent
    participant V as ValidationAgent

    User->>Orch: POST /api/v1/agents/run
    Orch->>R: Ingest & Parse Resume (PDF/DOCX/TXT)
    R-->>Orch: Extracted Sections & OCR Quality
    Orch->>S: Normalize Skills & Bind Evidence
    S-->>Orch: Canonical Skills + Sentence Offsets
    Orch->>J: Parse Job Description Requirements
    J-->>Orch: Required / Preferred / Optional Set
    Orch->>G: Compute 5-D Compatibility & Gaps
    G-->>Orch: S_skill, S_critical, S_sem, S_exp, S_mkt
    Orch->>M: Analyze Labor Market Frequencies & Trends
    M-->>Orch: 4-Quarter Holt Forecast
    Orch->>Rec: Generate Role & Job Recommendations
    Rec-->>Orch: Close Matches & Stretch Roles
    Orch->>L: Build Prerequisite-Aware Roadmap
    L-->>Orch: Kahn Topological Sort (Phase 1, 2, 3)
    Orch->>E: Generate Grounded Explanations
    E-->>Orch: Reason Codes & Citations
    Orch->>Rep: Compile Executive Report
    Rep-->>Orch: PDF / Visual Snapshot
    Orch->>V: Invariant & Invariant Audit
    V-->>Orch: Mathematical & Safety Approval
    Orch-->>User: Terminal State: COMPLETED (WebSocket Stream)
```

---

## 3. Database Multi-Tenancy & Security Classification
PostgreSQL 16 (`pgvector/pgvector:pg16`, compatible with PG 16–18) enforces tenant isolation using `FORCE ROW LEVEL SECURITY` across three explicit table classes:

```mermaid
classDiagram
    class ClassA_GlobalReference {
        +UUID id
        +VARCHAR name
        +VARCHAR esco_id
        +VARCHAR onet_id
        +skills
        +market_trends
        +educational_resources
    }

    class ClassB_HybridJobs {
        +UUID id
        +UUID tenant_id (NULLABLE)
        +VARCHAR title
        +TEXT description
        +jobs
        +job_requirements
    }

    class ClassC_TenantIsolated {
        +UUID id
        +UUID tenant_id (NOT NULL)
        +TEXT email (PgpEncryptedText)
        +resumes
        +analyses
        +skill_gaps
        +roadmap_items
        +agent_runs
        +agent_run_events
        +candidate_profiles
        +simulation_scenarios
        +candidate_projects
        +skill_assessment_attempts
        +chat_sessions
        +chat_messages
        +tailored_resumes
        +notifications
        +consent_records
        +recruiter_review_notes
        +candidate_shares
        +evidence_conflict_decisions
        +skill_history_events
        +career_plans
        +career_milestones
        +market_alert_subscriptions
        +market_alert_events
        +learning_resource_progress
        +portfolio_artifacts
        +passport_share_links
        +copilot_action_proposals
        +external_integration_tokens
        +departments
        +academic_programs
        +cohorts
        +cohort_memberships
        +courses
        +course_skill_mappings
        +advisor_notes (PgpEncryptedText)
        +institutional_roadmap_templates
        +curriculum_gap_cache
        +institutional_import_logs
    }

    class DualTenant_Shares {
        +UUID id
        +UUID tenant_id
        +UUID organization_id
        +UUID candidate_id
        +institutional_data_shares
    }

    ClassA_GlobalReference <|-- ClassB_HybridJobs : Enriches
    ClassB_HybridJobs <|-- ClassC_TenantIsolated : Evaluates
```

- **Class A (Global Reference):** Shared canonical taxonomy, macro market benchmarks, and open educational resources catalog. Writable only by ingestion roles.
- **Class B (Hybrid):** Job postings. `tenant_id IS NULL` represents public listings; `tenant_id NOT NULL` represents recruiter/candidate private job descriptions.
- **Class C (Tenant-Isolated):** Strictly isolated candidate and recruiter data. Every query requires `app.current_tenant` to match the row's `tenant_id`.

---

## 4. Phase 6 Advanced Intelligence & Ecosystem Engine

```mermaid
flowchart TD
    subgraph Evidence["Evidence & Longitudinal Intelligence"]
        ResumeUpload["Resume Extraction"] --> Graph["Candidate Evidence Graph"]
        GitHubSync["GitHub & Portfolio Extraction"] --> Graph
        Graph --> Decay["Freshness Decay Engine w(t)=exp(-lambda*t)"]
        Graph --> Conflicts["Contradiction Resolution Protocol"]
    end

    subgraph Planning["Multi-Horizon Strategy & Optimization"]
        Decay --> StrategySvc["Multi-Horizon Career Strategy"]
        StrategySvc --> Immediate["Immediate (0-3mo)"]
        StrategySvc --> Tactical["Tactical (3-12mo)"]
        StrategySvc --> Aspirational["Aspirational (1-3yr)"]
        StrategySvc --> Knapsack["Greedy Knapsack Scenario Optimizer"]
    end

    subgraph TrustEcosystem["Trust & Ecosystem Integration"]
        Graph --> PassportV2["Verifiable Skill Passport v2"]
        PassportV2 --> HMAC["SHA256 Canonical Hash + HMAC-SHA256"]
        Webhooks["Signed Webhooks (X-Skillora-Signature, X-Skillora-Timestamp)"]
        Adapters["Zero-Cost Adapters (Free LMS, RSS, GitHub)"]
    end
```

---

## 5. Outcome Flywheel & Continuous Governance
Skillora includes an opt-in outcome logging engine designed for long-term weight calibration against real-world candidate outcomes:

```mermaid
flowchart LR
    Analysis["Immutable Compatibility Analysis Snapshot"] --> Outcome["Consented Outcome Logging (applied, interviewed, hired, rejected)"]
    Outcome --> Storage["Encrypted Feedback Store"]
    Storage --> Admin["skillora_analytics Cross-Tenant Aggregation"]
    Admin --> Gate["k >= 30 Candidate Cohort Gate"]
    Gate --> Evaluation["Bootstrap CI & Transition Calibration Engine"]
    Evaluation --> Review["Panel / Human Calibration Governance"]
    Review -.-> Tuning["Pathway Updates (Core 5-D Frozen)"]
```

---

## 6. Phase 7 Institutional Career Intelligence & Workforce Analytics

```mermaid
flowchart TD
    subgraph MultiTenant ["Multi-Tenant Workspaces (PostgreSQL 16 RLS)"]
        Org["Organizations & Memberships (RBAC)"] --> Acad["Academic Hierarchy (Departments, Programs, Cohorts)"]
        Acad --> CSV["RFC-4180 CSV Student Onboarding"]
    end

    subgraph Curriculum ["Curriculum Intelligence"]
        CourseCat["Course Catalog"] --> Syllabus["Syllabus AI Skill Extraction"]
        Syllabus --> ReviewQueue["Human-in-the-Loop Review (pending_review, approved, rejected)"]
        ReviewQueue --> Coverage["Program Taxonomy Coverage Pct"]
        ReviewQueue --> MarketGap["Curriculum-to-Market Gap Analyzer (Real DB Jobs Benchmark)"]
    end

    subgraph Analytics ["Workforce & Advisor Analytics"]
        Shares["Candidate Data Shares (Explicit Consent & Scopes)"] --> Advisor["Career Advisor Workspace"]
        Advisor --> Notes["Advisor Guidance Notes (AES-256 PgpEncryptedText)"]
        Shares --> Heatmap["Cohort Competency Heatmap (< 5 Small-Cell Suppression)"]
        Shares --> Outcomes["Placement Analytics (n >= 30 Protection Gate)"]
        Curriculum --> Templates["Institutional Roadmap Templates (Candidate Gap Personalization)"]
    end
```

---

## 7. Architecture Decision Records
- **[ADR-001: Modular Monolith](architecture/decisions/ADR-001-modular-monolith.md)** — FastAPI + PostgreSQL 16 + Next.js 15 single-deployable architecture without premature microservices.
- **[ADR-002: pgvector(384) & SQL Aggregation](architecture/decisions/ADR-002-pgvector-and-sql-aggregation.md)** — Precomputed HNSW-indexed `Job.embedding` (`<=>` cosine distance in SQL) + SQL `GROUP BY` market aggregation (`32.01 RPS` on `GET /jobs` vs `4.57 RPS` baseline).
- **[ADR-003: Controlled Agent Orchestrator](architecture/decisions/ADR-003-controlled-agent-orchestrator.md)** — Typed `ToolRegistry`, `asyncio.wait_for` timeouts, bounded transient retries, conditional stage skipping, cooperative `POST /agents/cancel/{run_id}`, and `execution_trace`.
- **[ADR-004: AI Version Lineage & Governance Feedback](architecture/decisions/ADR-004-ai-version-lineage-and-feedback.md)** — Per-analysis `embedding_model`/`taxonomy_version`/`extractor_version`/`prompt_version`/`config_hash` lineage and human-reviewed `user_feedback` queue.
- **[ADR-005: Evidence Graph & Time-Decay Weighting](architecture/decisions/ADR-005-evidence-graph.md)** — Time-decayed evidence weights $w(t) = e^{-\lambda \Delta t}$ with human conflict resolution and immutable snapshot history.
- **[ADR-006: Verifiable Passport HMAC & Signed Webhooks](architecture/decisions/ADR-006-verifiable-passport-and-webhooks.md)** — Constant-time HMAC-SHA256 credential integrity and 5-minute anti-replay webhook delivery window.
- **[ADR-007: Multi-Tenant Institutional Workspaces & RLS](architecture/decisions/ADR-007-multi-tenant-institutional-workspaces.md)** — PostgreSQL RLS Class C table isolation, dual-tenant consent sharing, and AES-256 encrypted advisor guidance notes.
