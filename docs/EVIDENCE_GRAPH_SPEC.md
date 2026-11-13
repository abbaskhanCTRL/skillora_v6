# SKILLORA V6 — Evidence Graph & Longitudinal Skill Progression Specification

> **Module:** Evidence Intelligence Engine (`app/services/evidence_service.py`, `app/api/v1/evidence.py`)  
> **Version:** 1.0.0 (Phase 6 Final Release)  
> **Status:** Fully Tested (`test_phase6_intelligence.py` PASS, E13 Eval PASS)

---

## 1. Graph Ontology & Structural Model

The Candidate Evidence Graph models multi-source skill competencies as an attributed directed property graph. Rather than treating a skill as a simple boolean flag or static string, the graph represents skills as dynamic entities grounded in concrete chronological evidence.

```mermaid
graph TD
    Candidate((Candidate Node)) -->|ACQUIRED| SkillNode((Canonical Skill))
    SkillNode -->|GROUNDED_IN| DocEvidence[Resume Span Evidence]
    SkillNode -->|GROUNDED_IN| ProjectEvidence[Portfolio Project Deliverable]
    SkillNode -->|VALIDATED_BY| PracticeEvidence[Skill Assessment Quiz]
    SkillNode -->|CONNECTS_TO| GitHubEvidence[GitHub Repository Topic / Commit]
    
    DocEvidence -->|TIMESTAMPED| TimeStamp[Verification Date t_0]
    TimeStamp -->|DECAYS_VIA| DecayModel[Exponential Decay w t]
    
    DocEvidence -.->|CONTRADICTS| SelfRating[Candidate Self-Rating]
    SelfRating -.->|QUARANTINED_IN| ConflictQueue[evidence_conflict_decisions]
```

### 1.1 Node Types
1. **Candidate Node ($C$):** Root tenant-isolated entity representing the candidate.
2. **Canonical Skill Node ($S$):** Standardized skill identifier mapped to the 529-skill taxonomy (`canonical_id`, `name`, `category`).
3. **Evidence Artifact Node ($E$):** Concrete evidentiary instance:
   - `resume_span`: Text span, page offset, and section context.
   - `github_commit`: Repository URL, commit SHA, and language frequency.
   - `portfolio_project`: Project summary, architecture deliverable, repository link.
   - `assessment_quiz`: Formative assessment attempt, score percentage, date.

### 1.2 Edge Types
- `EVIDENCES(E, S)`: Directional edge asserting that artifact $E$ demonstrates skill $S$ with confidence $c \in [0.0, 1.0]$.
- `SUPERSEDES(E_1, E_2)`: Edge indicating more recent or higher-confidence evidence replaces older claims.
- `CONFLICTS_WITH(E_1, E_2)`: Edge flagging divergent proficiency or experience claims requiring human resolution.

---

## 2. Mathematical Freshness Decay Model

To prevent stale resume claims from misrepresenting current technical capabilities, evidence confidence decays exponentially over time according to a half-life model.

### 2.1 Formulation
$$w(t) = e^{-\lambda \Delta t}$$
where:
- $\Delta t = t_{\text{current}} - t_{\text{evidence}}$ is the elapsed time in days.
- $\lambda$ is the decay constant calibrated to a 2-year (730-day) half-life:
  $$\lambda = \frac{\ln(2)}{t_{1/2}} = \frac{\ln(2)}{730} \approx 0.0009495 \text{ day}^{-1}$$

### 2.2 Effective Confidence Calculation
The effective decayed evidence credit $c_{\text{decayed}}$ for skill $i$ is computed as:
$$c_{\text{decayed}, i} = c_i \cdot w(\Delta t_i)$$

| Elapsed Time ($\Delta t$) | Decay Factor $w(t)$ | Interpretation |
|---|---|---|
| **0 Days** | `1.000` | Freshly verified evidence |
| **180 Days (~6 Months)** | `0.843` | Active current proficiency |
| **365 Days (1 Year)** | `0.710` | Solid working knowledge |
| **730 Days (2 Years)** | `0.500` | Half-life threshold (flagged as Stale) |
| **1095 Days (3 Years)** | `0.354` | Significant degradation; prompt for project refresh |
| **1460 Days (4 Years)** | `0.250` | Legacy skill; requires re-verification |

---

## 3. Contradiction Resolution Protocol

When conflicting skill evidence is detected, Skillora does not overwrite data silently. Contradictions are isolated into a quarantine state requiring candidate decision.

### 3.1 Contradiction Triggers
A conflict is flagged when:
1. **Proficiency Divergence:** Self-reported proficiency and evidence-extracted proficiency differ by more than $35.0$ percentage points ($|p_{\text{self}} - p_{\text{evidence}}| > 0.35$).
2. **Timeline Inconsistency:** An extracted claim asserts "Senior/Lead" experience in a technology dated prior to its public inception.
3. **Assessment Discrepancy:** Multiple failed assessment practice attempts conflict with an unverified "Expert" resume claim.

### 3.2 Resolution Workflow
1. **Detection:** During evidence synchronization, conflicting pairs are identified.
2. **Quarantine:** A row is inserted into `evidence_conflict_decisions` (`status="pending"`).
3. **Candidate Prompt:** The candidate is notified via `/evidence/conflicts` and the topbar notification bell.
4. **Resolution (`POST /api/v1/evidence/resolve`):** The candidate chooses to:
   - Accept the extracted evidence.
   - Maintain the self-rating with updated notes.
   - Request re-validation through practice assessments.
5. **Audit Logging:** The decision is recorded immutably in `skill_history_events` with an audit trail.

---

## 4. Database Schema

```sql
-- Class C FORCE ROW LEVEL SECURITY tables
CREATE TABLE evidence_conflict_decisions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL,
    user_id UUID NOT NULL,
    skill_id UUID NOT NULL,
    conflict_type VARCHAR(64) NOT NULL,
    conflicting_claims JSONB NOT NULL,
    resolution_status VARCHAR(32) NOT NULL DEFAULT 'pending',
    chosen_resolution VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at TIMESTAMPTZ
);

CREATE TABLE skill_history_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL,
    user_id UUID NOT NULL,
    skill_id UUID NOT NULL,
    event_type VARCHAR(64) NOT NULL,
    previous_value JSONB,
    new_value JSONB,
    decay_factor FLOAT DEFAULT 1.0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

---

## 5. API Endpoints Reference

- **`GET /api/v1/evidence/graph`:**
  - Returns complete evidence topology: nodes (skills, projects, assessments), edges, `freshness_summary` (`average_freshness`, `stale_count`, `active_count`).
- **`GET /api/v1/evidence/conflicts`:**
  - Lists pending evidence contradictions awaiting human review.
- **`POST /api/v1/evidence/resolve`:**
  - Resolves a quarantined conflict with chosen resolution and notes.
- **`GET /api/v1/evidence/analytics`:**
  - Returns longitudinal skill velocity, learning momentum, and historical decay curves.
- **`GET /api/v1/evidence/timeline/{skill}`:**
  - Detailed historical progression and future decay trajectory for a specific skill.

