# SKILLORA V6 — Institutional Career Intelligence & Multi-Tenant Workspaces Specification (Phase 7)

## 1. System Vision & Product Positioning

SKILLORA is an **Explainable Multi-Agent Career Intelligence System for Skill Gap Analysis**.
In Phase 7, SKILLORA expands from serving individual candidates to empowering universities, colleges, departments, and training organizations through **Institutional Career Intelligence, Multi-Tenant Workspaces, and Workforce Analytics**.

### Key Architectural Tenet: Connected Dual Environments
The application provides two seamlessly connected yet strictly isolated environments:
1. **Individual Career Intelligence (Candidate Environment)**:
   - 27 foundational and advanced capabilities (resume intelligence, canonical skill extraction, hybrid matching, 5-D compatibility indicators, explainable gaps, multi-horizon roadmaps, portable skill passports, Career Copilot, outcome tracking).
   - Candidate sovereignty: Complete ownership of profile data, verified skills, and sharing permissions.
2. **Institutional Career Intelligence (Institutional Environment)**:
   - Department and academic program management.
   - Cohort establishment and bulk onboarding via RFC-4180 CSV.
   - Course catalog management and syllabus AI skill extraction with human-in-the-loop review.
   - Empirical Curriculum-to-Market Gap benchmarking against active job requirements.
   - Privacy-preserving cohort skill heatmaps with small-cell suppression ($< 5$ consented students suppressed).
   - Career Advisor workspace with AES-256 encrypted confidential guidance notes.
   - Departmental learning roadmap templates personalizable by students.
   - Placement and outcome analytics with strict cohort size protection ($n \ge 30$).
   - JSON report bundles and RFC-4180 CSV exports.

> [!IMPORTANT]
> **Strict Non-Hiring & Non-Admissions Boundary:**
> SKILLORA is explicitly a career-development and educational decision-support platform. It is **NOT** an automated admissions filtering system, student ranking system, candidate elimination tool, or hiring probability predictor.

---

## 2. Institutional Target Users & Personas

| Role Name | Scope of Access | Primary Tasks |
|---|---|---|
| **Organization Owner (`org_owner`)** | Full Organization | Org provisioning, billing/tier oversight, institution admin invitations, root audit log inspection. |
| **Institutional Admin (`inst_admin`)** | Full Organization | Department creation, program setup, cohort management, bulk student CSV onboarding, member role assignment. |
| **Faculty Member (`faculty`)** | Academic Program / Courses | Course catalog curation, syllabus uploads, AI skill extraction trigger, human-in-the-loop skill mapping approval/rejection. |
| **Career Advisor (`career_advisor`)** | Assigned / Consented Students | Scoped candidate profile inspection, AES-256 encrypted guidance notes creation, roadmap template recommendations. |
| **Institutional Analyst (`inst_analyst`)** | Program / Cohort Analytics | Curriculum-to-Market Gap analysis, cross-cohort competency heatmaps, JSON and CSV accreditation report generation. |
| **Placement Officer (`placement_officer`)** | Consented Outcomes | Consented placement and interview rate analytics ($n \ge 30$ protected), employer hiring trend inspection. |

---

## 3. High-Level Architecture & Multi-Tenant Isolation

Institutional workspaces are tenant-isolated at the database level using PostgreSQL Row Level Security (RLS):
- Every organization is assigned a distinct immutable UUID `tenant_id`.
- The PostgreSQL session variable `app.current_tenant` is armed on every HTTP request by `get_org_context` or `require_roles`.
- 10 Class C institutional tables enforce `FORCE ROW LEVEL SECURITY`.
- `institutional_data_shares` implements a dual-tenant access policy, allowing candidates to inspect/revoke shares and authorized institutional members to view granted records.
- Connection pooling checkins safely clear `app.current_tenant` via SQLAlchemy pool listeners.

---

## 4. Key Functional Modules

### A. Academic Hierarchy
- **Departments**: Distinct academic or functional divisions (e.g., Computer Science, Electrical Engineering).
- **Academic Programs**: Degree programs (e.g., B.S. in Computer Science, M.S. in Data Analytics).
- **Cohorts**: Time-delimited student groups (e.g., Class of 2026, Fall 2024 Transfer Cohort).
- **Student Onboarding**: Single student enrollment and bulk RFC-4180 CSV onboarding (`email`, `student_identifier`, `full_name`).

### B. Granular Consent & Scoped Sharing
- Candidates explicitly grant access to specific resource categories:
  - `skills`: Verified and extracted skills.
  - `profile`: Headline and target role.
  - `roadmaps`: Active learning milestones.
  - `analyses`: 5-D compatibility indicators and skill gap reports.
  - `evidence_summary`: Aggregated verification metrics.
- Expiration tracking (`expires_at`) and instantaneous candidate revocation (`POST /shares/{id}/revoke`).

### C. Curriculum Intelligence & Human-in-the-Loop Review
- Course catalog with credits, semester, course code, and official syllabus text.
- AI skill extraction parses syllabus text, identifies canonical taxonomy concepts, extracts evidence snippets, and assigns extraction confidence scores.
- Review workflow: All extracted skills enter `pending_review` until an authorized faculty member or admin marks them `approved` or `rejected`.
- Program Curriculum Coverage: Explainable calculation of canonical taxonomy coverage across degree programs.

### D. Curriculum-to-Market Gap Analyzer
- Empirical benchmarking of approved curriculum mappings against active market job postings in PostgreSQL.
- Categorizes gaps into:
  - `critical_gaps`: Skills required across $> 40\%$ of matching jobs but absent in approved curriculum.
  - `important_gaps`: Preferred skills appearing across $20\%-40\%$ of market jobs.
  - `foundational_prerequisites`: Core prerequisite skills identified via the DAG taxonomy.
  - `curriculum_surplus`: Niche or emerging topics covered in syllabus but infrequent in current job postings.
- Generates actionable institutional curriculum recommendations.

### E. Privacy-Preserving Cohort Skill Intelligence
- Aggregates skill distributions across consented cohort candidates.
- **Small-Cell Suppression Rule**: If a skill is held by $< 5$ consented students, its frequency is suppressed to prevent statistical re-identification.
- **Minimum Cohort Size Rule**: Requires at least 10 consented students to display cohort distribution heatmaps.

### F. Career Advisor Workspace & Encrypted Guidance Notes
- Scoped candidate profiles restricted to consented categories.
- Confidential advisor notes encrypted with AES-256 via `PgpEncryptedText` in PostgreSQL.
- Plaintext is never stored in DB storage, logs, or error dumps; transparently decrypted upon authorized retrieval.
- Visibility flag: `is_shared_with_student` determines whether note is visible in student portal or advisor-only.

### G. Departmental Roadmap Templates
- Faculty-designed learning roadmaps targeting specific high-demand roles.
- Students personalize templates against their existing verified profile: already-acquired skills are automatically filtered out, generating personalized `RoadmapItem` records.

### H. Placement & Outcome Intelligence ($n \ge 30$)
- Descriptive outcome analytics based on self-reported applications from candidates opting into research sharing.
- Strict $n \ge 30$ cohort protection: if fewer than 30 candidates are opted in, statistics are fully suppressed with `SAMPLE_SIZE_BELOW_THRESHOLD`.

### I. Institutional Reports & RFC-4180 CSV Exports
- Structured JSON preview bundles with full metadata provenance and methodological disclosures.
- Direct RFC-4180 CSV export endpoints for Curriculum Gaps, Skill Coverage, and Cohort Distributions.

