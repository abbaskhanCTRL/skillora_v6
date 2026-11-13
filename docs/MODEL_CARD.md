# Model Card: Skillora 5-D Compatibility Engine
**Version:** 1.0.0 (`SCORING_VERSION = "1.0"`)  
**Updated:** 2026-11-12 (Phase 5 Productization & Lineage Tracking)  
**Type:** Deterministic & Hybrid Rule/Lexical/Embedding Scoring Engine (`all-MiniLM-L6-v2` + RRF `k=60`) with AI Version Lineage (`app/core/lineage.py`)

## 1. Intended Use
- **Primary Use Case:** Explainable decision-support for job seekers analyzing their skill alignment, prioritized skill gaps, adaptive learning roadmaps, and candidate-consented recruiter portfolio summaries.
- **Out-of-Scope Use Cases:**
  - Automated resume screening or candidate rejection by employers.
  - Ranking job seekers for hiring decisions or inferring employment eligibility.
  - Inferring protected characteristics (race, gender, age, disability).

## 2. Model Architecture & Scoring Formula
The overall compatibility indicator $R \in [0, 100]$ (when skill and critical dimensions are available; otherwise explicitly withheld per `INV-006`/`INV-007`) is computed via:
$$R = 0.35 S_{\text{skill}} + 0.30 S_{\text{critical}} + 0.15 S_{\text{semantic}} + 0.10 S_{\text{exp}} + 0.10 S_{\text{market}}$$

- **Proficiency Adjustment:** $g_i = \alpha + (1 - \alpha) \min(1, p_i / r_i)$ with $\alpha = 0.40$, affecting strictly $S_{\text{skill}}$ and $S_{\text{semantic}}$.
- **Critical Set $Q$:** Combines live DB market frequency ($\ge 0.60$) with NetworkX PageRank centrality ($\ge 60\text{th}$ percentile) over the `529`-skill taxonomy DAG.
- **Invariants:** $c=0$ ceiling ($c_{\text{eff}} = 0$ for unevidenced skills), monotonicity in $p_i$, and strict weight renormalization only over available dimensions.

## 3. Observed Evaluation Metrics (`2026-11-12`, Seed `42`)
- **Spearman Correlation vs Gold Standard Relevance (`E4`, `n=200` test split, `is_synthetic=true`):** $\rho = 0.8528$ ($p = 9.05 \times 10^{-58}$; `+59.1%` over TF-IDF baseline $\rho = 0.5360$).
- **Fairness & Counterfactual Invariance (`E6`, `13` perturbations, `is_synthetic=true`):** Mean $|\Delta R| = 0.0$, Max $|\Delta R| = 0.0$ (`PASS`).
- **Probability Calibration (`E10`, Platt scaling over real `ScoringEngine` outputs, `test=200`, `is_synthetic=true`):** ECE `0.3013 -> 0.1398` (`53.6%` reduction); Brier `0.1357 -> 0.0409`.
- **Copilot Grounding, Abstention & Prompt-Injection Defense (`E12`, `copilot_and_retrieval_eval.py`):** `5/5` adversarial injections neutralized (`0/3` false positives), unanalyzed abstention verified, `GET /api/v1/jobs?q=python` `87.18 ms` using stored `pgvector(384)` embeddings.
- **Model/Prompt Version Lineage (`app/core/lineage.py`):** Every persisted `Analysis` records `embedding_model`, `taxonomy_version`, `extractor_version`, `prompt_version`, and `config_hash` (`GET /api/v1/admin/metrics` reports active `model_lineage` & `vector_indexed_jobs`).
- **Empirical Cohort Calibration Gate:** Aggregate `/admin/outcomes/analytics` & `/outcomes/admin/analytics` remain gated at `n >= 30` unique opted-in real candidates (`insufficient_sample_size` when below threshold).

## 4. Limitations & Ethical Safeguards
- Scores indicate compatibility against specified job descriptions, never hiring probabilities.
- Full limitations and responsible-use boundaries are documented in [LIMITATIONS.md](LIMITATIONS.md).
