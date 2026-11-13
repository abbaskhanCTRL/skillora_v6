import csv
import io
import secrets
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import select, and_, or_, func, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import compute_blind_index
from app.models.models import (
    Tenant,
    User,
    AuditLog,
    Organization,
    OrganizationMembership,
    InstitutionalDepartment,
    AcademicProgram,
    InstitutionalCohort,
    CohortMembership,
    InstitutionalDataShare,
    InstitutionalImportLog,
    generate_uuid,
    utc_now,
)


class InstitutionService:
    """Service managing institutional tenant architecture, RBAC, cohorts, CSV onboarding, and consent."""

    @staticmethod
    async def create_organization(
        db: AsyncSession,
        creator: User,
        name: str,
        organization_type: str = "university",
        country: Optional[str] = None,
        location: Optional[str] = None,
        website: Optional[str] = None,
        configuration: Optional[Dict[str, Any]] = None,
    ) -> Organization:
        """Create a new institution with dedicated tenant and assign creator as org_owner."""
        org_id = generate_uuid()
        tenant_id = generate_uuid()

        # 1. Create dedicated tenant
        tenant = Tenant(id=tenant_id, name=f"Org: {name}")
        db.add(tenant)
        await db.flush()

        # 2. Set tenant context temporarily to allow Class C insert
        await db.execute(select(func.set_config("app.current_tenant", tenant_id, True)))

        # 3. Create organization
        org = Organization(
            id=org_id,
            tenant_id=tenant_id,
            name=name,
            organization_type=organization_type,
            country=country,
            location=location,
            website=website,
            status="active",
            configuration=configuration or {},
        )
        db.add(org)
        await db.flush()

        # 4. Create owner membership
        membership = OrganizationMembership(
            id=generate_uuid(),
            tenant_id=tenant_id,
            organization_id=org_id,
            user_id=creator.id,
            assigned_role="org_owner",
            membership_status="active",
            joining_date=utc_now(),
        )
        db.add(membership)

        # 5. Audit log
        audit = AuditLog(
            id=generate_uuid(),
            tenant_id=tenant_id,
            user_id=creator.id,
            action="ORGANIZATION_CREATED",
            resource_type="organization",
            resource_id=org_id,
        )
        db.add(audit)
        await db.commit()
        return org

    @staticmethod
    async def get_organization(db: AsyncSession, org_id: str) -> Optional[Organization]:
        stmt = select(Organization).where(Organization.id == org_id)
        res = await db.execute(stmt)
        return res.scalars().first()

    @staticmethod
    async def list_user_organizations(db: AsyncSession, user_id: str) -> List[Dict[str, Any]]:
        """List all institutions where user holds an active or invited membership."""
        stmt = (
            select(Organization, OrganizationMembership)
            .join(OrganizationMembership, Organization.id == OrganizationMembership.organization_id)
            .where(
                OrganizationMembership.user_id == user_id,
                OrganizationMembership.membership_status.in_(["active", "invited"]),
            )
        )
        res = await db.execute(stmt)
        rows = res.all()
        result = []
        for org, mem in rows:
            result.append({
                "organization_id": org.id,
                "tenant_id": org.tenant_id,
                "name": org.name,
                "organization_type": org.organization_type,
                "country": org.country,
                "status": org.status,
                "assigned_role": mem.assigned_role,
                "membership_status": mem.membership_status,
                "membership_id": mem.id,
            })
        return result

    @staticmethod
    async def verify_institutional_role(
        db: AsyncSession,
        user_id: str,
        org_id: str,
        allowed_roles: List[str],
    ) -> Optional[OrganizationMembership]:
        """Verify user holds an active membership with one of the allowed roles in the organization."""
        stmt = select(OrganizationMembership).where(
            OrganizationMembership.user_id == user_id,
            OrganizationMembership.organization_id == org_id,
            OrganizationMembership.membership_status == "active",
            OrganizationMembership.assigned_role.in_(allowed_roles),
        )
        res = await db.execute(stmt)
        return res.scalars().first()

    @staticmethod
    async def invite_member(
        db: AsyncSession,
        org: Organization,
        inviter_id: str,
        email: str,
        assigned_role: str,
    ) -> OrganizationMembership:
        """Invite a user to the organization by email."""
        token = secrets.token_urlsafe(32)
        email_clean = email.strip().lower()

        # Check if already a member with this email or user
        b_idx = compute_blind_index(email_clean)
        user_stmt = text("SELECT id FROM lookup_user_for_auth(:bidx)")
        user_res = await db.execute(user_stmt, {"bidx": b_idx})
        user_row = user_res.first()
        matched_user_id = user_row[0] if user_row else None

        existing_stmt = select(OrganizationMembership).where(
            OrganizationMembership.organization_id == org.id,
            or_(
                OrganizationMembership.invitation_email == email_clean,
                and_(OrganizationMembership.user_id == matched_user_id) if matched_user_id else False,
            ),
        )
        existing_res = await db.execute(existing_stmt)
        existing = existing_res.scalars().first()
        if existing and existing.membership_status == "active":
            raise ValueError(f"User {email} is already an active member of this organization.")

        mem_id = existing.id if existing else generate_uuid()
        if existing:
            existing.assigned_role = assigned_role
            existing.membership_status = "invited"
            existing.invitation_token = token
            existing.invitation_date = utc_now()
            if matched_user_id:
                existing.user_id = matched_user_id
            mem = existing
        else:
            mem = OrganizationMembership(
                id=mem_id,
                tenant_id=org.tenant_id,
                organization_id=org.id,
                user_id=matched_user_id,
                assigned_role=assigned_role,
                membership_status="invited",
                invitation_token=token,
                invitation_email=email_clean,
                invitation_date=utc_now(),
            )
            db.add(mem)

        audit = AuditLog(
            id=generate_uuid(),
            tenant_id=org.tenant_id,
            user_id=inviter_id,
            action="MEMBER_INVITED",
            resource_type="organization_membership",
            resource_id=mem_id,
        )
        db.add(audit)
        await db.commit()
        return mem

    @staticmethod
    async def accept_invitation(db: AsyncSession, user: User, token: str) -> OrganizationMembership:
        """User accepts an institutional invitation."""
        stmt = select(OrganizationMembership).where(
            OrganizationMembership.invitation_token == token,
            OrganizationMembership.membership_status == "invited",
        )
        res = await db.execute(stmt)
        mem = res.scalars().first()
        if not mem:
            raise ValueError("Invalid or expired invitation token.")

        mem.user_id = user.id
        mem.membership_status = "active"
        mem.joining_date = utc_now()
        mem.invitation_token = None

        audit = AuditLog(
            id=generate_uuid(),
            tenant_id=user.tenant_id,
            user_id=user.id,
            action="INVITATION_ACCEPTED",
            resource_type="organization_membership",
            resource_id=mem.id,
        )
        db.add(audit)
        await db.commit()
        return mem

    @staticmethod
    async def revoke_membership(
        db: AsyncSession,
        org: Organization,
        revoker_id: str,
        membership_id: str,
    ) -> OrganizationMembership:
        """Revoke a member's institutional access."""
        stmt = select(OrganizationMembership).where(
            OrganizationMembership.id == membership_id,
            OrganizationMembership.organization_id == org.id,
        )
        res = await db.execute(stmt)
        mem = res.scalars().first()
        if not mem:
            raise ValueError("Membership record not found.")

        if mem.assigned_role == "org_owner":
            # Check if another owner exists
            owner_count_stmt = select(func.count(OrganizationMembership.id)).where(
                OrganizationMembership.organization_id == org.id,
                OrganizationMembership.assigned_role == "org_owner",
                OrganizationMembership.membership_status == "active",
                OrganizationMembership.id != membership_id,
            )
            count_res = await db.execute(owner_count_stmt)
            if (count_res.scalar() or 0) == 0:
                raise ValueError("Cannot revoke the sole organization owner.")

        mem.membership_status = "revoked"

        # Also revoke any cohort memberships
        if mem.user_id and mem.user_id != "pending_user":
            cohort_mem_stmt = select(CohortMembership).where(
                CohortMembership.user_id == mem.user_id,
                CohortMembership.tenant_id == org.tenant_id,
            )
            cm_res = await db.execute(cohort_mem_stmt)
            for cm in cm_res.scalars().all():
                cm.status = "removed"

        audit = AuditLog(
            id=generate_uuid(),
            tenant_id=org.tenant_id,
            user_id=revoker_id,
            action="MEMBERSHIP_REVOKED",
            resource_type="organization_membership",
            resource_id=mem.id,
        )
        db.add(audit)
        await db.commit()
        return mem

    @staticmethod
    async def list_memberships(
        db: AsyncSession,
        org_id: str,
        role_filter: Optional[str] = None,
        status_filter: Optional[str] = None,
    ) -> List[OrganizationMembership]:
        stmt = select(OrganizationMembership).where(OrganizationMembership.organization_id == org_id)
        if role_filter:
            stmt = stmt.where(OrganizationMembership.assigned_role == role_filter)
        if status_filter:
            stmt = stmt.where(OrganizationMembership.membership_status == status_filter)
        res = await db.execute(stmt)
        return list(res.scalars().all())

    # ==========================
    # Departments & Programs
    # ==========================

    @staticmethod
    async def create_department(
        db: AsyncSession,
        org: Organization,
        name: str,
        description: Optional[str] = None,
    ) -> InstitutionalDepartment:
        dept = InstitutionalDepartment(
            id=generate_uuid(),
            tenant_id=org.tenant_id,
            organization_id=org.id,
            name=name,
            description=description,
            status="active",
        )
        db.add(dept)
        await db.commit()
        return dept

    @staticmethod
    async def list_departments(db: AsyncSession, org_id: str) -> List[InstitutionalDepartment]:
        stmt = select(InstitutionalDepartment).where(
            InstitutionalDepartment.organization_id == org_id,
            InstitutionalDepartment.status == "active",
        )
        res = await db.execute(stmt)
        return list(res.scalars().all())

    @staticmethod
    async def create_program(
        db: AsyncSession,
        org: Organization,
        name: str,
        qualification_type: str = "bachelors",
        department_id: Optional[str] = None,
        duration_months: int = 36,
        description: Optional[str] = None,
        curriculum_version: str = "1.0",
    ) -> AcademicProgram:
        prog = AcademicProgram(
            id=generate_uuid(),
            tenant_id=org.tenant_id,
            organization_id=org.id,
            department_id=department_id,
            name=name,
            qualification_type=qualification_type,
            duration_months=duration_months,
            description=description,
            curriculum_version=curriculum_version,
        )
        db.add(prog)
        await db.commit()
        return prog

    @staticmethod
    async def list_programs(
        db: AsyncSession,
        org_id: str,
        department_id: Optional[str] = None,
    ) -> List[AcademicProgram]:
        stmt = select(AcademicProgram).where(AcademicProgram.organization_id == org_id)
        if department_id:
            stmt = stmt.where(AcademicProgram.department_id == department_id)
        res = await db.execute(stmt)
        return list(res.scalars().all())

    # ==========================
    # Cohorts & Student Management
    # ==========================

    @staticmethod
    async def create_cohort(
        db: AsyncSession,
        org: Organization,
        name: str,
        enrollment_year: int,
        department_id: Optional[str] = None,
        program_id: Optional[str] = None,
        graduation_year: Optional[int] = None,
        academic_term: Optional[str] = None,
        description: Optional[str] = None,
    ) -> InstitutionalCohort:
        cohort = InstitutionalCohort(
            id=generate_uuid(),
            tenant_id=org.tenant_id,
            organization_id=org.id,
            department_id=department_id,
            program_id=program_id,
            name=name,
            enrollment_year=enrollment_year,
            graduation_year=graduation_year or (enrollment_year + 4),
            academic_term=academic_term,
            description=description,
            status="active",
        )
        db.add(cohort)
        await db.commit()
        return cohort

    @staticmethod
    async def list_cohorts(
        db: AsyncSession,
        org_id: str,
        program_id: Optional[str] = None,
    ) -> List[InstitutionalCohort]:
        stmt = select(InstitutionalCohort).where(
            InstitutionalCohort.organization_id == org_id,
            InstitutionalCohort.status == "active",
        )
        if program_id:
            stmt = stmt.where(InstitutionalCohort.program_id == program_id)
        res = await db.execute(stmt)
        return list(res.scalars().all())

    @staticmethod
    async def add_student_to_cohort(
        db: AsyncSession,
        org: Organization,
        cohort_id: str,
        user_id: str,
        student_identifier: Optional[str] = None,
    ) -> CohortMembership:
        # Check cohort exists
        c_stmt = select(InstitutionalCohort).where(
            InstitutionalCohort.id == cohort_id,
            InstitutionalCohort.organization_id == org.id,
        )
        c_res = await db.execute(c_stmt)
        cohort = c_res.scalars().first()
        if not cohort:
            raise ValueError("Cohort not found in this organization.")

        # Check existing membership
        existing_stmt = select(CohortMembership).where(
            CohortMembership.cohort_id == cohort_id,
            CohortMembership.user_id == user_id,
        )
        existing_res = await db.execute(existing_stmt)
        existing = existing_res.scalars().first()
        if existing:
            if existing.status == "active":
                return existing
            existing.status = "active"
            await db.commit()
            return existing

        cm = CohortMembership(
            id=generate_uuid(),
            tenant_id=org.tenant_id,
            cohort_id=cohort_id,
            user_id=user_id,
            status="active",
        )
        db.add(cm)
        await db.commit()
        return cm

    @staticmethod
    async def list_cohort_students(
        db: AsyncSession,
        org_id: str,
        cohort_id: str,
    ) -> List[Dict[str, Any]]:
        """List students in cohort along with their data-sharing status."""
        stmt = (
            select(CohortMembership, User, InstitutionalDataShare)
            .join(User, CohortMembership.user_id == User.id)
            .outerjoin(
                InstitutionalDataShare,
                and_(
                    InstitutionalDataShare.candidate_id == User.id,
                    InstitutionalDataShare.organization_id == org_id,
                    InstitutionalDataShare.status == "active",
                ),
            )
            .where(
                CohortMembership.cohort_id == cohort_id,
                CohortMembership.status == "active",
            )
        )
        res = await db.execute(stmt)
        rows = res.all()
        result = []
        for cm, usr, share in rows:
            result.append({
                "cohort_membership_id": cm.id,
                "user_id": usr.id,
                "created_at": cm.created_at,
                "has_active_share": share is not None,
                "share_id": share.id if share else None,
                "shared_categories": share.shared_resource_categories if share else [],
                "permission_scope": share.permission_scope if share else None,
            })
        return result

    # ==========================
    # CSV Student Onboarding
    # ==========================

    @staticmethod
    async def import_students_csv(
        db: AsyncSession,
        org: Organization,
        uploader: User,
        csv_text: str,
        filename: str = "students.csv",
        cohort_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Import students from CSV (columns: email, full_name, student_id). Validates format and creates invitations."""
        reader = csv.DictReader(io.StringIO(csv_text))
        total = 0
        accepted = 0
        rejected = 0
        errors = []
        invitations = []

        fieldnames = [f.strip().lower() for f in (reader.fieldnames or [])]
        if "email" not in fieldnames:
            raise ValueError("CSV must include an 'email' column.")

        for row_idx, row in enumerate(reader, start=2):
            total += 1
            raw_email = row.get("email", "").strip()
            if not raw_email or "@" not in raw_email or "." not in raw_email:
                rejected += 1
                errors.append({"row": row_idx, "error": "Invalid email format", "data": row})
                continue

            try:
                mem = await InstitutionService.invite_member(
                    db,
                    org=org,
                    inviter_id=uploader.id,
                    email=raw_email,
                    assigned_role="student",
                )
                accepted += 1
                invitations.append({
                    "email": raw_email,
                    "membership_id": mem.id,
                    "invitation_token": mem.invitation_token,
                })
            except Exception as e:
                rejected += 1
                errors.append({"row": row_idx, "error": str(e), "data": row})

        # Record import log (re-arm tenant in case loop commits checked in connection)
        await db.execute(select(func.set_config("app.current_tenant", org.tenant_id, False)))
        log = InstitutionalImportLog(
            id=generate_uuid(),
            tenant_id=org.tenant_id,
            organization_id=org.id,
            uploader_id=uploader.id,
            import_type="student_enrollment_csv",
            filename=filename,
            total_rows=total,
            accepted_count=accepted,
            rejected_count=rejected,
            error_details=errors[:50],  # cap details
        )
        db.add(log)
        await db.commit()

        return {
            "total_rows": total,
            "processed_count": total,
            "accepted_count": accepted,
            "success_count": accepted,
            "rejected_count": rejected,
            "invitations": invitations,
            "errors": errors,
            "import_log_id": log.id,
        }

    # ==========================
    # Candidate Consent & Sharing
    # ==========================

    @staticmethod
    async def grant_institutional_share(
        db: AsyncSession,
        candidate: User,
        org_id: str,
        authorized_roles: Optional[List[str]] = None,
        categories: Optional[List[str]] = None,
        permission_scope: str = "view",
        expires_at: Optional[datetime] = None,
    ) -> InstitutionalDataShare:
        """Candidate explicitly grants consent to share selected career data with an institution."""
        org_stmt = select(Organization).where(Organization.id == org_id)
        org_res = await db.execute(org_stmt)
        org = org_res.scalars().first()
        if not org:
            raise ValueError("Target institution not found.")

        # Default categories if unspecified
        allowed_cats = ["profile", "skills", "evidence_summary", "passport", "assessments", "roadmaps", "analyses"]
        selected_cats = categories or allowed_cats
        # Explicit guard: ensure private copilot chats and application notes are NEVER shared
        sanitized_cats = [c for c in selected_cats if c in allowed_cats]

        # Check existing share
        existing_stmt = select(InstitutionalDataShare).where(
            InstitutionalDataShare.candidate_id == candidate.id,
            InstitutionalDataShare.organization_id == org.id,
            InstitutionalDataShare.status == "active",
        )
        existing_res = await db.execute(existing_stmt)
        existing = existing_res.scalars().first()
        if existing:
            existing.authorized_roles = authorized_roles or ["career_advisor", "inst_admin"]
            existing.shared_resource_categories = sanitized_cats
            existing.permission_scope = permission_scope
            existing.expires_at = expires_at
            share = existing
        else:
            share = InstitutionalDataShare(
                id=generate_uuid(),
                tenant_id=candidate.tenant_id,
                candidate_id=candidate.id,
                organization_id=org.id,
                organization_tenant_id=org.tenant_id,
                authorized_roles=authorized_roles or ["career_advisor", "inst_admin"],
                shared_resource_categories=sanitized_cats,
                permission_scope=permission_scope,
                status="active",
                expires_at=expires_at,
            )
            db.add(share)

        audit = AuditLog(
            id=generate_uuid(),
            tenant_id=candidate.tenant_id,
            user_id=candidate.id,
            action="INSTITUTIONAL_SHARE_GRANTED",
            resource_type="institutional_data_share",
            resource_id=share.id,
        )
        db.add(audit)
        await db.commit()
        return share

    @staticmethod
    async def list_candidate_institutional_shares(
        db: AsyncSession,
        candidate_id: str,
    ) -> List[Dict[str, Any]]:
        """List all institutional data shares created by the candidate."""
        stmt = (
            select(InstitutionalDataShare, Organization)
            .join(Organization, InstitutionalDataShare.organization_id == Organization.id)
            .where(InstitutionalDataShare.candidate_id == candidate_id)
        )
        res = await db.execute(stmt)
        rows = res.all()
        result = []
        for share, org in rows:
            result.append({
                "share_id": share.id,
                "organization_id": org.id,
                "organization_name": org.name,
                "status": share.status,
                "authorized_roles": share.authorized_roles,
                "shared_categories": share.shared_resource_categories,
                "permission_scope": share.permission_scope,
                "created_at": share.created_at,
                "expires_at": share.expires_at,
                "revocation_date": share.revocation_date,
            })
        return result

    @staticmethod
    async def revoke_institutional_share(
        db: AsyncSession,
        candidate_id: str,
        share_id: str,
        reason: Optional[str] = "candidate_revocation",
    ) -> InstitutionalDataShare:
        """Candidate revokes an institutional data share."""
        stmt = select(InstitutionalDataShare).where(
            InstitutionalDataShare.id == share_id,
            InstitutionalDataShare.candidate_id == candidate_id,
        )
        res = await db.execute(stmt)
        share = res.scalars().first()
        if not share:
            raise ValueError("Share record not found or not owned by candidate.")

        share.status = "revoked"
        share.revocation_date = utc_now()
        share.revocation_reason = reason

        audit = AuditLog(
            id=generate_uuid(),
            tenant_id=share.tenant_id,
            user_id=candidate_id,
            action="INSTITUTIONAL_SHARE_REVOKED",
            resource_type="institutional_data_share",
            resource_id=share.id,
        )
        db.add(audit)
        await db.commit()
        return share

    @staticmethod
    async def get_active_share(
        db: AsyncSession,
        org_id: str,
        candidate_id: str,
        required_role: str,
    ) -> Optional[InstitutionalDataShare]:
        """Verify an active, non-expired share exists permitting the specified role."""
        now = utc_now()
        stmt = select(InstitutionalDataShare).where(
            InstitutionalDataShare.organization_id == org_id,
            InstitutionalDataShare.candidate_id == candidate_id,
            InstitutionalDataShare.status == "active",
            or_(InstitutionalDataShare.expires_at.is_(None), InstitutionalDataShare.expires_at > now),
        )
        res = await db.execute(stmt)
        share = res.scalars().first()
        if not share:
            return None
        if required_role not in (share.authorized_roles or []):
            return None
        return share
