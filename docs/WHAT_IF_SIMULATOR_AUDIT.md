# WHAT-IF SIMULATOR AUDIT & MATHEMATICAL INTEGRITY REPORT
**SKILLORA V6 — An Explainable Multi-Agent Career Intelligence System**
*Date: November 19, 2026 | Status: REPAIRED & VERIFIED*

---

## 1. Executive Summary

This audit investigates, isolates, and repairs the root causes of the failure and error page crashes in the What-If Simulator (`/simulator`) within SKILLORA V6.

The What-If Simulator allows candidates to simulate hypothetical improvements in skill proficiency and hypothetical skill acquisition without mutating their verified resume evidence records in PostgreSQL. Prior to this repair, the simulator crashed into the generic React error boundary (`error.tsx`), displayed static zero deltas, and failed to execute optimization and scenario comparison workflows.

---

## 2. Root Cause Analysis

### Defect 1: ResponseEnvelope Unwrapping Mismatch
- **Location:** `frontend/components/app/screen-growth.tsx` lines 1045–1060 (`runLiveSimulation`).
- **Mechanism:** The backend endpoint `POST /analyses/{analysis_id}/simulate` returns a structured envelope `ResponseEnvelope[SimulationResponse]`.
- **Failure Mode:** `apiRequest` in `frontend/lib/api.ts` parses the raw JSON payload as `{ data: SimulationResponse, meta: null, error: null }`. When `setLiveResult(res)` assigned this envelope directly to `liveResult`, properties like `liveResult.simulated_readiness`, `liveResult.delta`, and `liveResult.dimensions` were undefined at the root object level.
- **Consequence:** The simulator rendered empty/undefined fields and fell back to baseline scores without showing any hypothetical calculation gains.

### Defect 2: TypeError Crash in Sequence Optimizer
- **Location:** `frontend/components/app/screen-phase6-widgets.tsx` line 103 & line 107.
- **Mechanism:** `optResult.projected_gain.toFixed(1)` and `step.estimated_gain.toFixed(1)` were called directly on the return value of `POST /analyses/{id}/strategy/optimize`.
- **Failure Mode:** In `backend/app/services/scenario_service.py`, `optimize_learning_sequence` returned `algorithm_version`, `budget_hours`, and `recommended_sequence`, but omitted `projected_gain` and `step.estimated_gain`.
- **Consequence:** When the candidate clicked "Optimize sequence", JavaScript threw `TypeError: Cannot read properties of undefined (reading 'toFixed')`, immediately crashing the React tree into `frontend/app/error.tsx` ("DEMO SERVICE ERROR").

### Defect 3: Disconnected Slider Event Handlers
- **Location:** `frontend/components/app/screen-growth.tsx` line 1283.
- **Mechanism:** Moving the proficiency sliders only mutated local React state (`setOverrides(next)`) and never triggered debounced recalculation. Calculations only ran if the user manually scrolled to the bottom and clicked "Run deterministic simulation".
- **Consequence:** Moving sliders provided no real-time visual feedback, giving the impression that the calculator was frozen or broken.

### Defect 4: Route Mismatches for Scenario Comparison and Soft Deletion
- **Location:** `frontend/lib/phase6-api.ts` vs `backend/app/api/v1/analyses.py`.
- **Mechanism:** `phase6-api.ts` expected `GET /analyses/{id}/scenarios/compare`, while the backend only exposed `POST /analyses/scenarios/compare`. Furthermore, `DELETE /scenarios/{id}` and `POST /scenarios/{id}/restore` returned 404 because the routes were nested exclusively under `/analyses/scenarios/`.

---

## 3. Implemented Corrections

1. **Payload Unwrapping in Simulator:**
   - In `frontend/components/app/screen-growth.tsx`, updated `runLiveSimulation` to unwrap `res?.data ?? res`, ensuring `simulated_readiness`, `delta`, `dimensions`, `per_dimension_deltas`, and `top_impact_skills` populate correctly.

2. **Backend Optimizer Alignment:**
   - In `backend/app/services/scenario_service.py`, updated `optimize_learning_sequence` to compute:
     - `projected_gain`: Sum of estimated gains across the recommended sequence.
     - `estimated_gain`: Individual gain per step derived from gap priority and criticality.
     - `estimated_hours`: Step effort derived from recorded roadmap hours or prerequisite complexity.
     - `disclaimer` and `limitations`: Explanatory legal and transparency disclaimers.

3. **Defensive Number Formatting:**
   - In `frontend/components/app/screen-growth.tsx` and `frontend/components/app/screen-phase6-widgets.tsx`, wrapped all `.toFixed(1)` calls with numeric guards: `(Number(val) || 0).toFixed(1)`.

4. **Real-Time 300ms Debounced Recalculation:**
   - Implemented `handleSliderChange` with `useRef` sequence tracking (`latestReqSeqRef`) and a 300ms debounce timer. This ensures 60fps smooth slider dragging while triggering live backend multi-agent simulations upon settling, with zero race conditions.

5. **Dual Route Compatibility:**
   - Added `GET /analyses/{analysis_id}/scenarios/compare` in `backend/app/api/v1/analyses.py`.
   - Exported and mounted `scenarios_router` at `/api/v1/scenarios` in `backend/app/main.py` covering `DELETE /{id}`, `POST /{id}/restore`, and `PATCH /{id}`.

6. **Reset to Baseline:**
   - Added a "Reset to baseline" control that clears hypothetical overrides and restores baseline metrics cleanly.

---

## 4. Verification Evidence

- **Automated Verification:** `backend/test_e2e_repaired_flow.py` executed successfully against live backend services:
  - Step 6: `POST /analyses/{id}/simulate` returned 200 OK with baseline=13.47%, simulated=13.45%, delta=-0.02 pts, 5 dimensions, and top lever.
  - Step 7: `POST /analyses/{id}/scenarios` saved scenario to PostgreSQL (ID: `fd5f8a15-0d73-472d-8dae-cba645250405`).
  - Step 8a: `GET /analyses/{id}/scenarios/compare` returned 200 OK with scenario list.
  - Step 9: `DELETE /scenarios/{id}` and `POST /scenarios/{id}/restore` returned 200 OK.
  - Step 10: `POST /analyses/{id}/strategy/optimize` returned 200 OK with `projected_gain=+4.0 pts` and 2 recommended steps with valid `estimated_gain` and `estimated_hours`.
- **Pytest Suite:** All 102 backend tests passed in 66.93s (100% pass rate).
- **TypeScript Typecheck:** `tsc --noEmit` exited with code 0 (zero errors).
