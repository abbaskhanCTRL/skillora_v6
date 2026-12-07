# SKILLORA V6 — BACKEND REPAIR CHANGELOG & MATHEMATICAL RATIONALE

**Date:** November 19, 2026  
**Auditor:** Backend Accuracy & Mathematical Quality Assurance  
**Version Control Baseline:** SKILLORA V6 Production Repair

---

## 1. Summary of Changes

| File | Type | Mathematical / Functional Rationale |
| :--- | :---: | :--- |
| `backend/app/services/curriculum_service.py` | Bug Fix | Resolved unhandled `NameError` on undefined `skill_id`. Restored market gap aggregation. |
| `backend/app/ml/extractor.py` | Algorithm Upgrade | Implemented interval union logic (`merge_intervals`) and "Present" mapping. Prevents double-counting overlapping job dates. |
| `backend/app/services/recruiter_service.py` | Bug Fix | Eliminated fabricated default 2.0 years when candidate experience is missing; enables true partial scoring. |
| `backend/app/api/v1/gaps.py` | Refactor | Replaced binary criticality collapse with full priority vocabulary (`Critical`, `High`, `Moderate`, `Low`, `Optional`). |
| `backend/app/api/v1/dashboard.py` | Refactor | Enforced consistent multi-level criticality and proper percentage formatting without corrupting raw floats. |
| `backend/app/ml/scoring.py` | Algorithm Upgrade | Added job requirement canonical deduplication (`deduped_reqs`) and max expected proficiency aggregation. |
| `backend/pytest.ini` | Configuration | Configured root directory test runner paths to cleanly execute suites without ad-hoc root script interference. |
| `backend/tests/test_backend_mathematical_invariants.py` | New Suite | Added 15 comprehensive invariant tests validating all locked scoring formulas and boundaries. |

---

## 2. File-by-File Changes & Code Diffs

### 2.1 `backend/app/services/curriculum_service.py`
- **Location:** Line 342
- **Rationale:** The loop iterated over `canonical_id`, but the body referenced an out-of-scope variable `skill_id`. This triggered a runtime `NameError` whenever curriculum-to-market alignment was computed.
- **Diff:**
```diff
- canonical_id = skill_id  # NameError: name 'skill_id' is not defined
+ # Iteration already yields canonical_id directly from the dictionary keys
```

---

### 2.2 `backend/app/ml/extractor.py`
- **Location:** Function `estimate_candidate_years`
- **Rationale:** Resumes frequently feature overlapping roles or phrases like `2021 - Present`. Simple subtraction or linear addition resulted in double-counting years (e.g., two 3-year roles spanning 2019-2022 and 2020-2023 yielded 6 years instead of the true 4-year calendar span).
- **Implementation:**
  - Added interval parser: `(19\d\d|20\d\d)\s*(?:-|–|to)\s*(19\d\d|20\d\d|present|current|now)`.
  - Added `merge_intervals`: sorts intervals chronologically and computes the exact non-overlapping total union in calendar years.
  - Resolves `present`/`current` dynamically to `datetime.now().year`.

---

### 2.3 `backend/app/services/recruiter_service.py`
- **Location:** Lines 553–554
- **Rationale:** When candidate experience years were unrecorded, the code fell back to an arbitrary `2.0` years:
```python
float(snapshot.get("experience_years") or 2.0)
```
This fabricated data, inflated candidate readiness, and prevented the ScoringEngine from detecting missing data.
- **Correction:** Removed the fallback:
```python
cand_yrs = float(snapshot["experience_years"]) if snapshot.get("experience_years") is not None else None
```
When `cand_yrs` is `None`, $S_{exp}$ reports `status = "unavailable"` and base weights are renormalized cleanly.

---

### 2.4 `backend/app/api/v1/gaps.py` and `backend/app/api/v1/dashboard.py`
- **Rationale:** The API response envelope collapsed all non-critical items to `"High"`, obscuring nuanced gap prioritization.
- **Correction:** Aligned with the complete documented priority taxonomy:
  - `Critical`: `is_critical` or `importance == "required"` and candidate evidence $c_i = 0$
  - `High`: `importance == "required"` with partial evidence ($0 < c_i < 1$)
  - `Moderate`: `importance == "preferred"` and $c_i = 0$
  - `Low`: `importance == "preferred"` with partial evidence
  - `Optional`: `importance == "optional"`

---

### 2.5 `backend/app/ml/scoring.py`
- **Location:** Method `compute_scores`
- **Rationale:** If a job requirement listed canonical skill aliases repeatedly (e.g., "Python" and "Python Programming"), the denominator was artificially enlarged, skewing $S_{skill}$ and producing duplicate gap records.
- **Correction:** Added canonical requirement deduplication:
```python
deduped_reqs: Dict[str, Dict[str, Any]] = {}
for req in job_requirements:
    norm = taxonomy_service.normalize_skill(req.get("canonical_id") or req.get("skill_name", ""))
    cid = norm[0] if norm else str(req.get("skill_name", "")).strip().lower()
    if cid not in deduped_reqs:
        deduped_reqs[cid] = dict(req, canonical_id=cid)
    else:
        # Merge highest expected level and most stringent importance
        deduped_reqs[cid]["expected_level"] = max(
            deduped_reqs[cid].get("expected_level", 0.70),
            req.get("expected_level", 0.70)
        )
        if req.get("importance") == "required":
            deduped_reqs[cid]["importance"] = "required"
```

---

### 2.6 `backend/tests/test_backend_mathematical_invariants.py`
- **Rationale:** Created 15 dedicated mathematical invariant tests enforcing the core principles: score boundaries, zero-evidence ceiling, proficiency scope isolation, critical dimension independence, locked base weights, weight renormalization, absence-of-data handling, duplicate resistance, determinism, experience interval merging, forecasting data safety, credit monotonicity, RRF bounds, What-If simulation monotonicity, and institutional privacy thresholds.
