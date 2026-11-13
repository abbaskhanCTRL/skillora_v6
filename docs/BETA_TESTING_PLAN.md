# SKILLORA V6 — Beta Testing & Pilot Rollout Plan

> **Document Scope:** Phase 5 Task J deliverable defining an actionable, honest pilot beta program for SKILLORA V6 without fabricated SLAs or unmeasured production claims.

---

## 1. Beta Cohort Structure & Safeguards
- **Target Cohort Size:** `15–25` real job-seeker candidates (`role="candidate"`) and `3–5` opted-in reviewers (`role="recruiter"`).
- **Eligibility & Registration:** Self-registration via `POST /api/v1/auth/register` (`candidate`-only lock enforced; privileged `recruiter`/`admin` accounts provisioned manually by an operator).
- **Privacy & Consent Boundaries:**
  - `ConsentRecord` defaults all optional data uses (`research_outcomes`, `recruiter_sharing`) to `false` (OFF).
  - Uploaded resumes remain AES-256-GCM encrypted (`.enc`) on server storage and ORM `PgpEncryptedText` in PostgreSQL 16; recruiters receive consent-scoped summaries only (`raw_resume_excluded=true`, email withheld).
  - Aggregate outcome analytics (`/admin/outcomes/analytics`) stay locked (`insufficient_sample_size`) until `n >= 30` unique opted-in candidates log outcomes.

---

## 2. Pilot Evaluation Protocol (Week-by-Week)

| Phase | Timeline | Focus & Executed Actions | Measurable Exit Criteria (Observed Telemetry) |
|---|---|---|---|
| **PilotPrep** | Pre-Day 1 | Deploy single-host stack (`docker compose up -d --build` or managed PG 16 + Uvicorn), verify `/health/ready` (`200`), verify `0005` head & `761` job embeddings backfilled, run pre-pilot `pg_dump`. | `0` audit violations (`audit.py`), `check_spec_lock.py` exit `0`, verified restore into scratch DB. |
| **Wave 1: Onboarding & Resume Parsing** | Days 1–4 | Candidates upload real PDF/DOCX/TXT resumes, inspect extracted spans on `/profile`, correct proficiencies, and tag `false_positive` / `missing_skill` via in-app `FeedbackWidget` (`POST /api/v1/feedback`). | Upload 5xx rate `= 0%`; `ExtractionError` clear guidance rate on scanned PDFs; collect >= 30 human spot-check rows into `eval/gold/spot_check.csv` (to compute Cohen's $\kappa$). |
| **Wave 2: Analysis, Gaps & Career Tools** | Days 5–10 | Candidates run 10-agent workspace (`/workspace`), analyze target JDs (`/analyzer`), test `/roles`, `/simulator`, `/roadmap`, `/copilot`, and `/passport`. | Track per-agent timeout/skip warnings via `AgentRun.execution_trace`, prompt-injection filter events (`skillora_prompt_injection_detected_total`), and feedback ratings across `extraction` / `recommendation` / `copilot`. |
| **Wave 3: Outcomes & Governance Review** | Days 11–14 | Candidates optionally track job applications (`/outcomes`), test consent grants/revocations (`/passport` -> `/recruiter`), and admins triage `GET /api/v1/feedback/review-queue`. | Admin/reviewer triages all submitted feedback without auto-mutating canonical `skills.json`; confirm permanent deletion (`DELETE /auth/me`) cleanly removes test beta accounts on request. |

---

## 3. Instrumentation & Bug Triage Channels
- **Prometheus Metrics (`/metrics`):** Monitor `skillora_http_requests_total`, `skillora_agent_stage_duration_seconds`, `skillora_upload_validation_failures_total`, `skillora_rate_limit_blocks_total`, and `skillora_prompt_injection_detected_total`.
- **Structured Logs (`X-Request-ID`):** Correlate user-reported errors using response header `X-Request-ID` in `structlog` output (email/token/PII redacted via `redact_pii`).
- **Governance Triage Queue (`GET /api/v1/feedback/review-queue`):** Captures extraction/recommendation failure patterns cleanly under operator supervision before any curator edits `backend/data/taxonomy/skills.json`.

---

## 4. Rollback & Abort Triggers
1. Any cross-tenant data visibility anomaly or RLS check failure (`test_rls_security.py` / `audit.py`).
2. Sustained `/health/ready` `503` failures or unhandled HTTP 5xx spikes in structured logs.
3. Unexpected regression violating `check_spec_lock.py` or `c=0` ceiling invariant.
   - **Action:** Place pilot behind maintenance page, capture diagnostic `pg_dump`, execute `BACKUP_AND_RECOVERY.md` rollback procedure.

