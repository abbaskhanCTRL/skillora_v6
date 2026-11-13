# SKILLORA V6 — Product & Engineering Roadmap (Phase 7 Final)

> **Product Principle:** Maintain locked, transparent 5-D scoring invariants and privacy-by-design while evolving intelligence depth, empirical calibration, and operational scale strictly based on verified evidence.

---

## Phase 7 Deliverables — Completed & Verified (2026-11-13)
- **Multi-Tenant Institutional Workspaces:** Organization, Department, Academic Program, and Cohort hierarchy with strict PostgreSQL Row-Level Security (`FORCE ROW LEVEL SECURITY` across 10 Class C tables) and automatic tenant clearing on connection checkin.
- **Bulk Student Onboarding:** RFC-4180 compliant CSV ingestion engine with transactional rollback, format validation, and automated student profile provisioning.
- **Granular Candidate-Controlled Consent Sharing:** Dual-tenant sharing model with granular scope permissions (`skills`, `profile`, `roadmaps`, `analyses`, `evidence_summary`), time-bound expiration, and instant one-click student revocation.
- **Curriculum Intelligence Engine:** Course catalog management, syllabus AI skill extraction with verbatim evidence citations and confidence scoring, human-in-the-loop faculty review queue (`pending_review`, `approved`, `rejected`), and academic program taxonomy coverage metrics.
- **Empirical Curriculum-to-Market Gap Analyzer:** Live benchmarking of approved curriculum skills against active PostgreSQL job market postings, calculating alignment scores, critical missing skills, important gaps, foundational prerequisites, curriculum surplus, and actionable syllabus enhancement recommendations.
- **Privacy-Preserving Cohort Skill Intelligence:** Aggregate skill frequency and proficiency distributions enforcing Small-Cell Suppression ($< 5$ students suppressed) and minimum cohort size ($n \ge 10$) to prevent student re-identification.
- **Career Advisor Workspace:** AES-256 encrypted confidential guidance notes (`advisor_notes.notes_encrypted` via `PgpEncryptedText`), scoped consented student profile views, and follow-up action items.
- **Institutional Roadmap Templates:** Departmental learning pathways publishable to student cohorts, adoptable and personalizable by students without mutating personal roadmaps.
- **Consented Placement & Outcome Intelligence:** Longitudinal career outcome and salary benchmarking strictly protected by $n \ge 30$ minimum sample sizes.
- **Accreditation & Institutional Reporting:** Comprehensive JSON bundles and RFC-4180 CSV export endpoints for departmental assessment and ABET/AACSB accreditation documentation.
- **Next.js 15 Institutional Workspace UI:** Full-featured frontend screen with 9 specialized sub-tabs (Overview, Cohorts, Curriculum, Market Gap, Heatmap, Advisor, Templates, Outcomes, Reports), type-safe API client, and zero lint errors.

---

## Phase 6 Deliverables — Completed & Verified (2026-11-12)
- **Candidate Skill Evidence Graph & Decay:** Time-weighted evidence modeling with exponential decay ($w(t) = e^{-\lambda \Delta t}$), contradiction detection, and human resolution recording.
- **Multi-Horizon Career Strategy:** Personalized 3-horizon career plans (Immediate 0-3mo, Tactical 3-12mo, Aspirational 1-3yr) and PageRank career transition graphs.
- **Adaptive Scenario Optimizer:** Greedy Knapsack effort-constrained skill acquisition simulation respecting the $c=0$ ceiling invariant.
- **Free Learning Ecosystem:** Curated open-access resources (MIT OCW, Khan Academy, Coursera Free, edX Free audit, MDN, YouTube Edu) with progress tracking.
- **Portfolio & GitHub Intelligence:** Public repo topic/commit parsing and candidate-confirmed evidence nodes.
- **Verifiable Skill Passport v2:** Canonical JSON payload hashing with SHA-256 and constant-time HMAC-SHA256 signature verification.
- **Signed Webhook Engine & Adapters:** Outbound signed webhooks with `X-Skillora-Signature`, `X-Skillora-Timestamp` anti-replay protection, and exponential backoff.
- **Proactive Career Copilot Proposals:** Action proposals requiring explicit candidate confirmation and respecting opt-out preferences.
- **Continuous Outcome Learning:** Privacy-preserving aggregated pathway weight updates strictly gated at $k \ge 30$ opted-in candidates.

---

## Horizon 1 — Enterprise LMS Integration & Syllabus OCR (`0–8 Weeks`)
1. **LTI 1.3 / Advantage LMS Connector:** Implement IMS Global LTI 1.3 standard integration (Canvas, Blackboard, Moodle) for single sign-on (SSO), roster synchronization, and deep-linking into course curriculum analyses.
2. **Automated Syllabus Document OCR:** Containerized document parsing pipeline for PDF, DOCX, and PPTX syllabus uploads using PyMuPDF and layout-aware text extraction.
3. **Faculty Curriculum Co-Pilot:** Grounded interactive tool for faculty members to simulate curriculum adjustments and evaluate real-time projected market alignment score impacts.
4. **Asynchronous Background Processing for Dense Embedding Generation:**
   - **Current Bottleneck:** Synchronous execution of dense embedding generation (`all-MiniLM-L6-v2`) and requirements extraction within `POST /jobs/manual` causes p95 latencies up to 11.35 seconds on CPU-only hardware.
   - **Affected Endpoints:** `POST /api/v1/jobs/manual`, `POST /api/v1/jobs/analyze`.
   - **Proposed Background Architecture:** Decouple embedding generation into a distributed worker queue (Celery/Redis or async worker pool) with persistent job status records.
   - **User-Facing Processing Status:** Return `HTTP 202 Accepted` with a tracking URI (`GET /api/v1/jobs/{id}/status`) and WebSocket progress streaming, reducing initial API response time below 50ms.
   - **Retry & Failure Handling:** Exponential backoff (max 3 retries) with dead-letter queue logging and clean transaction rollback on unrecoverable failures.

---

## Horizon 2 — Multi-Worker Horizontal Scaling & Distributed Workspaces (`8–18 Weeks`)
1. **Horizontal API Scaling & Distributed RLS Session Management:** Distributed connection pooling with Redis-backed session tenant validation across multi-node Kubernetes clusters.
2. **Offloaded Ingestion & Batch Analytics Workers:** Move heavy cohort skill aggregations, curriculum market gap computations, and live job feed ingestions to isolated background worker pools.
3. **Federated Cross-Institutional Consortium Analytics:** Privacy-preserving federated analytics allowing multi-university systems to benchmark aggregate curriculum alignment without sharing student PII.

---

## Horizon 3 — Decentralized Trust & Global Career Mobility (`5–10 Months`)
1. **W3C Verifiable Credentials (VC) with Institutional Endorsement:** Issue cryptographically verifiable academic skill credentials co-signed by candidate and accredited institution with decentralized DID anchors.
2. **Continuous Accreditation Telemetry:** Real-time dashboards mapped directly to ABET, AACSB, and IEEE computing curriculum guidelines for automated compliance reporting.
3. **Multilingual Institutional Expansion:** Open-weights localization layer for multinational university networks supporting regional skill taxonomies and local labor market indices.
