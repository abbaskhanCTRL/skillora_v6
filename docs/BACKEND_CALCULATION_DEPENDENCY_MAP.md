# SKILLORA V6 — BACKEND CALCULATION DEPENDENCY MAP & DATA FLOW

**Version:** 6.0-Architecture  
**Date:** November 19, 2026  
**Auditor:** Backend Architecture & Algorithm Engineering Team  

---

## 1. End-to-End Calculation Architecture

The diagram below illustrates the exact flow of data through SKILLORA V6's computational pipeline, from raw inputs to persisted analytics.

```mermaid
flowchart TD
    subgraph Raw_Inputs["1. Ingestion & Raw Inputs"]
        R_TXT["Resume Raw Text / PDF"]
        J_TXT["Job Description Text / API"]
        M_SRC["Market Demand Signals (O*NET / EMSI / Live)"]
        P_RAT["Candidate Self-Ratings (0-100)"]
    end

    subgraph Extraction_Normalization["2. Extraction & Normalization"]
        EXT_R["Entity & Experience Extractor\n(app/ml/extractor.py)\nInterval Merging Union"]
        TAX["Taxonomy Service\n(app/ml/taxonomy.py)\n1,000+ Canonical Graph"]
        EXT_J["Job Requirements Extractor\n(app/ml/extractor.py)\nCanonical Deduplication"]
    end

    subgraph Evidence_Matching["3. Evidence Mapping & Damping"]
        EVI["Evidence Tier Credit (c_i)\nExp: 0.95 | Proj: 0.80\nEdu: 0.60 | Skill: 0.35"]
        DAMP["Proficiency Damping Engine\n(app/ml/proficiency.py)\nalpha=0.40 | Zero-Evidence Ceiling"]
        SEM["Dense Semantic Embeddings\n(app/ml/embeddings.py)\nall-MiniLM-L6-v2 (384-d)"]
    end

    subgraph Scoring_Core["4. 5-D Compatibility Engine (app/ml/scoring.py)"]
        S_SKILL["Skill Coverage (S_skill, w=0.35)\nsum(c_eff) / N * 100"]
        S_CRIT["Critical Coverage (S_crit, w=0.30)\nsum(c_i) / M * 100 (Evidence Only)"]
        S_SEM["Semantic Alignment (S_sem, w=0.15)\ncos_sim * (1 - alpha + alpha * g_bar) * 100"]
        S_EXP["Experience Fit (S_exp, w=0.10)\nmin(1.0, Y_cand / Y_req) * 100"]
        S_MKT["Market Relevance (S_mkt, w=0.10)\nsum(c_i * d_i) / sum(d_i) * 100"]
        RENORM["Weight Renormalizer\nw'_k = w_k / sum(w_active)\nNo False Zeros"]
        READINESS["Overall Readiness Score\nR = sum(w'_d * S_d)"]
    end

    subgraph Downstream_Services["5. Downstream Analytics & Services"]
        GAPS["Gap Prioritizer (app/api/v1/gaps.py)\nCritical / High / Moderate / Low / Optional"]
        RRF["Hybrid Job Retrieval (app/ml/retrieval.py)\nReciprocal Rank Fusion (k=60)"]
        ROAD["Topological Roadmap (app/services/roadmap_service.py)\nDAG Prerequisite Ordering"]
        SIM["What-If Simulator (app/services/scenario_service.py)\nConstrained Optimizer"]
        INST["Institutional Analytics (app/services/institutional_analytics_service.py)\nk-Anonymity (k>=10, cell<=5)"]
        AGENTS["Multi-Agent Pipeline (app/agents/orchestrator.py)\n10-Agent StateGraph"]
    end

    subgraph Delivery["6. API Envelopes & Persistence"]
        DB[(PostgreSQL 16 + RLS)]
        API["FastAPI REST Envelopes (api/v1)"]
    end

    R_TXT --> EXT_R
    EXT_R --> TAX
    TAX --> EVI
    P_RAT --> DAMP
    EVI --> DAMP
    J_TXT --> EXT_J
    EXT_J --> TAX

    DAMP --> S_SKILL
    EVI --> S_CRIT
    SEM --> S_SEM
    DAMP --> S_SEM
    EXT_R --> S_EXP
    M_SRC --> S_MKT
    EVI --> S_MKT

    S_SKILL --> RENORM
    S_CRIT --> RENORM
    S_SEM --> RENORM
    S_EXP --> RENORM
    S_MKT --> RENORM
    RENORM --> READINESS

    READINESS --> GAPS
    READINESS --> RRF
    READINESS --> ROAD
    READINESS --> SIM
    READINESS --> INST
    READINESS --> AGENTS

    READINESS --> DB
    GAPS --> API
    RRF --> API
    ROAD --> API
    SIM --> API
    INST --> API
    AGENTS --> API
```

---

## 2. Computational Service Call Graph

### 2.1 Core Scoring Dependency Graph
```
app.api.v1.analyses.run
  ├── app.ml.extractor.extract_resume_entities(text)
  │     ├── app.ml.extractor.estimate_candidate_years(text)  [Interval Union]
  │     └── app.ml.taxonomy.taxonomy_service.normalize_skill(mention)
  ├── app.ml.extractor.extract_job_requirements(job_description)
  │     └── [Canonical Deduplication by canonical_id]
  └── app.ml.scoring.ScoringEngine.compute_scores(...)
        ├── app.ml.proficiency.compute_effective_credit(...)
        │     └── compute_proficiency_factor(...) [alpha=0.40, zero-evidence ceiling]
        ├── app.ml.embeddings.cosine_similarity(...)
        ├── app.ml.forecasting.holt_forecast_with_status(...) [N >= 4 guard]
        └── _renormalize_weights(...) [sum(w'_active) == 1.0]
```

### 2.2 Career Recommendation & Retrieval Graph
```
app.services.recommendation_service.recommend_jobs
  ├── app.ml.retrieval.rank_documents_hybrid(query_text, jobs, candidate_cids)
  │     ├── app.ml.embeddings.get_text_embedding(...)
  │     ├── app.ml.retrieval.lexical_score(...)
  │     └── app.ml.retrieval.hybrid_rrf(dense_ranks, lexical_ranks, k=60)
  └── for top_k jobs:
        └── app.ml.scoring.ScoringEngine.compute_scores(...)
```

### 2.3 Learning Roadmap & What-If Strategy Graph
```
app.services.roadmap_service.generate_roadmap
  ├── app.ml.scoring.ScoringEngine.compute_scores(...) -> extracts gaps
  ├── app.services.scenario_service.optimize_learning_sequence(gaps, strategy_mode)
  │     ├── app.ml.taxonomy.taxonomy_service.get_skill(cid) -> prerequisites
  │     └── Topological sorting over prerequisite DAG
  └── app.services.scenario_service.simulate_skill_acquisition(...)
        └── Recomputes ScoringEngine.compute_scores with simulated candidate skills
```

### 2.4 Institutional Analytics & Differencing Defense
```
app.services.institutional_analytics_service.get_cohort_skill_analytics
  ├── Verify active consent in InstitutionalDataShare
  ├── Check cohort size: N >= MIN_COHORT_ANALYTICS_SIZE (10)
  ├── Aggregate skill distributions
  └── Cell suppression: if count < SUPPRESSION_THRESHOLD (5) -> Mask / Suppress
```

---

## 3. Data Integrity & Boundary Guarantees

1. **Deterministic Execution:** No stochastic seeds or unpinned temperature calls exist in the computational path.
2. **Immutable Input Copies:** All transformations operate over deep copies of input payloads.
3. **Strict Typings:** Floating-point precision is maintained throughout intermediate calculations; rounded only at the presentation boundary to 2 decimal places.
4. **Data Isolation:** Absence of evidence is strictly preserved as `unavailable` / `None`, preventing skew from arbitrary assumptions.
