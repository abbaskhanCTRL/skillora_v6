# SKILLORA V6 — Final AI/ML & Scoring Validation Report (Phase 8 Final)

**Document Version:** 1.0.0 (Phase 8 Sign-Off)  
**Verification Date:** 2026-11-13  
**Evaluator:** AI/ML Evaluation Specialist & Applied ML Architect  
**Evaluation Evidence:** `backend/eval/results/*.json`, `test_golden_anchor.py`, `test_scoring_task_e.py`, `test_taxonomy_task_a.py`, `test_job_matching_task_f.py`, `test_market_task_d.py`, `test_agents_task_g.py`  

---

## 1. Executive Summary

SKILLORA V6's intelligence systems have been independently audited, mathematically verified, and benchmarked. The platform provides explainable, evidence-grounded career decision support.

> [!IMPORTANT]
> **Mandatory Disclaimer:** SKILLORA compatibility scores indicate job-specific skill and evidence alignment. They are **NOT** hiring probabilities, automated candidate rejection scores, or guarantees of employment.

---

## 2. Five-Dimensional Scoring Engine Lock & Mathematical Verification

### A. Approved Scoring Formula & Coefficients
The composite compatibility indicator $R$ is computed strictly according to the approved formula:
$$R = w_{skill} S_{skill} + w_{critical} S_{critical} + w_{semantic} S_{semantic} + w_{exp} S_{exp} + w_{market} S_{market}$$

- **Dimension Weights:**
  - Skill Compatibility ($w_{skill}$): `0.35`
  - Critical Requirement Coverage ($w_{critical}$): `0.30`
  - Semantic Alignment ($w_{semantic}$): `0.15`
  - Experience Alignment ($w_{exp}$): `0.10`
  - Market Alignment ($w_{market}$): `0.10`
  - Total Sum: $\sum w_i = 1.00$ (Verified via `scripts/check_spec_lock.py`)
- **Mathematical Constants:**
  - Damping Coefficient ($\alpha$): `0.40`
  - Semantic Weight Multiplier ($\beta$): `0.50`
  - Cosine Similarity Threshold: `0.75` (Dense retrieval cosine threshold `0.82`)
  - Evidence Credit Multipliers:
    - Exact match / Canonical alias: `1.00`
    - Semantic match: `0.85`
    - Related skill match (DAG 1-hop): `0.40`
  - Evidence Quality Weights: Verified/Certification `0.30`, Direct Experience `0.25`, Project/Portfolio `0.25`, Self-Reported `0.20`
  - Zero-Evidence Ceiling ($c=0$): Any unverified or zero-evidence skill claim produces $S_{skill} = 0$.
  - Missing-Dimension Weight Renormalization: Dynamically rescales available weights when optional dimensions are unavailable; withholds readiness score if critical skill data is absent.

### B. Golden Anchor Verification (`test_golden_anchor.py`)
The canonical Backend Developer benchmark candidate was executed against the locked scoring engine:
- **Expected Skill Score:** $S_{skill} = 47.43$
- **Actual Evaluated Score:** $S_{skill} = 47.43$
- **Delta:** `0.0000` (Exact mathematical agreement)
- **Monotonicity Tests:**
  - Increasing self-proficiency strictly increases or maintains score (`test_proficiency_monotonicity`: PASSED).
  - Increasing verified years of experience strictly increases score (`test_experience_monotonicity`: PASSED).
  - Unverified claim ceiling strictly enforced (`test_c_zero_ceiling`: PASSED).
  - Renormalization on missing market data produces normalized sum (`test_missing_dimensions_renormalization`: PASSED).

---

## 3. Canonical Skill Taxonomy & Normalization Engine

- **Source File:** `backend/data/taxonomy/skills.json`
- **Canonical Skills Count:** `529`
- **Aliases Count:** `735`
- **Directed Prerequisite Edges:** `263`
- **Graph Topology:** Directed Acyclic Graph (DAG) verified with NetworkX. Cycle count: `0`. Collision count: `0`.
- **Extraction Regex Boundaries:** Boundary-safe regexes prevent substring false positives (`C++` vs `C`, `Node.js` vs `js`, `R` vs words ending in 'r').
- **Taxonomy Lineage:** Versioned as `skills-json-v1` via `app/core/lineage.py`. No unreviewed mutations permitted.

---

## 4. Dense Retrieval & Hybrid RRF Job Matching

- **Model:** `sentence-transformers/all-MiniLM-L6-v2` (`384` dimensions).
- **Storage:** Vector embeddings indexed via PostgreSQL `pgvector` HNSW (`ix_jobs_embedding_hnsw`).
- **Hybrid Matching Algorithm:**
  - Dense cosine similarity computed via PostgreSQL SQL `<=>` operator.
  - Lexical / canonical skill overlap computed via exact taxonomy matches.
  - Reciprocal Rank Fusion (RRF) with constant $k = 60$:
    $$\text{RRF}(d) = \sum_{m \in \{\text{dense}, \text{lexical}\}} \frac{1}{k + r_m(d)}$$
- **Benchmark Performance (Evaluation E3):**
  - NDCG@10: `1.0000`
  - MRR: `1.0000`
  - Latency: `87.18 ms` per hybrid vector search query.

---

## 5. Market Demand Intelligence & Forecasting

- **Data Sources:** Real active jobs in PostgreSQL (`761` postings, `12,252` requirements).
- **Deduplication:** SHA-256 fingerprinting on `(title, company, description)`.
- **Forecasting Algorithm:** Holt linear trend model with chronological period sorting.
  - Requires minimum of 4 observations (`holt_min_observations: 4`).
  - Slices with $< 4$ observations return explicit status `unavailable` without fabricating projections.

---

## 6. Multi-Horizon Career Strategy & Scenario Optimizer

- **Multi-Horizon Strategy:** Partitions career recommendations into 3 distinct horizons:
  - Immediate (0–3 months): Low-effort bridging skills.
  - Tactical (3–12 months): High-impact career pathway pivots.
  - Aspirational (1–3 years): Advanced multi-skill transitions.
- **Adaptive Scenario Optimizer:**
  - Solves effort-constrained skill acquisition using a greedy Knapsack formulation.
  - Respects prerequisite dependencies in the taxonomy DAG.
  - Upholds the $c=0$ ceiling: Simulated skills project potential compatibility increases but remain uncredited until verified.

---

## 7. Evidence Intelligence & Time-Weighted Decay

- **Decay Formula:** Time-weighted evidence modeling follows exponential decay:
  $$w(t) = e^{-\lambda \Delta t}, \quad \lambda = \frac{\ln(2)}{730} \approx 0.00095 \text{ day}^{-1}$$
  Half-life is exactly 2 years ($730$ days).
- **Contradiction Detection:** Conflicting skill proficiency or experience dates between resume and portfolio artifacts trigger quarantine in `evidence_conflict_decisions`.
- **Human Resolution:** Conflicting claims require candidate confirmation; automatic overwrite is prohibited.

---

## 8. Career Copilot & Prompt Injection Guardrails

- **Grounding Mode:** Deterministic tool-calling engine (`copilot_service.py`).
- **Available Grounded Tools:** `get_candidate_profile`, `get_latest_analysis`, `get_skill_gaps`, `get_roadmap_items`, `get_market_trends`, `get_career_transitions`.
- **Citations:** Every claim generated in Copilot responses carries explicit citations pointing to candidate profile, resume spans, or job requirements.
- **Safety & Prompt Injection Defense:**
  - Input text from resumes and job descriptions is scrubbed by `prompt_guard.py`.
  - Rejects system override attempts, jailbreaks, and cross-tenant retrieval attempts.
  - Evaluation E12 confirmed zero prompt leakage and honest abstention on missing analysis.

---

## 9. 10-Agent Multi-Agent Orchestration Graph

- **Orchestration Engine:** `app/agents/orchestrator.py` manages 10 specialist agents:
  1. `ResumeAgent`
  2. `TaxonomyAgent`
  3. `JobAgent`
  4. `MatchingAgent`
  5. `CompatibilityAgent`
  6. `GapAgent`
  7. `ExplainabilityAgent`
  8. `RecommendationAgent`
  9. `RoadmapAgent`
  10. `ValidationAgent`
- **Execution Properties:**
  - Asynchronous pipeline execution writing persisted `AgentRun` and `AgentRunEvent` rows.
  - RLS-safe database checkpointing using `commit_and_rearm()` to prevent session leakage.
  - Real-time WebSocket event replay via `/ws/agents/{run_id}`.

---

## 10. Synthetic Evaluation Controls & Limitations

- **Honest Provenance:** Datasets used in benchmarks (e.g., `sample_resumes.json`, `sample_jobs.json`) carry explicit `is_synthetic=true` disclosures.
- **No Fabricated Human Labels:** Inter-rater agreement in `eval/gold/spot_check.csv` is honestly recorded as pending manual expert ratings.
- **Zero Hallucinated Metrics:** All metrics cited in this report originate from verbatim execution of `phase7_institutional_eval.py`, `test_golden_anchor.py`, and `test_scoring_task_e.py`.

