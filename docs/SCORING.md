# Skillora Scoring Specification & Golden Worked Examples
**Version:** 1.0.0  
**Scoring Version:** `SCORING_VERSION = "1.0"`

---

## 1. Mathematical Formulas & Invariants

### 1.1 Base Evidence Credit ($c_i$)
For each job requirement $i$:
$$c_i = \begin{cases} 
1.0 & \text{Exact match or verified alias with sentence evidence} \\ 
0.85 \times \text{cosine} & \text{Semantic similarity } (\text{cosine} \ge 0.75) \\ 
0.40 & \text{Curated related skill edge in taxonomy} \\ 
0.0 & \text{Missing / unevidenced skill} 
\end{cases}$$

### 1.2 Proficiency Adjustment ($g_i$ and $c_{\text{eff},i}$)
With design damping factor $\alpha = 0.40$:
$$g_i = \alpha + (1 - \alpha) \min\left(1, \frac{p_i}{r_i}\right)$$
$$c_{\text{eff},i} = c_i \times g_i$$

> [!IMPORTANT]
> **Ceiling Invariant:** If base evidence $c_i = 0$, then $c_{\text{eff},i} = 0 \times g_i = 0$ for any $p_i \in [0, 100]$. Self-rating cannot fabricate missing evidence.  
> **Scope Invariant:** Proficiency adjustment affects strictly $S_{\text{skill}}$ and $S_{\text{semantic}}$. $S_{\text{critical}}$, $S_{\text{exp}}$, and $S_{\text{market}}$ use evidence-only base credit $c_i$.

### 1.3 The 5-Dimensional Readiness Formula
$$R = 0.35 S_{\text{skill}} + 0.30 S_{\text{critical}} + 0.15 S_{\text{semantic}} + 0.10 S_{\text{exp}} + 0.10 S_{\text{market}}$$

1. **Skill Coverage:** $S_{\text{skill}} = 100 \times \frac{\sum a_i c_{\text{eff},i}}{\sum a_i}$ ($a_{\text{req}}=1.0, a_{\text{pref}}=0.5, a_{\text{opt}}=0.2$)
2. **Critical Requirement Coverage:** $S_{\text{critical}} = 100 \times \frac{\sum_{i \in Q} c_i}{|Q|}$ (Q = required skills with market frequency $\ge 60\%$)
3. **Semantic Alignment:** $S_{\text{semantic}} = 0.50 S_{\text{profile\_job}} + 0.50 S_{\text{skill\_sem}}$
4. **Experience Evidence:** $S_{\text{exp}} = 100 \times \min\left(1, 0.7 \times \frac{\text{years}}{\text{years\_required}} + 0.3 \times E\right)$
5. **Market Alignment:** $S_{\text{market}} = 100 \times \frac{\sum_{k \in C} d_k}{\sum_{k \in T} d_k}$ ($T = \text{Top-20 role skills}$)

---

## 2. Hand-Calculated Worked Examples (Golden Anchors)

### Example 1: Section 3.11 Golden Anchor (Passes `test_golden_anchor.py`)
- **Target Role:** Backend Developer
- **Job Requirements:** 3 required skills ($a_i = 1.0$), expected level $r_i = 0.70$:
  1. Python (Required, $r=0.70$)
  2. SQL (Required, $r=0.70$)
  3. Docker (Required, $r=0.70$)
- **Candidate Evidence:**
  - Python: Exact resume evidence ($c_1 = 1.0$), self-proficiency $p_1 = 0.40$ (40%).
  - SQL: Missing from resume ($c_2 = 0.0$).
  - Docker: Semantic match cosine = 0.80 ($c_3 = 0.85 \times 0.80 = 0.68$), proficiency unknown ($g_3 = 1.0$).
- **Proficiency Factor for Python:**
  $$g_1 = 0.40 + (1 - 0.40) \times \frac{0.40}{0.70} = 0.40 + 0.60 \times 0.57142857 = 0.742857$$
  $$c_{\text{eff}, 1} = 1.0 \times 0.742857 = 0.742857$$
- **Effective Credits:**
  - Python: $0.742857$
  - SQL: $0.000000$
  - Docker: $0.680000$
- **Calculated Skill Coverage:**
  $$S_{\text{skill}} = 100 \times \frac{0.742857 + 0.0 + 0.68}{1.0 + 1.0 + 1.0} = 100 \times \frac{1.422857}{3.0} = \mathbf{47.43}$$

---

## 3. Phase 2 Runtime Integrity Implementation (`app/ml/scoring.py`)

- **Critical Set $Q$ Selection:** Uses `CRITICAL_MARKET_FREQ_THRESHOLD = 0.60` (`spec/constants.yaml`) paired with NetworkX PageRank centrality (`CRITICAL_CENTRALITY_PERCENTILE = 60.0`) computed dynamically over the `529`-skill taxonomy prerequisite/related DAG (`app/ml/taxonomy.py`).
- **Real Market & Experience Provenance:** `S_market` consumes live DB demand maps produced by `app/services/market_service.py`; `S_exp` uses extracted candidate years (`estimate_candidate_years`, returning `None` when absent rather than defaulting to `2.0`). Missing dimensions emit `status="unavailable"` (`value=None`).
- **Readiness Withholding (`INV-006` / `INV-007`):** When `S_skill` or `S_critical` is unavailable (or below the minimum requirements threshold configured in `spec/decisions.yaml`), `readiness_raw` is explicitly withheld (`None`) rather than fabricated from partial dimensions; otherwise `effective_weights` renormalizes strictly over available dimensions summing to `1.0`.
- **Weighted Evidence Quality:** Computed from extraction quality (`0.30`), requirement mapping ratio (`0.25`), candidate evidence coverage (`0.25`), and market freshness (`0.20`).

---

## 4. Phase 6 Intelligence Invariants & Extensions

- **Frozen 5-D Weights Policy:** The five readiness dimension weights $(0.35, 0.30, 0.15, 0.10, 0.10)$ and damping $\alpha = 0.40$ remain strictly frozen across all Phase 6 operations. Neither candidate self-ratings nor external integrations can alter these constants.
- **Scenario Optimization Projection:** In `AdaptiveScenarioOptimizer` (`strategy_service.py`), simulated acquisition computes marginal gain $\Delta R$ using the locked 5-D formula. Simulated skills are strictly flagged as hypothetical with $c_i = 0$ in the verified evidence graph until validated by evidence.
- **Continuous Outcome Learning Boundaries:** Feedback and career outcome learning operates solely on career pathway transition priors and resource utility rankings under $k \ge 30$ differential privacy; it never alters the core 5-D compatibility calculation.
- **Non-Hiring Predictor Invariant:** All computed readiness indices represent diagnostic career gap indicators for learning, never probability of hiring or employer selection.

---

## 5. Phase 7 Institutional Benchmarking & Curriculum Scoring Invariants

- **Frozen 5-D Core Engine Preserved:** Institutional workspace adoption does not modify the locked weights $(0.35, 0.30, 0.15, 0.10, 0.10)$ or damping factor $\alpha = 0.40$. Candidate readiness scores remain fully comparable across individual and institutional contexts.
- **Curriculum-to-Market Gap Alignment Score:**
  $$\text{Market Alignment Score} = \text{round}\left(\frac{|\text{Market Required} \cap \mathcal{S}_{\text{approved}}|}{|\text{Market Required}|} \times 100, 1\right)$$
  - Evaluated strictly against active `Job` and `JobRequirement` records in the database.
  - Zero speculative scoring: Missing skills are classified as `critical_gaps` if market demand $> 40\%$, or `important_gaps` if $20\%-40\%$.
  - Curriculum surplus highlights advanced or niche topics without penalizing baseline market alignment.
- **Non-Admissions & Non-Hiring Guarantee:** Institutional scores, program coverage metrics, and advisor guidance notes are diagnostic decision-support indicators. They must never be represented as automated admissions criteria, student rejection mechanisms, or guarantees of employment outcomes.
