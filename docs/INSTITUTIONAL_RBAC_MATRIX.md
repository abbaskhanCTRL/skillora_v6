# SKILLORA V6 — Institutional Role-Based Access Control (RBAC) Matrix (Phase 7)

## 1. Overview

Institutional security in SKILLORA V6 relies on a two-tier access architecture:
1. **Platform-Level Roles**: Stored on `User.role` (`candidate`, `recruiter`, `admin`).
2. **Institutional Roles**: Scoped to specific organizations in `organization_memberships.role`.

A user can possess different institutional roles across distinct organizations while maintaining their individual candidate account.

---

## 2. Institutional Role Hierarchy & Permissions

| Permission / Action | Organization Owner (`org_owner`) | Institutional Admin (`inst_admin`) | Career Advisor (`career_advisor`) | Faculty Member (`faculty`) | Institutional Analyst (`inst_analyst`) | Placement Officer (`placement_officer`) | Unaffiliated Member / Candidate |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **Manage Organization Details** | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ |
| **Invite & Remove Staff Members** | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ |
| **Manage Academic Departments** | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ |
| **Manage Academic Programs** | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ |
| **Manage Cohorts & Enroll Students** | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ |
| **Bulk CSV Student Onboarding** | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ |
| **Manage Course Catalog** | ✅ | ✅ | ❌ | ✅ | ❌ | ❌ | ❌ |
| **Trigger Syllabus AI Skill Extraction** | ✅ | ✅ | ❌ | ✅ | ❌ | ❌ | ❌ |
| **Review & Approve Course Mappings** | ✅ | ✅ | ❌ | ✅ | ❌ | ❌ | ❌ |
| **View Consented Student Profiles** | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ |
| **Create & View Encrypted Advisor Notes** | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ |
| **Create Roadmap Templates** | ✅ | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ |
| **Adopt Roadmap Template (Personal)** | ✅* | ✅* | ✅* | ✅* | ✅* | ✅* | ✅ (Candidate) |
| **Run Curriculum-to-Market Gap Benchmark** | ✅ | ✅ | ❌ | ❌ | ✅ | ❌ | ❌ |
| **Inspect Cohort Competency Heatmap** | ✅ | ✅ | ✅ | ❌ | ✅ | ❌ | ❌ |
| **View Consented Placement Analytics ($n \ge 30$)** | ✅ | ✅ | ❌ | ❌ | ✅ | ✅ | ❌ |
| **Generate & Export CSV/JSON Reports** | ✅ | ✅ | ❌ | ❌ | ✅ | ❌ | ❌ |

*\*When acting in the personal candidate context.*

---

## 3. Enforcement Implementation

### 3.1 FastAPI Dependency Injection
Route access is guarded via `require_roles`:
```python
def require_roles(allowed_roles: List[str]):
    async def _checker(
        ctx: tuple[Organization, OrganizationMembership] = Depends(get_org_context),
    ) -> tuple[Organization, OrganizationMembership]:
        org, membership = ctx
        if membership.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{membership.role}' lacks permission for this institutional action."
            )
        return org, membership
    return _checker
```

### 3.2 Row Level Security (RLS) Backstop
Even if application logic were bypassed:
- PostgreSQL enforces `FORCE ROW LEVEL SECURITY` on all institutional tables.
- `app.current_tenant` isolates queries to the active organization's UUID tenant.
- Cross-tenant data exfiltration returns zero rows or triggers an immediate 403.

