# SKILLORA V5 - CONFLICT REGISTER & ARCHITECTURAL ASSUMPTIONS

This document records all architectural decisions, conflict resolutions, and domain model assumptions governed by `final_sp.txt` (Backend Master Prompt V3) and `info_skillora.txt`.

## Section 16 Conflict Resolutions (Governed by final_sp.txt)

* **C1: S_critical when Q is empty**
  - **Decision:** Return `unavailable` (null with status code), NEVER 0 or 100.
* **C2: S_critical credit calculation**
  - **Decision:** Evidence-only credit $c_i$ is used. Self-reported and assessed proficiency modify ONLY Skill Coverage ($S_{skill}$) and Semantic Alignment ($S_{semantic}$).
* **C3: S_market formulation**
  - **Decision:** Set-based ratio $\sum_{k \in C} d_k / \sum_{k \in T} d_k$ where $T$ is top-20 demanded skills and $C$ is candidate confirmed skills in $T$.
* **C4: S_exp calculation**
  - **Decision:** $100 \times \min(1, 0.7 \times (\text{years}/\text{years\_required}) + 0.3 \times E)$. If dates are ambiguous or missing, status is marked `unavailable`.
* **C5: Gap size with unknown proficiency $p$**
  - **Decision:** If $p$ is unknown and $c = 0 \to 1.0$ (evidence gap). If $p$ is unknown and $c > 0 \to$ marked explicitly as `UNKNOWN`, never zero.
* **C6: Missing-dimension policy**
  - **Decision:** If $S_{skill}$ or $S_{critical}$ is unavailable, overall readiness $R$ is withheld (status `unavailable`). Otherwise, renormalize weights over available dimensions with `partial=true`.
* **C7: MatchScore formula**
  - **Decision:** The deprecated 4-term linear formula is discarded. Centrality is used strictly for critical requirement identification and gap prioritization.
* **C8: Quality metric terminology**
  - **Decision:** Termed `evidence_quality` heuristic (never called "confidence" unless statistically validated).
* **C9: Retrieval lexical terminology**
  - **Decision:** Termed "PostgreSQL full-text ranking" (not BM25 unless a true Okapi BM25 engine is invoked).
* **C10: Gap priority formula**
  - **Decision:** 4-term weighted sum: $\text{priority} = 0.40 \times \text{criticality} + 0.25 \times \text{market\_demand} + 0.20 \times \text{centrality} + 0.15 \times \text{gap\_size}$.
* **C11: Literature Review**
  - **Decision:** 16 project papers as Tier A (traceability), foundational references as Tier B.
* **C12: Market statistics disclosure**
  - **Decision:** Percentages like "appears in 84% of postings" are emitted ONLY if backed by a dated snapshot with $N \ge 30$; otherwise qualitative text or `insufficient_data`.
* **C13: Gold dataset size claims**
  - **Decision:** Only claim sizes of real, evaluated records.
* **C14: Scoring service ownership**
  - **Decision:** ONE centralized deterministic scoring service (`app/ml/scoring.py`). All agents, simulator, Celery, and API routes call this single source of truth.
* **C15: Orchestrator identity**
  - **Decision:** The Orchestrator is the control plane / state graph runner, NOT an 11th agent. There are 10 typed AI agents.
* **C16: Gate numbering**
  - **Decision:** Gate 0 through Gate 8.
* **C17: Disclaimer wording**
  - **Decision:** "This score is a job-specific compatibility indicator, not a hiring probability or a guarantee of employment."
* **C18: Database runtime**
  - **Decision:** Production operates directly on native PostgreSQL 18 (with pgvector, pgcrypto, pg_trgm, and active Row-Level Security) on port 5433, with 100% compliance with the strict 'No SQLite' rule.

