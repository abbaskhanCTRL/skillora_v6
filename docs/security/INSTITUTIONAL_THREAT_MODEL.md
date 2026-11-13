# SKILLORA V6 — Institutional Threat Model & Security Architecture (Phase 7)

## 1. Overview & Trust Boundaries

The introduction of multi-tenant institutional workspaces expands SKILLORA's attack surface.
This threat model analyzes potential attack vectors, trust boundaries, and mitigation controls across the institutional ecosystem.

```mermaid
flowchart TD
    subgraph Browser ["Client Environment (Untrusted)"]
        CandidateBrowser["Candidate Browser"]
        StaffBrowser["Advisor / Admin Browser"]
    end

    subgraph Edge ["FastAPI Edge & Middlewares"]
        AuthMiddleware["JWT & Argon2id Authentication"]
        RBAC["Casbin & Institutional RBAC"]
        AuditInterceptor["Audit Logging Interceptor"]
    end

    subgraph Services ["Service Layer"]
        InstService["InstitutionService"]
        CurricService["CurriculumService"]
        AnalyticsService["InstitutionalAnalyticsService"]
    end

    subgraph Storage ["PostgreSQL 16 Multi-Tenant Database"]
        RLS["PostgreSQL Row Level Security (FORCE RLS)"]
        EncNotes["advisor_notes (AES-256 PgpEncryptedText)"]
        DualShares["institutional_data_shares (Dual-Tenant Policy)"]
        OrgTables["Class C Tables (tenant_id = app.current_tenant)"]
    end

    StaffBrowser -->|HTTPS Bearer Token| AuthMiddleware
    CandidateBrowser -->|HTTPS Bearer Token| AuthMiddleware
    AuthMiddleware --> RBAC
    RBAC --> AuditInterceptor
    AuditInterceptor --> Services
    Services -->|set_config('app.current_tenant', ...)| RLS
    RLS --> OrgTables
    RLS --> EncNotes
    RLS --> DualShares
```

---

## 2. Threat Vector Analysis (STRIDE Model)

### 2.1 Spoofing Identity
- **Threat**: An attacker attempts to forge an organization membership token or claim institutional roles they do not possess.
- **Mitigation**:
  - High-entropy HS256 JWT tokens with 15-minute expiration and secure HTTP-only refresh cookies.
  - Institutional membership is dynamically re-verified against `organization_memberships` table on every protected request.
  - Even if an attacker forges an org ID in a URL path, `get_org_context` queries the database for active membership matching `user.id` and raises `403 Forbidden` if unassociated.

### 2.2 Tampering with Data
- **Threat**: A compromised advisor attempts to modify a student's personal roadmap or alter a course syllabus mapping.
- **Mitigation**:
  - Adopting a roadmap template creates *new* personal `RoadmapItem` instances in the student's own tenant partition; it cannot overwrite or delete existing roadmap items.
  - Course mappings have strict state transitions (`pending_review` $\rightarrow$ `approved` / `rejected`) audited by reviewer ID.

### 2.3 Repudiation
- **Threat**: Staff member views sensitive student profile data and denies accessing it.
- **Mitigation**:
  - `AuditLog` captures every `advisor.view_student_profile` event with timestamp, actor user ID, candidate target ID, client IP address, and consented scopes.
  - Audit logs are append-only.

### 2.4 Information Disclosure (Cross-Tenant Data Leakage)
- **Threat**: Organization A attempts to query Organization B's departments, courses, cohorts, or advisor notes.
- **Mitigation**:
  - **Class C RLS**: 10 tables enforce `FORCE ROW LEVEL SECURITY`. All `SELECT`, `UPDATE`, and `DELETE` queries are constrained by `tenant_id = current_setting('app.current_tenant', true)`.
  - In cross-organization attack drills, querying another organization's departments or cohorts yields HTTP 403 or 0 rows.
  - Connection pool listener `_clear_tenant_guc_on_checkin` resets `app.current_tenant = ''` upon every connection return, preventing pool cross-contamination.

### 2.5 Information Disclosure (Statistical Re-identification)
- **Threat**: An observer with auxiliary knowledge inspects aggregate cohort skill analytics or placement stats to identify a specific student's outcome.
- **Mitigation**:
  - **Small-Cell Suppression ($< 5$)**: Frequency counts under 5 are completely suppressed.
  - **Minimum Cohort Size ($n \ge 10$)**: Distribution heatmaps require $\ge 10$ consented students.
  - **Placement Outcome Protection ($n \ge 30$)**: Outcome analytics require $\ge 30$ opted-in candidates.

### 2.6 Elevation of Privilege
- **Threat**: A faculty member attempts to invite new admins or delete an academic department.
- **Mitigation**:
  - `require_roles(["org_owner", "inst_admin"])` explicitly rejects unauthorized roles with HTTP 403 Forbidden.
  - RBAC checks are enforced at route entry before any database transaction begins.

