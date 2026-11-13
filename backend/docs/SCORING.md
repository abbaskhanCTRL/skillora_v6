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

### Example 2: Senior Specialist Full-Match Candidate
- **Requirements:** Python ($a=1.0, r=0.70$), FastAPI ($a=1.0, r=0.70$), PostgreSQL ($a=1.0, r=0.70$).
- **Evidence:** Candidate has verified experience in all 3 ($c_1=1.0, c_2=1.0, c_3=1.0$) with proficiency $p=0.85$ ($85\%$).
- **Proficiency Factor:** $p_i \ge r_i \implies g_i = 0.40 + 0.60 \times \min(1, 0.85/0.70) = 1.0$.
- **Effective Credits:** $c_{\text{eff}, 1} = 1.0, c_{\text{eff}, 2} = 1.0, c_{\text{eff}, 3} = 1.0$.
- **Skill Coverage:** $S_{\text{skill}} = 100 \times \frac{3.0}{3.0} = \mathbf{100.0}$.
- **Critical Coverage:** All 3 in $Q \implies S_{\text{critical}} = 100 \times \frac{3.0}{3.0} = \mathbf{100.0}$.

---

### Example 3: Missing-Data Partial Evaluation
- **Scenario:** Job posting lacks experience requirement ($\text{years\_required} = 0$) and market data snapshot is offline.
- **Missing Data Policy:**
  - $S_{\text{exp}}$ and $S_{\text{market}}$ return status `unavailable` with reason codes `NO_EXPERIENCE_REQUIREMENT` and `MARKET_DATA_OFFLINE`.
  - Core weights renormalized over available dimensions:
    $$W_{\text{eff}, \text{skill}} = \frac{0.35}{0.35 + 0.30 + 0.15} = \frac{0.35}{0.80} = 0.4375$$
    $$W_{\text{eff}, \text{critical}} = \frac{0.30}{0.80} = 0.3750$$
    $$W_{\text{eff}, \text{semantic}} = \frac{0.15}{0.80} = 0.1875$$
  - Score response includes `partial = true` and `effective_weights`.

