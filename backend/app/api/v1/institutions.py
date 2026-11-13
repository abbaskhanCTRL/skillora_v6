import csv
import io
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, Form, status
from fastapi.responses import PlainTextResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.models import User, Organization, OrganizationMembership
from app.services.institution_service import InstitutionService
from app.services.curriculum_service import CurriculumService
from app.services.institutional_analytics_service import InstitutionalAnalyticsService


router = APIRouter(prefix="/institutions", tags=["Institutions"])


# ==========================================
# Pydantic Schemas
# ==========================================

class CreateOrgRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    organization_type: str = Field("university", pattern="^(university|college|bootcamp|training_center|institution)$")
    country: Optional[str] = None
    location: Optional[str] = None
    website: Optional[str] = None
    configuration: Optional[Dict[str, Any]] = None


class InviteMemberRequest(BaseModel):
    email: str
    assigned_role: Optional[str] = None
    role: Optional[str] = None


class AcceptInviteRequest(BaseModel):
    invitation_token: Optional[str] = None
    token: Optional[str] = None


class DepartmentCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    code: Optional[str] = None
    description: Optional[str] = None


class ProgramCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    code: Optional[str] = None
    degree_level: Optional[str] = None
    qualification_type: str = Field("bachelors", max_length=50)
    department_id: Optional[str] = None
    duration_months: int = Field(36, ge=1, le=120)
    description: Optional[str] = None
    curriculum_version: str = "1.0"


class CohortCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    enrollment_year: Optional[int] = None
    department_id: Optional[str] = None
    program_id: Optional[str] = None
    graduation_year: Optional[int] = None
    academic_term: Optional[str] = None
    description: Optional[str] = None


class CohortStudentAddRequest(BaseModel):
    user_id: Optional[str] = None
    student_user_id: Optional[str] = None
    student_identifier: Optional[str] = None


class CourseCreateRequest(BaseModel):
    course_code: str = Field(..., min_length=1, max_length=30)
    course_name: str = Field(..., min_length=2, max_length=150)
    description: Optional[str] = None
    academic_term: Optional[str] = None
    learning_outcomes: Optional[List[str]] = None
    credits: float = Field(3.0, ge=0.5, le=30.0)


class ExtractSkillsRequest(BaseModel):
    syllabus_text: Optional[str] = None


class ReviewMappingRequest(BaseModel):
    review_status: str = Field(..., pattern="^(approved|rejected)$")


class ManualMappingRequest(BaseModel):
    canonical_skill_id: str
    mapping_category: str = Field("primary", pattern="^(primary|secondary|foundational)$")
    snippet: Optional[str] = None
    notes: Optional[str] = None


class MarketGapAnalysisRequest(BaseModel):
    target_role: Optional[str] = None
    target_industry: Optional[str] = None
    location: Optional[str] = None
    min_jobs_sample: Optional[int] = None


class InstitutionalShareRequest(BaseModel):
    organization_id: str
    authorized_roles: Optional[List[str]] = Field(default_factory=lambda: ["career_advisor", "inst_admin"])
    shared_categories: Optional[List[str]] = None
    share_scopes: Optional[List[str]] = None
    permission_scope: str = Field("view", pattern="^(view|advisory)$")
    expires_at: Optional[datetime] = None
    expires_days: Optional[int] = None


class RevokeShareRequest(BaseModel):
    reason: Optional[str] = "candidate_revocation"


class AdvisorNoteCreateRequest(BaseModel):
    note_text: str = Field(..., min_length=1, max_length=5000)
    note_type: Optional[str] = "guidance"
    action_items: Optional[List[str]] = None
    tags: Optional[List[str]] = None
    is_shared_with_student: bool = False


class RoadmapTemplateCreateRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=150)
    target_role: str = Field(..., min_length=2, max_length=100)
    skill_clusters: Optional[List[str]] = None
    target_skill_clusters: Optional[List[str]] = None
    description: Optional[str] = None
    milestone_weeks: Optional[int] = None
    is_published: Optional[bool] = True
    program_id: Optional[str] = None
    learning_activities: Optional[List[Dict[str, Any]]] = None
    milestones: Optional[List[Dict[str, Any]]] = None


# ==========================================
# Auth & Context Helper Dependency
# ==========================================

async def get_org_context(
    org_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> tuple[Organization, OrganizationMembership]:
    """Verify user is an active member of the organization and arm app.current_tenant."""
    stmt = (
        select(Organization, OrganizationMembership)
        .join(OrganizationMembership, Organization.id == OrganizationMembership.organization_id)
        .where(
            Organization.id == org_id,
            OrganizationMembership.user_id == user.id,
            OrganizationMembership.membership_status == "active",
        )
    )
    res = await db.execute(stmt)
    row = res.first()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: You are not an active member of this organization.",
        )
    org, mem = row
    # Arm tenant GUC for RLS (session-scoped for this connection across commits)
    await db.execute(select(func.set_config("app.current_tenant", org.tenant_id, False)))
    return org, mem


def require_roles(allowed_roles: List[str]):
    async def role_checker(
        ctx: tuple[Organization, OrganizationMembership] = Depends(get_org_context),
    ) -> tuple[Organization, OrganizationMembership]:
        org, mem = ctx
        if mem.assigned_role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission denied: Requires role in {allowed_roles}. Your role: {mem.assigned_role}",
            )
        return org, mem
    return role_checker


# ==========================================
# 1. Organization Lifecycle & Memberships
# ==========================================

@router.post("/create", status_code=status.HTTP_201_CREATED)
async def create_organization(
    req: CreateOrgRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Create a new institution and assign creator as org_owner."""
    org = await InstitutionService.create_organization(
        db,
        creator=user,
        name=req.name,
        organization_type=req.organization_type,
        country=req.country,
        location=req.location,
        website=req.website,
        configuration=req.configuration,
    )
    return {
        "status": "success",
        "data": {
            "id": org.id,
            "organization_id": org.id,
            "tenant_id": org.tenant_id,
            "name": org.name,
            "org_type": org.organization_type,
            "organization_type": org.organization_type,
            "status": org.status,
            "created_at": org.created_at,
        },
    }


@router.get("/me")
async def list_my_organizations(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """List organizations the authenticated user belongs to."""
    orgs = await InstitutionService.list_user_organizations(db, user.id)
    return {"status": "success", "data": orgs}


@router.get("/{org_id}")
async def get_organization(
    ctx: tuple[Organization, OrganizationMembership] = Depends(get_org_context),
):
    org, mem = ctx
    return {
        "status": "success",
        "data": {
            "organization_id": org.id,
            "name": org.name,
            "org_type": org.organization_type,
            "organization_type": org.organization_type,
            "country": org.country,
            "location": org.location,
            "website": org.website,
            "status": org.status,
            "my_role": mem.assigned_role,
            "created_at": org.created_at,
        },
    }


@router.get("/{org_id}/memberships")
async def list_memberships(
    role: Optional[str] = None,
    mem_status: Optional[str] = None,
    ctx: tuple[Organization, OrganizationMembership] = Depends(require_roles(["org_owner", "inst_admin", "career_advisor", "inst_analyst"])),
    db: AsyncSession = Depends(get_db),
):
    org, _ = ctx
    mems = await InstitutionService.list_memberships(db, org.id, role_filter=role, status_filter=mem_status)
    return {
        "status": "success",
        "data": [
            {
                "id": m.id,
                "membership_id": m.id,
                "user_id": m.user_id,
                "role": m.assigned_role,
                "assigned_role": m.assigned_role,
                "status": m.membership_status,
                "membership_status": m.membership_status,
                "invitation_email": m.invitation_email,
                "invitation_date": m.invitation_date,
                "joining_date": m.joining_date,
            }
            for m in mems
        ],
    }


@router.post("/{org_id}/memberships/invite")
async def invite_member(
    req: InviteMemberRequest,
    ctx: tuple[Organization, OrganizationMembership] = Depends(require_roles(["org_owner", "inst_admin"])),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    org, _ = ctx
    role_val = req.role or req.assigned_role or "student"
    try:
        mem = await InstitutionService.invite_member(
            db, org=org, inviter_id=user.id, email=req.email, assigned_role=role_val
        )
        return {
            "status": "success",
            "data": {
                "id": mem.id,
                "membership_id": mem.id,
                "email": mem.invitation_email,
                "role": mem.assigned_role,
                "assigned_role": mem.assigned_role,
                "invitation_token": mem.invitation_token,
                "status": mem.membership_status,
                "membership_status": mem.membership_status,
            },
        }
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/invitations/accept")
async def accept_invitation(
    req: AcceptInviteRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        token_val = req.invitation_token or req.token
        if not token_val:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Token is required.")
        mem = await InstitutionService.accept_invitation(db, user=user, token=token_val)
        return {
            "status": "success",
            "message": "Invitation accepted successfully.",
            "data": {
                "id": mem.id,
                "membership_id": mem.id,
                "organization_id": mem.organization_id,
                "user_id": mem.user_id,
                "role": mem.assigned_role,
                "assigned_role": mem.assigned_role,
                "status": mem.membership_status,
                "membership_status": mem.membership_status,
            },
        }
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/{org_id}/memberships/{mem_id}/revoke")
async def revoke_membership(
    mem_id: str,
    ctx: tuple[Organization, OrganizationMembership] = Depends(require_roles(["org_owner", "inst_admin"])),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    org, _ = ctx
    try:
        mem = await InstitutionService.revoke_membership(db, org=org, revoker_id=user.id, membership_id=mem_id)
        return {"status": "success", "message": "Membership revoked.", "data": {"id": mem.id, "membership_id": mem.id, "status": mem.membership_status}}
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# ==========================================
# 2. Departments & Academic Programs
# ==========================================

@router.post("/{org_id}/departments", status_code=status.HTTP_201_CREATED)
async def create_department(
    req: DepartmentCreateRequest,
    ctx: tuple[Organization, OrganizationMembership] = Depends(require_roles(["org_owner", "inst_admin"])),
    db: AsyncSession = Depends(get_db),
):
    org, _ = ctx
    dept = await InstitutionService.create_department(db, org=org, name=req.name, description=req.description)
    return {"status": "success", "data": {"id": dept.id, "department_id": dept.id, "name": dept.name}}


@router.get("/{org_id}/departments")
async def list_departments(
    ctx: tuple[Organization, OrganizationMembership] = Depends(get_org_context),
    db: AsyncSession = Depends(get_db),
):
    org, _ = ctx
    depts = await InstitutionService.list_departments(db, org.id)
    return {"status": "success", "data": [{"id": d.id, "name": d.name, "description": d.description} for d in depts]}


@router.post("/{org_id}/programs", status_code=status.HTTP_201_CREATED)
async def create_program(
    req: ProgramCreateRequest,
    ctx: tuple[Organization, OrganizationMembership] = Depends(require_roles(["org_owner", "inst_admin"])),
    db: AsyncSession = Depends(get_db),
):
    org, _ = ctx
    prog = await InstitutionService.create_program(
        db,
        org=org,
        name=req.name,
        qualification_type=req.qualification_type,
        department_id=req.department_id,
        duration_months=req.duration_months,
        description=req.description,
        curriculum_version=req.curriculum_version,
    )
    return {"status": "success", "data": {"id": prog.id, "program_id": prog.id, "name": prog.name, "qualification": prog.qualification_type}}


@router.get("/{org_id}/programs")
async def list_programs(
    department_id: Optional[str] = None,
    ctx: tuple[Organization, OrganizationMembership] = Depends(get_org_context),
    db: AsyncSession = Depends(get_db),
):
    org, _ = ctx
    progs = await InstitutionService.list_programs(db, org.id, department_id=department_id)
    return {
        "status": "success",
        "data": [
            {
                "id": p.id,
                "name": p.name,
                "qualification_type": p.qualification_type,
                "duration_months": p.duration_months,
                "curriculum_version": p.curriculum_version,
            }
            for p in progs
        ],
    }


# ==========================================
# 3. Cohorts & Student Management
# ==========================================

@router.post("/{org_id}/cohorts", status_code=status.HTTP_201_CREATED)
async def create_cohort(
    req: CohortCreateRequest,
    ctx: tuple[Organization, OrganizationMembership] = Depends(require_roles(["org_owner", "inst_admin"])),
    db: AsyncSession = Depends(get_db),
):
    org, _ = ctx
    enrollment_val = req.enrollment_year or req.graduation_year or 2026
    cohort = await InstitutionService.create_cohort(
        db,
        org=org,
        name=req.name,
        enrollment_year=enrollment_val,
        department_id=req.department_id,
        program_id=req.program_id,
        graduation_year=req.graduation_year,
        academic_term=req.academic_term,
        description=req.description,
    )
    return {"status": "success", "data": {"id": cohort.id, "cohort_id": cohort.id, "name": cohort.name, "enrollment_year": cohort.enrollment_year}}


@router.get("/{org_id}/cohorts")
async def list_cohorts(
    program_id: Optional[str] = None,
    ctx: tuple[Organization, OrganizationMembership] = Depends(get_org_context),
    db: AsyncSession = Depends(get_db),
):
    org, _ = ctx
    cohorts = await InstitutionService.list_cohorts(db, org.id, program_id=program_id)
    return {
        "status": "success",
        "data": [
            {
                "id": c.id,
                "name": c.name,
                "enrollment_year": c.enrollment_year,
                "graduation_year": c.graduation_year,
                "academic_term": c.academic_term,
                "program_id": c.program_id,
            }
            for c in cohorts
        ],
    }


@router.post("/{org_id}/cohorts/{cohort_id}/students")
async def add_student_to_cohort(
    cohort_id: str,
    req: CohortStudentAddRequest,
    ctx: tuple[Organization, OrganizationMembership] = Depends(require_roles(["org_owner", "inst_admin", "career_advisor"])),
    db: AsyncSession = Depends(get_db),
):
    org, _ = ctx
    target_user_id = req.user_id or req.student_user_id
    if not target_user_id:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="user_id is required.")
    try:
        cm = await InstitutionService.add_student_to_cohort(
            db, org=org, cohort_id=cohort_id, user_id=target_user_id, student_identifier=req.student_identifier
        )
        return {
            "status": "success",
            "data": {
                "id": cm.id,
                "cohort_membership_id": cm.id,
                "user_id": cm.user_id,
                "student_identifier": getattr(cm, "student_identifier", None) or req.student_identifier,
                "status": cm.status,
            },
        }
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/{org_id}/cohorts/{cohort_id}/students")
async def list_cohort_students(
    cohort_id: str,
    ctx: tuple[Organization, OrganizationMembership] = Depends(require_roles(["org_owner", "inst_admin", "career_advisor", "inst_analyst"])),
    db: AsyncSession = Depends(get_db),
):
    org, _ = ctx
    students = await InstitutionService.list_cohort_students(db, org.id, cohort_id)
    return {"status": "success", "data": students}


@router.post("/{org_id}/import/students-csv")
async def import_students_csv(
    file: UploadFile = File(...),
    cohort_id: Optional[str] = Form(None),
    ctx: tuple[Organization, OrganizationMembership] = Depends(require_roles(["org_owner", "inst_admin"])),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    org, _ = ctx
    content = await file.read()
    try:
        csv_text = content.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File must be valid UTF-8 CSV.")

    try:
        res = await InstitutionService.import_students_csv(
            db, org=org, uploader=user, csv_text=csv_text, filename=file.filename or "students.csv", cohort_id=cohort_id
        )
        return {"status": "success", "data": res}
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# ==========================================
# 4. Candidate Consent & Data Sharing
# ==========================================

@router.post("/shares", status_code=status.HTTP_201_CREATED)
async def grant_institutional_share(
    req: InstitutionalShareRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Candidate grants explicit consent to share selected data with an institution."""
    try:
        categories = req.shared_categories or req.share_scopes or ["profile", "skills", "evidence_summary", "passport", "assessments", "roadmaps", "analyses"]
        expires_at = req.expires_at
        if not expires_at and req.expires_days:
            expires_at = datetime.now(timezone.utc) + timedelta(days=req.expires_days)

        share = await InstitutionService.grant_institutional_share(
            db,
            candidate=user,
            org_id=req.organization_id,
            authorized_roles=req.authorized_roles,
            categories=categories,
            permission_scope=req.permission_scope,
            expires_at=expires_at,
        )
        return {
            "status": "success",
            "data": {
                "id": share.id,
                "share_id": share.id,
                "organization_id": share.organization_id,
                "status": share.status,
                "shared_categories": share.shared_resource_categories,
                "share_scopes": share.shared_resource_categories,
            },
        }
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/shares")
async def list_my_institutional_shares(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Candidate reviews active and historical institutional shares."""
    shares = await InstitutionService.list_candidate_institutional_shares(db, user.id)
    return {"status": "success", "data": shares}


@router.post("/shares/{share_id}/revoke")
async def revoke_institutional_share(
    share_id: str,
    req: Optional[RevokeShareRequest] = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    reason_val = req.reason if req and req.reason else "candidate_revocation"
    try:
        share = await InstitutionService.revoke_institutional_share(db, candidate_id=user.id, share_id=share_id, reason=reason_val)
        return {"status": "success", "message": "Share revoked successfully.", "data": {"id": share.id, "share_id": share.id, "status": share.status}}
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# ==========================================
# 5. Curriculum Intelligence
# ==========================================

@router.post("/{org_id}/programs/{program_id}/courses", status_code=status.HTTP_201_CREATED)
async def create_course(
    program_id: str,
    req: CourseCreateRequest,
    ctx: tuple[Organization, OrganizationMembership] = Depends(require_roles(["org_owner", "inst_admin"])),
    db: AsyncSession = Depends(get_db),
):
    org, _ = ctx
    course = await CurriculumService.create_course(
        db,
        org=org,
        program_id=program_id,
        course_code=req.course_code,
        course_name=req.course_name,
        description=req.description,
        academic_term=req.academic_term,
        learning_outcomes=req.learning_outcomes,
        credits=req.credits,
    )
    return {"status": "success", "data": {"id": course.id, "course_id": course.id, "course_code": course.course_code, "course_name": course.course_name}}


@router.get("/{org_id}/programs/{program_id}/courses")
async def list_courses(
    program_id: str,
    ctx: tuple[Organization, OrganizationMembership] = Depends(get_org_context),
    db: AsyncSession = Depends(get_db),
):
    courses = await CurriculumService.list_courses(db, program_id)
    return {
        "status": "success",
        "data": [
            {
                "id": c.id,
                "course_code": c.course_code,
                "course_name": c.course_name,
                "description": c.description,
                "academic_term": c.academic_term,
                "credits": c.credits,
            }
            for c in courses
        ],
    }


@router.post("/{org_id}/courses/{course_id}/extract-skills")
async def extract_course_skills(
    course_id: str,
    req: Optional[ExtractSkillsRequest] = None,
    ctx: tuple[Organization, OrganizationMembership] = Depends(require_roles(["org_owner", "inst_admin"])),
    db: AsyncSession = Depends(get_db),
):
    org, _ = ctx
    text_val = req.syllabus_text if req else None
    try:
        mappings = await CurriculumService.extract_and_suggest_skills(db, org=org, course_id=course_id, syllabus_text=text_val)
        return {
            "status": "success",
            "message": f"Generated {len(mappings)} AI skill suggestions for review.",
            "data": [
                {
                    "id": m.id,
                    "mapping_id": m.id,
                    "canonical_skill_id": m.canonical_skill_id,
                    "confidence": m.confidence_score,
                    "confidence_score": m.confidence_score,
                    "snippet": m.source_text_snippet,
                    "review_status": m.review_status,
                    "status": m.review_status,
                    "source_type": m.source_type,
                }
                for m in mappings
            ],
        }
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/{org_id}/courses/{course_id}/mappings/{mapping_id}/review")
async def review_course_mapping(
    course_id: str,
    mapping_id: str,
    req: ReviewMappingRequest,
    ctx: tuple[Organization, OrganizationMembership] = Depends(require_roles(["org_owner", "inst_admin"])),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        mapping = await CurriculumService.review_mapping(
            db, mapping_id=mapping_id, review_status=req.review_status, reviewer_id=user.id
        )
        return {"status": "success", "data": {"mapping_id": mapping.id, "review_status": mapping.review_status}}
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/{org_id}/courses/{course_id}/mappings/manual")
async def add_manual_mapping(
    course_id: str,
    req: ManualMappingRequest,
    ctx: tuple[Organization, OrganizationMembership] = Depends(require_roles(["org_owner", "inst_admin"])),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    org, _ = ctx
    try:
        mapping = await CurriculumService.add_manual_mapping(
            db,
            org=org,
            course_id=course_id,
            canonical_skill_id=req.canonical_skill_id,
            mapping_category=req.mapping_category,
            snippet=req.snippet,
            reviewer_id=user.id,
        )
        return {
            "status": "success",
            "data": {
                "id": mapping.id,
                "mapping_id": mapping.id,
                "canonical_skill_id": mapping.canonical_skill_id,
                "review_status": mapping.review_status,
                "source_type": mapping.source_type,
            },
        }
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/{org_id}/courses/{course_id}/mappings")
async def list_course_mappings(
    course_id: str,
    status_filter: Optional[str] = None,
    ctx: tuple[Organization, OrganizationMembership] = Depends(get_org_context),
    db: AsyncSession = Depends(get_db),
):
    mappings = await CurriculumService.list_course_mappings(db, course_id, status_filter)
    return {"status": "success", "data": mappings}


@router.get("/{org_id}/programs/{program_id}/coverage")
async def get_program_curriculum_coverage(
    program_id: str,
    ctx: tuple[Organization, OrganizationMembership] = Depends(get_org_context),
    db: AsyncSession = Depends(get_db),
):
    """Calculate explainable curriculum coverage from approved mappings."""
    coverage = await CurriculumService.calculate_curriculum_coverage(db, program_id)
    return {"status": "success", "data": coverage}


@router.post("/{org_id}/import/courses-csv")
async def import_courses_csv(
    program_id: str = Form(...),
    file: UploadFile = File(...),
    ctx: tuple[Organization, OrganizationMembership] = Depends(require_roles(["org_owner", "inst_admin"])),
    db: AsyncSession = Depends(get_db),
):
    org, _ = ctx
    content = await file.read()
    try:
        csv_text = content.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File must be valid UTF-8 CSV.")

    try:
        res = await CurriculumService.import_courses_csv(db, org=org, program_id=program_id, csv_text=csv_text)
        return {"status": "success", "data": res}
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# ==========================================
# 6. Curriculum-to-Market Gap Analyzer
# ==========================================

@router.post("/{org_id}/programs/{program_id}/market-gap")
async def analyze_curriculum_market_gap(
    program_id: str,
    req: MarketGapAnalysisRequest,
    ctx: tuple[Organization, OrganizationMembership] = Depends(require_roles(["org_owner", "inst_admin", "inst_analyst"])),
    db: AsyncSession = Depends(get_db),
):
    """Analyze gaps between approved curriculum and real job postings (Task F)."""
    role = req.target_role or req.target_industry
    gap_data = await CurriculumService.analyze_curriculum_market_gap(
        db, program_id=program_id, target_role=role, location=req.location
    )
    return {"status": "success", "data": gap_data}


# ==========================================
# 7. Cohort Skill Intelligence & Heatmap
# ==========================================

@router.get("/{org_id}/cohorts/{cohort_id}/skills/aggregate")
async def get_cohort_skill_analytics(
    cohort_id: str,
    ctx: tuple[Organization, OrganizationMembership] = Depends(require_roles(["org_owner", "inst_admin", "inst_analyst", "career_advisor"])),
    db: AsyncSession = Depends(get_db),
):
    org, _ = ctx
    data = await InstitutionalAnalyticsService.get_cohort_skill_analytics(db, org.id, cohort_id)
    return {"status": "success", "data": data}


@router.get("/{org_id}/cohorts/heatmap")
async def get_cohort_skill_heatmap(
    program_id: Optional[str] = None,
    ctx: tuple[Organization, OrganizationMembership] = Depends(require_roles(["org_owner", "inst_admin", "inst_analyst", "career_advisor"])),
    db: AsyncSession = Depends(get_db),
):
    org, _ = ctx
    data = await InstitutionalAnalyticsService.get_cohort_skill_heatmap(db, org.id, program_id)
    return {"status": "success", "data": data}


# ==========================================
# 8. Career Advisor Workspace
# ==========================================

@router.get("/{org_id}/advisor/students")
async def list_consented_students(
    ctx: tuple[Organization, OrganizationMembership] = Depends(require_roles(["career_advisor", "inst_admin", "org_owner"])),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    org, _ = ctx
    students = await InstitutionalAnalyticsService.list_consented_students_for_advisor(db, org.id, user.id)
    return {"status": "success", "data": students}


@router.get("/{org_id}/advisor/students/{student_id}/profile")
async def get_student_scoped_profile(
    student_id: str,
    ctx: tuple[Organization, OrganizationMembership] = Depends(require_roles(["career_advisor", "inst_admin", "org_owner"])),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    org, _ = ctx
    try:
        profile = await InstitutionalAnalyticsService.get_student_scoped_profile(db, org.id, user, student_id)
        return {"status": "success", "data": profile}
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))


@router.post("/{org_id}/advisor/students/{student_id}/notes")
async def add_advisor_note(
    student_id: str,
    req: AdvisorNoteCreateRequest,
    ctx: tuple[Organization, OrganizationMembership] = Depends(require_roles(["career_advisor", "inst_admin", "org_owner"])),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    org, _ = ctx
    try:
        note = await InstitutionalAnalyticsService.add_advisor_note(
            db, org=org, advisor=user, student_id=student_id, note_text=req.note_text, is_shared_with_student=req.is_shared_with_student
        )
        return {
            "status": "success",
            "data": {
                "id": note.id,
                "note_id": note.id,
                "candidate_id": note.candidate_id,
                "note_text": req.note_text,
                "is_shared_with_student": note.is_shared_with_student,
                "created_at": note.created_at,
            },
        }
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))


@router.get("/{org_id}/advisor/students/{student_id}/notes")
async def list_advisor_notes(
    student_id: str,
    ctx: tuple[Organization, OrganizationMembership] = Depends(get_org_context),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    org, mem = ctx
    is_student = (mem.assigned_role == "student" and user.id == student_id)
    notes = await InstitutionalAnalyticsService.list_advisor_notes(
        db, org.id, viewer=user, student_id=student_id, is_student_viewer=is_student
    )
    return {"status": "success", "data": notes}


# ==========================================
# 9. Institutional Roadmap Templates
# ==========================================

@router.post("/{org_id}/roadmaps/templates", status_code=status.HTTP_201_CREATED)
async def create_roadmap_template(
    req: RoadmapTemplateCreateRequest,
    ctx: tuple[Organization, OrganizationMembership] = Depends(require_roles(["org_owner", "inst_admin", "career_advisor"])),
    db: AsyncSession = Depends(get_db),
):
    org, _ = ctx
    clusters = req.skill_clusters or req.target_skill_clusters or []
    tpl = await InstitutionalAnalyticsService.create_roadmap_template(
        db,
        org=org,
        title=req.title,
        target_role=req.target_role,
        skill_clusters=clusters,
        program_id=req.program_id,
        learning_activities=req.learning_activities,
        milestones=req.milestones,
    )
    return {
        "status": "success",
        "data": {
            "id": tpl.id,
            "template_id": tpl.id,
            "title": tpl.title,
            "target_role": tpl.target_role,
            "skill_clusters": tpl.skill_clusters,
        },
    }


@router.get("/{org_id}/roadmaps/templates")
async def list_roadmap_templates(
    program_id: Optional[str] = None,
    ctx: tuple[Organization, OrganizationMembership] = Depends(get_org_context),
    db: AsyncSession = Depends(get_db),
):
    org, _ = ctx
    templates = await InstitutionalAnalyticsService.list_roadmap_templates(db, org.id, program_id)
    return {
        "status": "success",
        "data": [
            {
                "id": t.id,
                "title": t.title,
                "target_role": t.target_role,
                "skill_clusters": t.skill_clusters,
                "milestones": t.milestones,
            }
            for t in templates
        ],
    }


@router.post("/{org_id}/roadmaps/templates/{template_id}/adopt")
async def adopt_template(
    org_id: str,
    template_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Consenting student adopts and personalizes an institutional roadmap template."""
    try:
        plan = await InstitutionalAnalyticsService.adopt_template_for_student(
            db, student=user, template_id=template_id, org_id=org_id
        )
        return {"status": "success", "message": "Roadmap personalized successfully against your skill gaps.", "data": plan}
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# ==========================================
# 10. Placement & Outcome Analytics
# ==========================================

@router.get("/{org_id}/outcomes/analytics")
async def get_placement_analytics(
    program_id: Optional[str] = None,
    ctx: tuple[Organization, OrganizationMembership] = Depends(require_roles(["org_owner", "inst_admin", "inst_analyst"])),
    db: AsyncSession = Depends(get_db),
):
    org, _ = ctx
    analytics = await InstitutionalAnalyticsService.get_consented_placement_analytics(db, org.id, program_id)
    return {"status": "success", "data": analytics}


# ==========================================
# 11. Institutional Reports & Exports
# ==========================================

@router.get("/{org_id}/reports/{report_type}")
async def get_institutional_report(
    report_type: str,
    format: str = Query("json", pattern="^(json|csv)$"),
    program_id: Optional[str] = None,
    cohort_id: Optional[str] = None,
    target_role: Optional[str] = None,
    ctx: tuple[Organization, OrganizationMembership] = Depends(require_roles(["org_owner", "inst_admin", "inst_analyst"])),
    db: AsyncSession = Depends(get_db),
):
    org, _ = ctx
    try:
        bundle = await InstitutionalAnalyticsService.generate_report_bundle(
            db, org=org, report_type=report_type, program_id=program_id, cohort_id=cohort_id, target_role=target_role
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    if format == "csv":
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(["# SKILLORA INSTITUTIONAL REPORT EXPORT"])
        writer.writerow(["Institution", org.name])
        writer.writerow(["Report Type", report_type])
        writer.writerow(["Generated At", bundle["metadata"]["generated_at"]])
        writer.writerow([])
        writer.writerow(["Metric", "Value"])
        # Export high-level keys
        data = bundle.get("data", {})
        for k, v in data.items():
            if isinstance(v, (str, int, float, bool)):
                writer.writerow([k, str(v)])
        return Response(content=out.getvalue(), media_type="text/csv", headers={"Content-Disposition": f"attachment; filename=skillora_{report_type}.csv"})

    return {"status": "success", "data": bundle}
