# SKILLORA V6 — Phase 6: Advanced Career Intelligence, Ecosystem Integration & Continuous Learning

> **Phase:** Phase 6 Final Release  
> **Release Date:** 2026-11-12  
> **Workspace:** `D:\Major Project - Resources\Skillora_V6`  
> **Status:** Fully Implemented, Mathematically Verified, Evaluated (E13 PASS), 75/75 Backend Tests PASS, 6/6 Live Playwright E2E Tests PASS

---

## 1. Executive Summary & Architectural Scope

Phase 6 evolves SKILLORA V6 from a single-point gap analysis tool into an **interconnected, longitudinal career intelligence and trust ecosystem**. It deepens candidate personalization, introduces multi-horizon strategic pathway planning, incorporates open educational resources, verifies project and code artifacts, and enables tamper-evident credential verification and secure webhook integrations.

Crucially, Phase 6 preserves all existing core guarantees:
- **Locked 5-Dimensional Scoring Engine:** The weights $(0.35, 0.30, 0.15, 0.10, 0.10)$ and damping $\alpha = 0.40$ remain strictly frozen.
- **Evidence Ceiling Invariant:** $c_i = 0 \implies c_{\text{eff},i} = 0$ is unconditionally preserved; unevidenced skills cannot fabricate compatibility.
- **Multi-Tenant Isolation:** PostgreSQL 16 `FORCE ROW LEVEL SECURITY` across 39 isolated tables, with `commit_and_rearm()` ensuring background asynchronous workers maintain tenant isolation.
- **Cryptographic PII Protection:** Transparent ORM `PgpEncryptedText` (AES-256) and AES-256-GCM encrypted upload storage.
- **Responsible-AI Disclaimers:** All recommendations represent diagnostic career development aids, never hiring probability predictors or automated rejection mechanisms.

---

## 2. Core Phase 6 Intelligence Capabilities

```mermaid
flowchart TD
    subgraph EvidenceIntelligence["Evidence & Longitudinal Intelligence"]
        Resume["Resume Parser"] --> EvGraph["Candidate Evidence Graph"]
        GitHub["GitHub & Portfolio Parser"] --> EvGraph
        EvGraph --> FreshDecay["Freshness Decay Engine w(t) = exp(-lambda*t)"]
        EvGraph --> ConflictRes["Contradiction Resolution Quarantine"]
    end

    subgraph StrategyPlanning["Multi-Horizon Strategy & Optimization"]
        FreshDecay --> StrategyEng["Multi-Horizon Strategy Planner"]
        StrategyEng --> H1["Immediate (0-3 Months)"]
        StrategyEng --> H2["Tactical (3-12 Months)"]
        StrategyEng --> H3["Aspirational (1-3 Years)"]
        StrategyEng --> KnapsackOpt["Greedy Knapsack Scenario Optimizer"]
    end

    subgraph EcosystemTrust["Ecosystem Integration & Verifiable Trust"]
        EvGraph --> PassportV2["Verifiable Skill Passport v2"]
        PassportV2 --> HMAC["SHA-256 Canonical Hash + HMAC-SHA256"]
        Webhooks["Signed Webhooks (X-Skillora-Signature, X-Skillora-Timestamp)"]
        Resources["Open Educational Resources (MIT OCW, Khan, MDN)"]
    end

    subgraph GovernanceLearning["Continuous Personalization & Governance"]
        Outcomes["Career Outcomes (k >= 30)"] --> PathwayWeights["Pathway Prior Refinement"]
        Feedback["User Corrections"] --> AdminReview["Curator Review Queue"]
    end
```

### 2.1 Multi-Source Candidate Evidence Graph & Decay Engine
- **Graph Topology:** Represents candidate skills as nodes with timestamped evidence edges connecting to resumes, portfolio projects, and assessment practice checks.
- **Freshness Decay Formulation:** The effective weight $w(t)$ of an evidence claim decays exponentially according to:
  $$w(t) = e^{-\lambda \Delta t}, \quad \lambda = \frac{\ln(2)}{730} \approx 0.00095 \text{ day}^{-1}$$
  where $\Delta t$ is the elapsed time in days from evidence verification. Claims older than 730 days (2 years) drop below a $0.50$ freshness factor.
- **Contradiction Resolution Protocol:** When conflicting proficiency claims arise across different sources (e.g. self-rating vs resume span extraction), the conflict is flagged into `evidence_conflict_decisions` for explicit human confirmation.

### 2.2 Multi-Horizon Career Strategy Planner
Generates structured, achievable career progression trajectories partitioned into three temporal horizons:
1. **Immediate Horizon (0–3 Months):** Focuses on low-effort, high-impact critical gaps to achieve rapid role qualification.
2. **Tactical Horizon (3–12 Months):** Targets core foundational competencies and intermediate portfolio deliverables.
3. **Aspirational Horizon (1–3 Years):** Maps high-centrality, cross-domain skills (analyzed via NetworkX PageRank on the 529-skill taxonomy DAG) enabling lateral or senior promotions.

### 2.3 Adaptive Scenario Optimizer (Greedy Knapsack)
Given a candidate's weekly study budget $B$ (in hours) and a target job requirement set, the optimizer models skill acquisition as a bounded 0-1 Knapsack problem:
$$\max \sum_{i \in \text{Gaps}} x_i \cdot \Delta R_i \quad \text{subject to} \quad \sum_{i \in \text{Gaps}} x_i \cdot h_i \le B, \quad x_i \in \{0, 1\}$$
where $\Delta R_i$ is the marginal gain in the 5-D readiness index and $h_i$ is the estimated acquisition effort.

### 2.4 Verifiable Skill Passport v2 (HMAC Integrity)
- **Canonical Envelope:** Candidate-selected skills, validated projects, and assessment milestones are serialized into normalized canonical JSON.
- **SHA-256 & HMAC-SHA256 Integrity:** A SHA-256 digest of the canonical payload is computed and signed with HMAC-SHA256 using application cryptographic secrets.
- **Verification Endpoint (`POST /api/v1/portfolio/passport/verify`):** Evaluates payload integrity using constant-time string comparison (`hmac.compare_digest`). Any single-bit alteration in claimed skills, dates, or metadata produces an immediate rejection.

### 2.5 Zero-Cost Ecosystem Adapters & Signed Outbound Webhooks
- **Zero-Cost External Adapters:** Connects with keyless public learning APIs, RSS job feeds, and public GitHub repositories without requiring paid external API subscriptions.
- **Encrypted Token Vault:** Third-party credentials and webhook shared secrets are encrypted using AES-256 (`encrypt_vault_secret`) before persistence in `external_integration_tokens`.
- **Signed Outbound Webhooks:** Webhook payloads are signed with `X-Skillora-Signature: sha256=<hex>` and include timestamp header `X-Skillora-Timestamp`. Receivers verify requests within a 5-minute tolerance window to prevent replay attacks.
- **Exponential Backoff:** Deliveries that fail due to target server errors retry up to 3 times with exponential backoff ($2^{\text{attempt}} \times 1\text{s}$) and log to `webhook_delivery_logs`.

### 2.6 Proactive Career Copilot & Action Proposals
- **Non-Invasive Action Proposals:** When Career Copilot identifies high-priority gaps, it formulates pending `copilot_action_proposals` (e.g. enrolling in a learning resource, scheduling a milestone review).
- **Explicit Confirmation:** Proposals are never auto-executed; they require explicit candidate confirmation (`POST /api/v1/analytics/copilot/proposals/{id}/confirm`).
- **Strict Opt-Out Protection:** Candidates who opt out of autonomous assistance are completely excluded from proactive proposals.

### 2.7 Privacy-Preserving Continuous Outcome Learning ($k \ge 30$)
- **Empirical Pathway Calibration:** As candidates record job search outcomes in `career_outcomes`, transition pathway weights are updated to reflect real-world career mobility success.
- **Differential Privacy Cohort Gate:** Cohort aggregations are strictly gated by $k \ge 30$ unique opted-in candidates. Cohorts below 30 return `insufficient_sample_size=True` with empty statistics.
- **Core Invariant Integrity:** Continuous outcome learning updates only non-causal transition pathway priors; the core 5-D compatibility calculation weights remain frozen.

---

## 3. Database Schema Extensions (Alembic `0006_phase6_intelligence`)

Phase 6 adds 11 Class C `FORCE ROW LEVEL SECURITY` tables and 2 system operational tables:
1. `evidence_conflict_decisions`: Quarantined contradiction events and candidate resolution choices.
2. `skill_history_events`: Historical audit trail of skill evidence discoveries and decays.
3. `career_plans`: Candidate multi-horizon career strategies and goals.
4. `career_milestones`: Structured temporal checkpoints within career plans.
5. `market_alert_subscriptions`: Candidate subscriptions to skill demand trend changes.
6. `market_alert_events`: Notifications dispatched when skill demand exceeds thresholds.
7. `learning_resource_progress`: Module-level tracking across open educational platforms.
8. `portfolio_artifacts`: Extracted and confirmed project/code repository evidence.
9. `passport_share_links`: Cryptographically signed passport export links.
10. `copilot_action_proposals`: Pending proactive AI suggestions awaiting user confirmation.
11. `external_integration_tokens`: Encrypted secret store for third-party adapters.
12. `webhook_delivery_logs`: Operational delivery attempts, latencies, signatures, and retries.
13. `user_feedback_records`: Human-in-the-loop candidate corrections and triage queue.

---

## 4. Verification & Testing Evidence Summary

- **Backend Pytest Suite:** **`75 passed, 6 warnings in 36.85s`** (zero failures, zero regressions across 21 test suites).
- **Evaluation E13 (`backend/eval/phase6_intelligence_eval.py`):** **`12455.2ms`**, **`all_invariants_passed=True`** (strategy abstention, evidence decay, Knapsack gain, HMAC tamper verification, $k \ge 30$ gate, and webhook replay rejection).
- **Code Audit & Spec Lock:** Clean audit with zero violations; spec lock validated `SCORING_VERSION = "1.0"`.
- **Frontend Quality:** `pnpm typecheck` (0 errors), `pnpm lint` (0 errors), `tests/api-real-mode.test.mjs` (3 pass, 0 fail), Next.js 15 production build compiled successfully.
- **Live Playwright E2E:** **`6 passed (1.1m)`** including `phase6-live.spec.ts` covering live Evidence Graph rendering, Multi-Horizon Strategy generation, Free Resource browsing, Portfolio artifact confirmation, and Verifiable Passport v2 HMAC check.

