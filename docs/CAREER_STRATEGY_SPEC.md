# SKILLORA V6 — Multi-Horizon Career Strategy & Scenario Optimization Specification

> **Module:** Strategic Career Engine (`app/services/strategy_service.py`, `app/api/v1/strategy.py`)  
> **Version:** 1.0.0 (Phase 6 Final Release)  
> **Status:** Fully Tested (`test_phase6_intelligence.py` PASS, E13 Eval PASS)

---

## 1. Multi-Horizon Strategic Planning Architecture

Traditional career gap analysis provides a static, one-time list of missing skills. SKILLORA's Multi-Horizon Career Strategy transforms static gaps into a structured, executable roadmap partitioned across three distinct temporal horizons.

```mermaid
flowchart LR
    CandidateContext["Candidate Resume + Evidence Graph"] --> StrategyPlanner["Multi-Horizon Strategy Engine"]
    
    StrategyPlanner --> Horizon1["Horizon 1: Immediate (0–3 Months)<br/>High-Impact Fast Wins"]
    StrategyPlanner --> Horizon2["Horizon 2: Tactical (3–12 Months)<br/>Core Competencies & Projects"]
    StrategyPlanner --> Horizon3["Horizon 3: Aspirational (1–3 Years)<br/>High-Centrality Leadership / Pivots"]
    
    Horizon1 --> Knapsack["Greedy Knapsack Scenario Optimizer"]
    Horizon2 --> Knapsack
    Horizon3 --> Knapsack
    
    Knapsack --> PlanOut["Actionable CareerPlan + Milestones"]
```

### 1.1 Temporal Horizons Defined
1. **Immediate Horizon (0–3 Months — Quick Wins):**
   - **Goal:** Rapidly eliminate immediate disqualifiers for target entry/mid roles.
   - **Characteristics:** Skills with low acquisition effort ($< 40$ hours), existing semantic adjacency (cosine $\ge 0.70$), or required in $> 75\%$ of relevant postings.
   - **Deliverables:** Focused tutorials, quick practice assessments, resume keyword alignment.
2. **Tactical Horizon (3–12 Months — Foundational Mastery):**
   - **Goal:** Build robust, defensible engineering capabilities for sustained performance.
   - **Characteristics:** Core technical stacks, architecture frameworks, and system design patterns ($40–120$ hours).
   - **Deliverables:** Production-grade portfolio projects, open-source pull requests, end-to-end applications.
3. **Aspirational Horizon (1–3 Years — Strategic Trajectory):**
   - **Goal:** Prepare for senior, lead, architect, or cross-domain career transitions.
   - **Characteristics:** High-centrality skills in the 529-skill taxonomy DAG identified via NetworkX PageRank, cloud infrastructure, cross-functional leadership.
   - **Deliverables:** Architectural capstone projects, cross-stack certifications, verifiable passport endorsements.

---

## 2. Graph Topology & PageRank Centrality

To identify foundational skills that unlock multiple future pathways, the strategy engine models the career ecosystem as a directed career transition graph $G = (V, E)$.

### 2.1 Graph Definition
- **Vertices ($V$):** Canonical skills in the taxonomy and role clusters.
- **Edges ($E$):** Directed prerequisite and co-occurrence edges between skills. Edge weights $w_{ij}$ reflect labor market co-occurrence frequencies in the 12,252 requirement rows.

### 2.2 PageRank Formulation
The strategic centrality $Q(s)$ of a skill $s$ is computed using the NetworkX PageRank implementation with a damping factor $d = 0.85$:
$$Q(s) = \frac{1 - d}{|V|} + d \sum_{v \in \text{In}(s)} \frac{Q(v)}{\text{Out}(v)}$$
Skills with high PageRank centrality serve as "keystone skills" (e.g. SQL, Git, Docker, Python). Acquiring keystone skills yields maximum leverage across adjacent job roles.

---

## 3. Adaptive Scenario Optimizer (Greedy Knapsack)

When a candidate wants to know "What is the best use of my next 20 hours per month?", the Adaptive Scenario Optimizer determines the mathematically optimal subset of skills to acquire within their effort budget.

### 3.1 Mathematical Formulation
The optimization is modeled as a bounded 0-1 Knapsack problem with precedence constraints:
$$\max \sum_{i \in \text{Gaps}} x_i \cdot \Delta R_i$$
$$\text{subject to} \quad \sum_{i \in \text{Gaps}} x_i \cdot h_i \le B, \quad x_i \in \{0, 1\}$$
$$\text{and} \quad x_j \ge x_i \quad \forall j \in \text{Prerequisites}(i)$$
where:
- $x_i = 1$ if skill $i$ is selected for acquisition, $0$ otherwise.
- $\Delta R_i$ is the projected marginal gain in the 5-D readiness index $R$.
- $h_i$ is the estimated acquisition effort in hours (derived from taxonomy complexity levels: beginner = 20h, intermediate = 50h, advanced = 100h).
- $B$ is the candidate's declared effort budget in hours.

### 3.2 Greedy Approximation Algorithm
Because 0-1 Knapsack is NP-hard, the system applies a greedy density-based algorithm:
1. For each skill $i \in \text{Gaps}$, compute the benefit-to-cost ratio:
   $$\rho_i = \frac{\Delta R_i}{h_i}$$
2. Sort candidates in descending order of $\rho_i$.
3. Sequentially select skills that satisfy prerequisite dependencies until budget $B$ is exhausted.
4. Calculate projected readiness:
   $$R_{\text{projected}} = R_{\text{baseline}} + \sum_{i \in \text{Selected}} \Delta R_i$$

> [!IMPORTANT]
> **Ceiling Invariant Guarantee:** The optimizer projects potential gain $\Delta R$ under simulation. Simulated skills are strictly flagged with `is_simulated=True` and do not modify the verified evidence graph until validated by evidence.

---

## 4. Database Schema

```sql
-- Class C FORCE ROW LEVEL SECURITY tables
CREATE TABLE career_plans (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL,
    user_id UUID NOT NULL,
    target_role VARCHAR(128) NOT NULL,
    target_horizon VARCHAR(32) NOT NULL DEFAULT 'tactical',
    baseline_readiness FLOAT NOT NULL,
    projected_readiness FLOAT NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE career_milestones (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL,
    plan_id UUID NOT NULL REFERENCES career_plans(id) ON DELETE CASCADE,
    horizon VARCHAR(32) NOT NULL,
    title VARCHAR(128) NOT NULL,
    description TEXT,
    skill_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    estimated_hours INT NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'pending',
    target_completion_date DATE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

---

## 5. API Reference

- **`POST /api/v1/strategy/plans`:**
  - Generates or updates the candidate's personalized 3-horizon strategy plan.
- **`GET /api/v1/strategy/transition-graph`:**
  - Returns the graph structure of reachable role transitions with PageRank centrality.
- **`POST /api/v1/strategy/optimize-scenario`:**
  - Request: `{ "effort_budget_hours": 60, "target_job_id": "job-101" }`
  - Response: Selected skills, total effort, projected readiness gain, and milestone schedule.

