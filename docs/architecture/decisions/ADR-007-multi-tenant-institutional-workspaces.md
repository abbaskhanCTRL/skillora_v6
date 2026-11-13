# ADR-007: Multi-Tenant Institutional Workspaces & Row Level Security

## Context
SKILLORA V6 Phase 7 extends the platform to institutional stakeholders (universities, colleges, training centers).
Institutional operations involve student cohorts, course catalogs, syllabus skill extractions, confidential advisor notes, and cohort analytics.
A foundational requirement is absolute multi-tenant isolation: Organization A must never view Organization B's academic structures, student rosters, or advisor notes.
Furthermore, student data is candidate-sovereign: institutions must not access candidate skills or roadmaps without explicit, revocable consent.

## Decision
1. **PostgreSQL 16 Row Level Security (RLS)**:
   - Partition all institutional data models (`departments`, `academic_programs`, `cohorts`, `cohort_memberships`, `courses`, `course_skill_mappings`, `advisor_notes`, `institutional_roadmap_templates`, `curriculum_gap_cache`, `institutional_import_logs`) as Class C tenant-isolated tables with `FORCE ROW LEVEL SECURITY`.
   - Constrain row operations via `tenant_id = current_setting('app.current_tenant', true)`.
   - Clear tenant GUC `app.current_tenant` on connection checkin via SQLAlchemy pool listener `_clear_tenant_guc_on_checkin` to prevent connection reuse contamination.
2. **Dual-Tenant Candidate Consent Sharing (`institutional_data_shares`)**:
   - The share record references both the candidate's tenant and the target organization.
   - Access policies permit candidates to inspect and revoke their shares while allowing authorized institutional staff to read active records.
3. **AES-256 Confidential Advisor Guidance Notes**:
   - Encrypt `AdvisorNote.note_text` using `PgpEncryptedText` in PostgreSQL. Raw storage contains encrypted ciphertext only. Transparently decrypted only on authorized retrieval.
4. **Privacy-Preserving Workforce Analytics**:
   - Enforce Small-Cell Suppression ($< 5$) on cohort skill distributions.
   - Enforce Minimum Cohort Size ($n \ge 30$) on placement and outcome intelligence.

## Consequences
- Strict database-level isolation guarantees zero cross-tenant leakage even in the event of application logic vulnerabilities.
- Candidate sovereignty is mathematically guaranteed.
- Zero extra licensing or cloud services required; operates natively on open-source PostgreSQL 16.

