# SKILLORA V6 — Institutional Data Model & PostgreSQL Schema (Phase 7)

## 1. Overview & Multi-Tenant Database Architecture

Phase 7 introduces 13 new database models to support institutional workspaces, academic hierarchy, course syllabi, curriculum mappings, encrypted advisor notes, and cohort analytics.
All models inherit from SQLAlchemy `Base` and are partitioned under PostgreSQL Row-Level Security (RLS).

---

## 2. Entity-Relationship Diagram

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ ORGANIZATION_MEMBERSHIPS : has
    ORGANIZATIONS ||--o{ DEPARTMENTS : contains
    ORGANIZATIONS ||--o{ ACADEMIC_PROGRAMS : manages
    ORGANIZATIONS ||--o{ COHORTS : organizes
    ORGANIZATIONS ||--o{ COURSES : offers
    ORGANIZATIONS ||--o{ INSTITUTIONAL_DATA_SHARES : receives
    ORGANIZATIONS ||--o{ ADVISOR_NOTES : records
    ORGANIZATIONS ||--o{ INSTITUTIONAL_ROADMAP_TEMPLATES : defines
    ORGANIZATIONS ||--o{ INSTITUTIONAL_IMPORT_LOGS : tracks

    DEPARTMENTS ||--o{ ACADEMIC_PROGRAMS : administers
    ACADEMIC_PROGRAMS ||--o{ COHORTS : graduates
    ACADEMIC_PROGRAMS ||--o{ COURSES : includes
    COHORTS ||--o{ COHORT_MEMBERSHIPS : enlists
    COURSES ||--o{ COURSE_SKILL_MAPPINGS : maps
    USERS ||--o{ ORGANIZATION_MEMBERSHIPS : joins
    USERS ||--o{ COHORT_MEMBERSHIPS : belongs_to
    USERS ||--o{ INSTITUTIONAL_DATA_SHARES : grants
    USERS ||--o{ ADVISOR_NOTES : subjects
```

---

## 3. Detailed Table Specifications

### 3.1 `organizations`
Directory table storing institutional tenants.
- `id` (VARCHAR(36), PK): UUID.
- `tenant_id` (VARCHAR(36), NOT NULL, UNIQUE): Isolated tenant identifier.
- `name` (VARCHAR(255), NOT NULL): Legal / academic institution name.
- `slug` (VARCHAR(100), NOT NULL, UNIQUE): URL-safe organization slug.
- `org_type` (VARCHAR(50), NOT NULL): `university`, `college`, `training_center`, `department`.
- `website` (VARCHAR(255), NULL): Official website URL.
- `contact_email` (VARCHAR(255), NOT NULL): Administrative point of contact.
- `is_active` (BOOLEAN, NOT NULL, DEFAULT true).
- `created_at` (TIMESTAMPTZ, NOT NULL, DEFAULT utc_now).

### 3.2 `organization_memberships`
Directory mapping users to organizations with RBAC roles.
- `id` (VARCHAR(36), PK): UUID.
- `organization_id` (VARCHAR(36), FK `organizations.id`, NOT NULL).
- `user_id` (VARCHAR(36), FK `users.id`, NOT NULL).
- `role` (VARCHAR(50), NOT NULL): `org_owner`, `inst_admin`, `career_advisor`, `faculty`, `inst_analyst`, `placement_officer`.
- `title` (VARCHAR(150), NULL): Job title (e.g., Dean, Professor, Career Counselor).
- `department` (VARCHAR(150), NULL): Department name.
- `is_active` (BOOLEAN, NOT NULL, DEFAULT true).
- `created_at` (TIMESTAMPTZ, NOT NULL, DEFAULT utc_now).

### 3.3 `departments` (Class C - Tenant Isolated)
- `id` (VARCHAR(36), PK): UUID.
- `tenant_id` (VARCHAR(36), NOT NULL): Isolated tenant identifier.
- `organization_id` (VARCHAR(36), FK `organizations.id`, NOT NULL).
- `name` (VARCHAR(255), NOT NULL): Department name.
- `code` (VARCHAR(50), NOT NULL): Department code (e.g., `CS`, `EE`).
- `description` (TEXT, NULL).
- `created_at` (TIMESTAMPTZ, NOT NULL, DEFAULT utc_now).

### 3.4 `academic_programs` (Class C - Tenant Isolated)
- `id` (VARCHAR(36), PK): UUID.
- `tenant_id` (VARCHAR(36), NOT NULL): Isolated tenant identifier.
- `organization_id` (VARCHAR(36), FK `organizations.id`, NOT NULL).
- `department_id` (VARCHAR(36), FK `departments.id`, NOT NULL).
- `name` (VARCHAR(255), NOT NULL): Program name (e.g., `B.S. in Computer Science`).
- `code` (VARCHAR(50), NOT NULL): Program code (e.g., `CS-BS`).
- `degree_level` (VARCHAR(50), NULL): `bachelor`, `master`, `doctorate`, `certificate`, `bootcamp`.
- `graduation_credits` (FLOAT, NULL, DEFAULT 120.0).
- `created_at` (TIMESTAMPTZ, NOT NULL, DEFAULT utc_now).

### 3.5 `cohorts` (Class C - Tenant Isolated)
- `id` (VARCHAR(36), PK): UUID.
- `tenant_id` (VARCHAR(36), NOT NULL): Isolated tenant identifier.
- `organization_id` (VARCHAR(36), FK `organizations.id`, NOT NULL).
- `program_id` (VARCHAR(36), FK `academic_programs.id`, NOT NULL).
- `name` (VARCHAR(150), NOT NULL): Cohort label (e.g., `Class of 2026`).
- `enrollment_year` (INTEGER, NOT NULL).
- `expected_graduation_year` (INTEGER, NULL).
- `is_active` (BOOLEAN, NOT NULL, DEFAULT true).
- `created_at` (TIMESTAMPTZ, NOT NULL, DEFAULT utc_now).

### 3.6 `cohort_memberships` (Class C - Tenant Isolated)
- `id` (VARCHAR(36), PK): UUID.
- `tenant_id` (VARCHAR(36), NOT NULL): Isolated tenant identifier.
- `cohort_id` (VARCHAR(36), FK `cohorts.id`, NOT NULL).
- `user_id` (VARCHAR(36), FK `users.id`, NOT NULL).
- `student_identifier` (VARCHAR(100), NULL): Institutional Roll No or Student ID.
- `status` (VARCHAR(50), NOT NULL, DEFAULT 'active'): `active`, `graduated`, `withdrawn`, `on_leave`.
- `created_at` (TIMESTAMPTZ, NOT NULL, DEFAULT utc_now).

### 3.7 `institutional_data_shares` (Dual-Tenant Protected)
Enables candidate-controlled consent and selective scoping to organizations.
- `id` (VARCHAR(36), PK): UUID.
- `tenant_id` (VARCHAR(36), NOT NULL): Candidate's own tenant ID.
- `organization_id` (VARCHAR(36), FK `organizations.id`, NOT NULL).
- `candidate_id` (VARCHAR(36), FK `users.id`, NOT NULL).
- `share_scopes` (JSONB, NOT NULL, DEFAULT '["skills", "evidence_summary"]'): Array of allowed scopes.
- `status` (VARCHAR(50), NOT NULL, DEFAULT 'active'): `active`, `revoked`, `expired`.
- `expires_at` (TIMESTAMPTZ, NULL): Consent expiration timestamp.
- `revoked_at` (TIMESTAMPTZ, NULL): Explicit revocation timestamp.
- `created_at` (TIMESTAMPTZ, NOT NULL, DEFAULT utc_now).

### 3.8 `courses` (Class C - Tenant Isolated)
- `id` (VARCHAR(36), PK): UUID.
- `tenant_id` (VARCHAR(36), NOT NULL): Isolated tenant identifier.
- `organization_id` (VARCHAR(36), FK `organizations.id`, NOT NULL).
- `program_id` (VARCHAR(36), FK `academic_programs.id`, NOT NULL).
- `course_code` (VARCHAR(50), NOT NULL): Course code (e.g., `CS-301`).
- `course_name` (VARCHAR(255), NOT NULL): Course title.
- `credits` (FLOAT, NOT NULL, DEFAULT 3.0).
- `semester` (INTEGER, NULL).
- `description` (TEXT, NULL).
- `syllabus_text` (TEXT, NULL): Full syllabus text for AI skill extraction.
- `created_at` (TIMESTAMPTZ, NOT NULL, DEFAULT utc_now).

### 3.9 `course_skill_mappings` (Class C - Tenant Isolated)
Human-in-the-loop review queue for course syllabus skills.
- `id` (VARCHAR(36), PK): UUID.
- `tenant_id` (VARCHAR(36), NOT NULL): Isolated tenant identifier.
- `course_id` (VARCHAR(36), FK `courses.id`, NOT NULL).
- `canonical_skill_id` (VARCHAR(100), NOT NULL): Normalizer canonical skill ID.
- `skill_name` (VARCHAR(150), NOT NULL): Display skill name.
- `extraction_confidence` (FLOAT, NOT NULL, DEFAULT 0.85).
- `evidence_snippet` (TEXT, NULL): Exact quotation from syllabus proving skill relevance.
- `review_status` (VARCHAR(50), NOT NULL, DEFAULT 'pending_review'): `pending_review`, `approved`, `rejected`.
- `reviewer_id` (VARCHAR(36), FK `users.id`, NULL): Faculty or admin reviewer.
- `reviewer_notes` (TEXT, NULL).
- `source_type` (VARCHAR(50), NOT NULL, DEFAULT 'ai_extracted'): `ai_extracted`, `manual_entry`.
- `reviewed_at` (TIMESTAMPTZ, NULL).
- `created_at` (TIMESTAMPTZ, NOT NULL, DEFAULT utc_now).

### 3.10 `advisor_notes` (Class C - Tenant Isolated & Encrypted)
- `id` (VARCHAR(36), PK): UUID.
- `tenant_id` (VARCHAR(36), NOT NULL): Isolated tenant identifier.
- `organization_id` (VARCHAR(36), FK `organizations.id`, NOT NULL).
- `student_id` (VARCHAR(36), FK `users.id`, NOT NULL).
- `advisor_id` (VARCHAR(36), FK `users.id`, NOT NULL).
- `note_text` (`PgpEncryptedText`, NOT NULL): AES-256 encrypted confidential guidance.
- `is_shared_with_student` (BOOLEAN, NOT NULL, DEFAULT false).
- `created_at` (TIMESTAMPTZ, NOT NULL, DEFAULT utc_now).
- `updated_at` (TIMESTAMPTZ, NOT NULL, DEFAULT utc_now).

### 3.11 `institutional_roadmap_templates` (Class C - Tenant Isolated)
- `id` (VARCHAR(36), PK): UUID.
- `tenant_id` (VARCHAR(36), NOT NULL): Isolated tenant identifier.
- `organization_id` (VARCHAR(36), FK `organizations.id`, NOT NULL).
- `program_id` (VARCHAR(36), FK `academic_programs.id`, NULL).
- `title` (VARCHAR(255), NOT NULL): Template title.
- `target_role` (VARCHAR(150), NOT NULL): Target market role.
- `skill_clusters` (JSONB, NOT NULL, DEFAULT '[]'): Ordered array of canonical skills.
- `learning_activities` (JSONB, NOT NULL, DEFAULT '[]'): Suggested projects, labs, and tutorials.
- `milestones` (JSONB, NOT NULL, DEFAULT '[]'): Milestone schedule.
- `created_at` (TIMESTAMPTZ, NOT NULL, DEFAULT utc_now).

### 3.12 `curriculum_gap_cache` (Class C - Tenant Isolated)
- `id` (VARCHAR(36), PK): UUID.
- `tenant_id` (VARCHAR(36), NOT NULL): Isolated tenant identifier.
- `organization_id` (VARCHAR(36), FK `organizations.id`, NOT NULL).
- `program_id` (VARCHAR(36), FK `academic_programs.id`, NOT NULL).
- `target_role` (VARCHAR(150), NOT NULL).
- `market_alignment_score` (FLOAT, NOT NULL).
- `sample_jobs_count` (INTEGER, NOT NULL).
- `gap_details` (JSONB, NOT NULL): Cached structured gaps, surplus, and recommendations.
- `calculated_at` (TIMESTAMPTZ, NOT NULL, DEFAULT utc_now).
- `expires_at` (TIMESTAMPTZ, NOT NULL): TTL expiration.

### 3.13 `institutional_import_logs` (Class C - Tenant Isolated)
- `id` (VARCHAR(36), PK): UUID.
- `tenant_id` (VARCHAR(36), NOT NULL): Isolated tenant identifier.
- `organization_id` (VARCHAR(36), FK `organizations.id`, NOT NULL).
- `uploader_id` (VARCHAR(36), FK `users.id`, NOT NULL).
- `filename` (VARCHAR(255), NOT NULL).
- `records_count` (INTEGER, NOT NULL, DEFAULT 0).
- `successful_count` (INTEGER, NOT NULL, DEFAULT 0).
- `errors_count` (INTEGER, NOT NULL, DEFAULT 0).
- `error_details` (JSONB, NOT NULL, DEFAULT '[]').
- `created_at` (TIMESTAMPTZ, NOT NULL, DEFAULT utc_now).

