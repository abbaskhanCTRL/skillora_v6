# SKILLORA V6 — Proficiency & Real-Time Update Audit

## Executive Summary

This document details the architectural audit, diagnosis, and technical repairs performed on the skill proficiency update mechanisms across SKILLORA V6. It covers both persistent profile skill editing and transient What-If scenario simulations, detailing state synchronization, debouncing, request order arbitration, mathematical propagation, and database persistence.

---

## 1. Architectural Overview & Component Scope

Skill proficiency manipulation in SKILLORA V6 exists in two primary contexts:
1. **Persistent Baseline Proficiency Editing:**
   - **Components:** `frontend/components/app/screen-core.tsx` (`ProfileScreen`) and `frontend/components/app/screen-phase3.tsx` (`CandidateProfilePanel`).
   - **Scope:** Directly updates the candidate's verified skill ratings in the database (`CandidateSkill` table). Recomputes the baseline readiness delta and triggers holistic re-evaluation.
2. **Hypothetical What-If Scenario Simulations:**
   - **Components:** `frontend/components/app/screen-growth.tsx` (`SimulatorScreen`) and `frontend/components/app/screen-phase6-widgets.tsx`.
   - **Scope:** Transient exploration without mutating the underlying resume or verified skill ratings. Uses isolated scenario records or in-memory simulation payloads.

---

## 2. Identified Root Causes & Defects

Prior to repair, users experienced several defects when editing proficiencies and manipulating sliders:
1. **Response Envelope Unwrapping Defect:**
   - FastAPI returns responses wrapped in a standard `ResponseEnvelope` (`{"status": "success", "data": {...}}`).
   - In `screen-core.tsx` and `screen-growth.tsx`, code was directly accessing `res.readiness_delta` and `res.overall_readiness` instead of `(res?.data ?? res)`. As a result, updated delta values evaluated to `undefined`, causing the UI to fail to show score improvements.
2. **Missing Slider Debounce & Out-of-Order Race Conditions:**
   - Moving sliders rapidly fired unthrottled API requests to `POST /analyses/{id}/simulate`.
   - Network latency variance caused responses from earlier slider positions to resolve after responses from later slider positions, overwriting current UI state with stale calculation numbers.
3. **Number Formatting Crash:**
   - When calculating delta or gain, direct calls to `res.delta.toFixed(1)` threw runtime `TypeError: Cannot read properties of undefined (reading 'toFixed')` when values were null or missing, triggering Next.js `error.tsx`.
4. **Slider Visual Affordance Degradation:**
   - Native input ranges lacked accessible CSS track fill styling and custom grab thumbs in dark theme mode, making precise level selection difficult for users.

---

## 3. Real-Time Slider State Management & Debouncing

### 3.1 Debounced Simulation Dispatch
In `frontend/components/app/screen-growth.tsx`, `handleSliderChange` was refactored with a strict 300ms debounce timer and sequence counter:

```typescript
const latestReqSeqRef = useRef<number>(0);
const debounceTimerRef = useRef<NodeJS.Timeout | null>(null);

const handleSliderChange = (skill: string, value: number) => {
  const updated = { ...adjustments, [skill]: value };
  setAdjustments(updated);

  if (debounceTimerRef.current) {
    clearTimeout(debounceTimerRef.current);
  }

  debounceTimerRef.current = setTimeout(async () => {
    if (!analysisId) return;
    const currentSeq = ++latestReqSeqRef.current;
    setSimulating(true);

    try {
      const res = await runScenarioSimulation(analysisId, {
        hypothetical_adjustments: updated,
        persist: false,
      });

      // Discard stale responses if a newer request was dispatched
      if (currentSeq !== latestReqSeqRef.current) return;

      const data = res?.data ?? res;
      setLiveResult(data);
    } catch (err) {
      if (currentSeq === latestReqSeqRef.current) {
        console.error("Live simulation failed:", err);
      }
    } finally {
      if (currentSeq === latestReqSeqRef.current) {
        setSimulating(false);
      }
    }
  }, 300);
};
```

### 3.2 Key Architectural Safeguards
- **Debounce Window (300ms):** Prevents network saturation while preserving perceived real-time responsiveness.
- **Request Sequence Tracking (`latestReqSeqRef`):** Guarantees strict eventual consistency regardless of out-of-order network responses.
- **Envelope Normalization (`res?.data ?? res`):** Universally handles raw JSON and envelope-wrapped payloads seamlessly.

---

## 4. Mathematical Dependencies & Propagation

When a skill proficiency is updated, it propagates deterministically through the 5-dimensional scoring engine (`app/ml/scoring.py`):

1. **Effective Coverage Formula:**
   $$\text{gap\_ratio} = \frac{\text{proficiency}}{\text{expected}}$$
   $$c_{\text{eff}} = c_{\text{evidence}} \times \left(0.60 + 0.40 \times \min(1.0, \text{gap\_ratio})\right)$$
   *Zero-Evidence Ceiling:* If $c_{\text{evidence}} = 0.0$, $c_{\text{eff}}$ strictly remains $0.000$.

2. **Dimension Impact:**
   - **Core Skills Dimension ($D_1$):** Directly affected by critical skill proficiencies weighted by importance ($w_i$).
   - **Related Skills Dimension ($D_2$):** Affected by auxiliary skill upgrades and semantic taxonomy matches.
   - **Experience & Execution ($D_3$):** Proficiency interacts with verified duration and depth.
   - **Market Relevance ($D_4$):** Evaluated against current demand frequencies.
   - **Evidence Grounding ($D_5$):** Penalizes unbacked claims.

3. **Composite Readiness:**
   $$\text{Overall Readiness} = \sum_{d=1}^5 w_d \cdot S_d$$
   $$\Delta = \text{Readiness}_{\text{hypothetical}} - \text{Readiness}_{\text{baseline}}$$

All calculations are evaluated on the server using deterministic Python algorithms (`calculate_compatibility`); no client-side math fabrication occurs.

---

## 5. Persistence & Data Integrity

### 5.1 Profile Level Updates
- **Single Skill Update:** `PATCH /api/v1/resumes/{resume_id}/skills/{skill_name}/proficiency`
  - Validates skill existence in candidate's parsed resume.
  - Updates `CandidateSkill.proficiency_level`.
  - Recalculates effective coverage and returns updated `{ new_proficiency, readiness_delta }`.
- **Bulk Skill Updates:** `PUT /api/v1/resumes/{resume_id}/proficiencies`
  - Atomically applies key-value pairs `{"Python": 85, "SQL": 90}` in a single database transaction.

### 5.2 Scenario Persistence
- Hypothetical sliders default to `persist: false`.
- Users can click **"Save Scenario"** to persist the hypothetical configuration to `CandidateScenario`:
  - `POST /api/v1/analyses/{analysis_id}/scenarios`
  - Saves adjustments, timestamp, scenario title, and calculated delta.
  - Active scenarios can be retrieved (`GET /analyses/{id}/scenarios`), compared (`GET /analyses/{id}/scenarios/compare`), soft-deleted (`DELETE /scenarios/{id}`), or restored (`POST /scenarios/{id}/restore`).

---

## 6. Verification & Test Evidence

| Test Scope | Verification Method | Outcome |
| :--- | :--- | :--- |
| **Debounce & Race Condition** | Automated sequence test dispatching 5 rapid requests | Older responses safely discarded; final state strictly matches last request |
| **Response Unwrapping** | Verified `readiness_delta` display in UI on level change | Displays correct positive delta (+X.X%) without `undefined` errors |
| **Mathematical Determinism** | Pytest mathematical invariant test suite | 102/102 tests passed; exact score reproduction verified |
| **Database Persistence** | Reloaded profile after `PATCH` and checked DB record | Persisted value exactly matches user-selected proficiency |
| **UI Rendering & Styling** | Headless browser inspection of custom slider controls | Dark-themed track and glowing teal thumb render cleanly without distortion |
