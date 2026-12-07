# TARGET ROLE INTEGRATION AUDIT & SPECIFICATION
**SKILLORA V6 — Explainable Career Intelligence Architecture**
*Date: November 19, 2026 | Status: REPAIRED & VERIFIED*

---

## 1. Executive Summary

This report documents the architectural audit, remediation, and verification of target career role selection across SKILLORA V6.

Prior to this correction, the resume upload workflow (`/resume`) and the candidate profile workflow (`/profile`) suffered from critical functional gaps:
1. After uploading a resume, candidates had no option to select their intended career role; the system defaulted to an opaque matching algorithm without candidate input.
2. The candidate profile section contained an unassisted, unvalidated plain text input for `target_role` that had no connection to active database postings or role taxonomies.
3. When multi-agent compatibility analyses were executed, candidate target role preferences stored in `CandidateProfile` were bypassed if an explicit `target_job_id` was not passed.

---

## 2. Root Cause Analysis

### Defect 1: Absence of Target Role Selection on Resume Screen
- **Location:** `frontend/components/app/screen-core.tsx` `ResumeScreen` (lines 847–881).
- **Mechanism:** Upon successful resume parsing, the UI only displayed parsed chips and a link: `"Review the full profile"`. There was no UI component or action to select a target role or trigger a benchmark analysis against an intended career aspiration.

### Defect 2: Unassisted Input in Candidate Profile
- **Location:** `frontend/components/app/screen-phase3.tsx` `CandidateProfilePanel` (lines 1072–1080).
- **Mechanism:** `targetRole` was an isolated text input without search assistance, suggestions, or link to real market job profiles in PostgreSQL.

### Defect 3: Target Role Bypass in Multi-Agent Pipeline
- **Location:** `backend/app/services/pipeline_service.py` (`match_and_analyze_resume`, lines 78–82) and `backend/app/api/v1/analyses.py` (`run_analysis`, lines 103–107).
- **Mechanism:** When `target_job_id` was not provided in the request, the pipeline called `find_best_matching_job_id(cand_skills, db)`, finding the closest match to current skills rather than the candidate's declared target role. This forced candidates with entry-level skills into generic entry roles instead of calculating real skill gaps against their target role (e.g. Senior Data Engineer).

---

## 3. Implemented Corrections

### 1. Dedicated Target Role Catalog Endpoint (`GET /api/v1/jobs/roles`)
- Added `@router.get("/roles")` in `backend/app/api/v1/jobs.py` preceding `/{job_id}`.
- Aggregates distinct job postings from the live database (706 jobs) combined with curated career role profiles across categories:
  - Data & Analytics (Data Engineer, Senior Data Engineer)
  - AI & ML (Machine Learning Engineer, Senior ML Engineer)
  - Software Engineering (Full Stack Engineer, Backend Engineer, Senior React Developer)
  - Cloud & DevOps (DevOps & Cloud Engineer, Cloud Solutions Architect)
- Returns `job_count`, `category`, and `representative_job_id` for each role.

### 2. Resume Screen Target Role Selector & Instant Analysis
- In `frontend/components/app/screen-core.tsx` (`ResumeScreen`):
  - Fetches verified roles on mount from `/api/v1/jobs/roles`.
  - Renders a prominent "SELECT TARGET CAREER ROLE" block immediately upon resume upload.
  - Provides a combobox with `<datalist>` auto-suggestions plus quick-select role chips.
  - Implemented `handleRunTargetAnalysis`: Saves target role to candidate profile via `PATCH /profile`, triggers `POST /analyses/run` with `{ resume_id, target_role }`, and routes smoothly to `/analyzer`.

### 3. Profile Screen Target Role Enhancements
- In `frontend/components/app/screen-phase3.tsx` (`CandidateProfilePanel`):
  - Enhanced the Target Role field with `<datalist id="profile-target-roles-list">` fed by live database roles.
  - Added an inline `"Analyze"` action button that saves profile changes and triggers an instant 5-D compatibility recalculation against the chosen target role.

### 4. Target Role Awareness in Analysis Pipeline
- In `backend/app/services/pipeline_service.py` and `backend/app/api/v1/analyses.py`:
  - Updated selection logic: If `target_job_id` is omitted, the pipeline inspects `req.target_role` or queries `CandidateProfile.target_role`.
  - Performs an authoritative case-insensitive ILIKE match against real active job postings in PostgreSQL to anchor the analysis snapshot to the candidate's chosen role before falling back to generic matching.

---

## 4. Verification Evidence

- **End-to-End Test Execution (`backend/test_e2e_repaired_flow.py`):**
  - `GET /api/v1/jobs/roles` returned 200 OK with 40 distinct roles (e.g. Backend Engineer: 31 jobs).
  - Updated candidate profile with `target_role = 'Data Engineer'`.
  - Uploaded resume without specifying job ID: Pipeline automatically resolved the candidate's target role to `'Staff Data Engineer'` from the real job database (Analysis ID: `8aab99ca-52a7-4d12-9993-70cb561854d1`).
  - Gaps, readiness (13.47%), and dimensional scores were computed strictly against the Data Engineer requirements.
