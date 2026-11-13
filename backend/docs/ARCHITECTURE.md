# Skillora Architecture & System Design
**Document Version:** 1.0.0 (October 2026)  
**System:** Explainable Multi-Agent AI System for Skill-Gap Detection and Workforce Intelligence

---

## 1. System Overview & Core Philosophy
Skillora is an explainable career-intelligence platform built on a deterministic multi-agent state graph. Rather than deploying black-box LLMs for scoring or authorization, Skillora employs **10 typed, specialized AI agents** that coordinate across an immutable state graph.

```mermaid
flowchart TD
    subgraph Client["Next.js 15 Client (Obsidian & Amber Glow)"]
        UI["Web UI"]
        WS["WebSocket Replay & Stream"]
    end

    subgraph API["FastAPI Modular Monolith"]
        Router["API Gateway / Routers"]
        AuthMiddleware["Argon2id + Casbin RBAC"]
        RLSMiddleware["PostgreSQL RLS Context Injection"]
    end

    subgraph Agents["10-Agent Orchestration Engine"]
        Orchestrator["MultiAgentOrchestrator (State Graph)"]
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

    subgraph Database["PostgreSQL 18 Multi-Tenant Engine"]
        ClassA["Class A: Global Reference (Skills, ESCO/ONET)"]
        ClassB["Class B: Hybrid Jobs (Public / Private)"]
        ClassC["Class C: Tenant-Isolated RLS (Resumes, Analyses, Audits)"]
        Crypto["pgcrypto AES-256 PII Encryption"]
    end

    UI --> Router
    WS <--> Router
    Router --> AuthMiddleware
    AuthMiddleware --> RLSMiddleware
    RLSMiddleware --> Orchestrator
    Orchestrator --> A1 --> A2 --> A3 --> A4 --> A5 --> A6 --> A7 --> A8 --> A9 --> A10
    Agents <--> Database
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
PostgreSQL 18 enforces tenant isolation using `FORCE ROW LEVEL SECURITY` across three explicit table classes:

```mermaid
classDiagram
    class ClassA_GlobalReference {
        +UUID id
        +VARCHAR name
        +VARCHAR esco_id
        +VARCHAR onet_id
        +skills
        +market_trends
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
        +BYTEA email (Encrypted)
        +resumes
        +analyses
        +skill_gaps
        +roadmap_items
        +audit_logs
    }

    ClassA_GlobalReference <|-- ClassB_HybridJobs : Enriches
    ClassB_HybridJobs <|-- ClassC_TenantIsolated : Evaluates
```

- **Class A (Global Reference):** Shared canonical taxonomy and macro market benchmarks. Writable only by ingestion roles.
- **Class B (Hybrid):** Job postings. `tenant_id IS NULL` represents public listings; `tenant_id NOT NULL` represents recruiter/candidate private job descriptions.
- **Class C (Tenant-Isolated):** Strictly isolated user data. Every query requires `app.current_tenant` to match the row's `tenant_id`.

---

## 4. Outcome Flywheel & Continuous Governance
Skillora includes an opt-in outcome logging engine designed for long-term weight calibration against real-world candidate outcomes:

```mermaid
flowchart LR
    Analysis["Immutable Compatibility Analysis Snapshot"] --> Outcome["Consented Outcome Logging (applied, interviewed, hired, rejected)"]
    Outcome --> Storage["Encrypted Feedback Store"]
    Storage --> Admin["skillora_analytics Cross-Tenant Aggregation"]
    Admin --> Evaluation["Bootstrap CI & Correlation Engine"]
    Evaluation --> Review["Panel / Human Calibration Governance"]
    Review -.-> Tuning["Future Weight Adjustments (Frozen in v1.0)"]
```

> [!NOTE]
> Weights in Version 1.0 are strictly frozen design choices. Outcome correlations do not imply causality.

