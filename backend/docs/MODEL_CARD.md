# Model Card: Skillora 5-D Compatibility Engine
**Version:** 1.0.0  
**Model Date:** October 2026  
**Type:** Hybrid Rule-Based, Lexical, and Dense Embedding Scoring Engine for Career Intelligence  

## 1. Intended Use
- **Primary Use Case:** Explainable decision-support for job seekers analyzing their skill alignment, prioritized skill gaps, and personalized learning roadmaps for target roles.
- **Out-of-Scope Use Cases:**
  - Automated resume screening or candidate rejection by employers.
  - Ranking job seekers for hiring decisions.
  - Making employment eligibility determinations.
  - Inferring protected characteristics (race, gender, age, disability).

## 2. Model Architecture & Scoring Formula
The overall compatibility indicator $R \in [0, 100]$ is computed via:
$$R = 0.35 S_{skill} + 0.30 S_{critical} + 0.15 S_{semantic} + 0.10 S_{exp} + 0.10 S_{market}$$

- **Proficiency Adjustment:** $g_i = \alpha + (1 - \alpha) \min(1, p_i / r_i)$ with $\alpha = 0.40$. Affects strictly $S_{skill}$ and $S_{semantic}$.
- **Invariants:**
  - If base evidence $c_i = 0$, effective credit $c_{eff} = 0$ regardless of self-reported proficiency.
  - Non-decreasing monotonicity in self-rating $p$.

## 3. Evaluation & Performance
- **Spearman Correlation vs Gold Standard Relevance:** Rho = 0.8758 ($p < 10^{-60}$).
- **Fairness & Demographic Invariance:** Mean $|\Delta R| = 0.0$ across demographic counterfactual swaps.
- **Probability Calibration:** ECE = 0.0988 after Platt scaling against independent relevance targets.

## 4. Limitations & Ethical Safeguards
- Scores indicate compatibility against specified job descriptions, not hiring probabilities.
- Self-reported proficiency is advisory and cannot fabricate evidence.
- Full details documented in `docs/LIMITATIONS.md`.
