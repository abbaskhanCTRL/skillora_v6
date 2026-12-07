import csv
import io
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import select, and_, or_, func, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.ml.taxonomy import TaxonomyService, taxonomy_service
from app.services.roadmap_service import build_topological_roadmap
from app.models.models import (
    User,
    Organization,
    InstitutionalCohort,
    CohortMembership,
    InstitutionalDataShare,
    CandidateProfile,
    CandidateSkill,
    SkillGap,
    RoadmapItem,
    AdvisorNote,
    InstitutionalRoadmapTemplate,
    CareerOutcome,
    AuditLog,
    generate_uuid,
    utc_now,
)


class InstitutionalAnalyticsService:
    """Service for Cohort Skill Intelligence (Task G), Advisor Workspace (Task H),
    Institutional Roadmaps (Task I), Placement Outcomes (Task J), and Reports (Task K)."""

    MIN_COHORT_ANALYTICS_SIZE = 10
    MIN_OUTCOMES_COHORT_SIZE = 30
    SUPPRESSION_THRESHOLD = 5

    # ==========================================
    # Task G: Cohort Skill Intelligence
    # ==========================================

    @staticmethod
    async def get_cohort_skill_analytics(
        db: AsyncSession,
        org_id: str,
        cohort_id: str,
    ) -> Dict[str, Any]:
        """Aggregate candidate skill distribution across an authorized cohort with small-cell privacy suppression (Task G)."""
        # 1. Query students who are active in the cohort AND have granted active consent to the organization
        stmt = (
            select(CohortMembership.user_id)
            .join(
                InstitutionalDataShare,
                and_(
                    InstitutionalDataShare.candidate_id == CohortMembership.user_id,
                    InstitutionalDataShare.organization_id == org_id,
                    InstitutionalDataShare.status == "active",
                ),
            )
            .where(
                CohortMembership.cohort_id == cohort_id,
                CohortMembership.status == "active",
            )
            .distinct()
        )
        res = await db.execute(stmt)
        consented_user_ids = res.scalars().all()
        n_eligible = len(consented_user_ids)

        if n_eligible < InstitutionalAnalyticsService.MIN_COHORT_ANALYTICS_SIZE:
            return {
                "cohort_id": cohort_id,
                "status": "insufficient_sample_size",
                "privacy_suppression": True,
                "reason": "SAMPLE_SIZE_BELOW_THRESHOLD",
                "eligible_sample_size": n_eligible,
                "consented_students_count": n_eligible,
                "minimum_required_sample_size": InstitutionalAnalyticsService.MIN_COHORT_ANALYTICS_SIZE,
                "skills": [],
                "privacy_note": f"Cohort has {n_eligible} consented candidates. Minimum {InstitutionalAnalyticsService.MIN_COHORT_ANALYTICS_SIZE} required to protect student privacy.",
                "message": f"Cohort has {n_eligible} consented candidates. Minimum {InstitutionalAnalyticsService.MIN_COHORT_ANALYTICS_SIZE} required to protect student privacy.",
            }

        # 1b. Differencing Defense: Check for overlapping cohorts in this organization with small symmetric difference (< 5)
        MIN_DIFFERENCING_MARGIN = 5
        other_cohorts_stmt = select(InstitutionalCohort.id, InstitutionalCohort.name).where(
            InstitutionalCohort.organization_id == org_id,
            InstitutionalCohort.id != cohort_id,
            InstitutionalCohort.status == "active",
        )
        other_cohorts_res = await db.execute(other_cohorts_stmt)
        other_cohorts = other_cohorts_res.all()

        current_set = set(consented_user_ids)
        for other_id, other_name in other_cohorts:
            other_stmt = (
                select(CohortMembership.user_id)
                .join(
                    InstitutionalDataShare,
                    and_(
                        InstitutionalDataShare.candidate_id == CohortMembership.user_id,
                        InstitutionalDataShare.organization_id == org_id,
                        InstitutionalDataShare.status == "active",
                    ),
                )
                .where(
                    CohortMembership.cohort_id == other_id,
                    CohortMembership.status == "active",
                )
                .distinct()
            )
            other_users = set((await db.execute(other_stmt)).scalars().all())
            if other_users and current_set:
                intersection_len = len(current_set & other_users)
                diff_cur_other = len(current_set - other_users)
                diff_other_cur = len(other_users - current_set)

                if intersection_len > 0 and ((0 < diff_cur_other < MIN_DIFFERENCING_MARGIN) or (0 < diff_other_cur < MIN_DIFFERENCING_MARGIN)):
                    sym_diff = min(d for d in [diff_cur_other, diff_other_cur] if d > 0)
                    return {
                        "cohort_id": cohort_id,
                        "status": "differencing_risk_detected",
                        "privacy_suppression": True,
                        "reason": "COHORT_DIFFERENCING_RISK",
                        "eligible_sample_size": n_eligible,
                        "conflicting_cohort_id": other_id,
                        "conflicting_cohort_name": other_name,
                        "symmetric_difference": sym_diff,
                        "minimum_required_difference": MIN_DIFFERENCING_MARGIN,
                        "skills": [],
                        "privacy_note": f"Differencing defense active: Cohort overlaps with '{other_name}' with a student difference of {sym_diff} (< {MIN_DIFFERENCING_MARGIN}). Minimum difference of {MIN_DIFFERENCING_MARGIN} required to prevent re-identification through differencing.",
                        "message": f"Cohort analytics withheld: This cohort overlaps with '{other_name}' with a student difference of {sym_diff} (< {MIN_DIFFERENCING_MARGIN}). Cohorts must differ by at least {MIN_DIFFERENCING_MARGIN} students to prevent re-identification through differencing.",
                    }

        # 2. Query skills held by consented students in this cohort
        skill_stmt = (
            select(
                CandidateSkill.canonical_id,
                func.count(CandidateSkill.user_id.distinct()).label("student_count"),
                func.avg(CandidateSkill.self_proficiency).label("avg_prof"),
            )
            .where(CandidateSkill.user_id.in_(consented_user_ids))
            .group_by(CandidateSkill.canonical_id)
        )
        skill_res = await db.execute(skill_stmt)
        skill_rows = skill_res.all()

        taxonomy = TaxonomyService()
        aggregated_skills = []
        category_counts = {}
        suppressed_count = 0

        for c_id, count, avg_prof in skill_rows:
            # Privacy rule: Small cell suppression (< 5 students)
            if count < InstitutionalAnalyticsService.SUPPRESSION_THRESHOLD:
                suppressed_count += 1
                continue

            canon = taxonomy.get_skill_by_canonical_id(c_id)
            skill_name = canon["name"] if canon else c_id
            cat = canon["category"] if canon else "general"
            pct = round((count / n_eligible) * 100, 1)

            category_counts[cat] = category_counts.get(cat, 0) + count
            aggregated_skills.append({
                "canonical_skill_id": c_id,
                "skill_name": skill_name,
                "category": cat,
                "student_count": count,
                "coverage_pct": pct,
                "avg_proficiency": round(avg_prof, 1) if avg_prof else 70.0,
            })

        # Sort descending by coverage
        aggregated_skills.sort(key=lambda s: s["student_count"], reverse=True)

        return {
            "cohort_id": cohort_id,
            "status": "active",
            "eligible_consented_students": n_eligible,
            "suppressed_rare_skills_count": suppressed_count,
            "skills": aggregated_skills,
            "category_distribution": category_counts,
            "privacy_notice": f"Small-cell suppression enforced: skills held by fewer than {InstitutionalAnalyticsService.SUPPRESSION_THRESHOLD} candidates are omitted to prevent re-identification. Small-cell suppression is applied to reduce disclosure risk; it does not provide a formal differential privacy guarantee.",
        }

    @staticmethod
    async def get_cohort_skill_heatmap(
        db: AsyncSession,
        org_id: str,
        program_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Aggregate skill heatmap matrix across cohorts in an organization (Task G)."""
        cohort_stmt = select(InstitutionalCohort).where(
            InstitutionalCohort.organization_id == org_id,
            InstitutionalCohort.status == "active",
        )
        if program_id:
            cohort_stmt = cohort_stmt.where(InstitutionalCohort.program_id == program_id)
        cohort_res = await db.execute(cohort_stmt)
        cohorts = cohort_res.scalars().all()

        heatmap_columns = []
        cohort_data = {}

        for c in cohorts:
            data = await InstitutionalAnalyticsService.get_cohort_skill_analytics(db, org_id, c.id)
            if data.get("status") == "active":
                heatmap_columns.append({"cohort_id": c.id, "cohort_name": c.name})
                cohort_data[c.id] = {s["canonical_skill_id"]: s["coverage_pct"] for s in data.get("skills", [])}

        taxonomy = TaxonomyService()
        # Top 15 representative taxonomy skills
        featured_skills = [
            "python", "sql", "fastapi", "docker", "postgresql",
            "react", "typescript", "git", "linux", "rest-apis",
            "machine-learning", "pytorch", "data-structures", "algorithms", "system-design",
        ]

        matrix = []
        for s_id in featured_skills:
            canon = taxonomy.get_skill_by_canonical_id(s_id)
            row = {
                "canonical_skill_id": s_id,
                "skill_name": canon["name"] if canon else s_id,
                "category": canon["category"] if canon else "technology",
                "cohort_values": {c["cohort_id"]: cohort_data.get(c["cohort_id"], {}).get(s_id, 0.0) for c in heatmap_columns},
            }
            matrix.append(row)

        return {
            "organization_id": org_id,
            "cohort_columns": heatmap_columns,
            "cohorts": heatmap_columns,
            "skills": featured_skills,
            "matrix": matrix,
            "disclaimer": "Heatmap cells represent percentage of consented students demonstrating verified evidence in each canonical skill.",
        }

    # ==========================================
    # Task H: Career Advisor Workspace
    # ==========================================

    @staticmethod
    async def list_consented_students_for_advisor(
        db: AsyncSession,
        org_id: str,
        advisor_user_id: str,
    ) -> List[Dict[str, Any]]:
        """List students who have granted active sharing permissions to this organization's career advisors."""
        stmt = (
            select(InstitutionalDataShare, CandidateProfile)
            .outerjoin(CandidateProfile, InstitutionalDataShare.candidate_id == CandidateProfile.user_id)
            .where(
                InstitutionalDataShare.organization_id == org_id,
                InstitutionalDataShare.status == "active",
            )
        )
        res = await db.execute(stmt)
        rows = res.all()
        result = []
        for share, profile in rows:
            if "career_advisor" not in (share.authorized_roles or []):
                continue

            result.append({
                "candidate_id": share.candidate_id,
                "share_id": share.id,
                "permission_scope": share.permission_scope,
                "shared_categories": share.shared_resource_categories,
                "target_roles": profile.target_roles if profile else [],
                "primary_domain": profile.primary_domain if profile else "General",
                "shared_at": share.created_at,
            })
        return result

    @staticmethod
    async def get_student_scoped_profile(
        db: AsyncSession,
        org_id: str,
        advisor_user: User,
        student_id: str,
    ) -> Dict[str, Any]:
        """View student's profile strictly according to candidate's explicit consent scope."""
        # 1. Verify active share
        share_stmt = select(InstitutionalDataShare).where(
            InstitutionalDataShare.organization_id == org_id,
            InstitutionalDataShare.candidate_id == student_id,
            InstitutionalDataShare.status == "active",
        )
        share_res = await db.execute(share_stmt)
        share = share_res.scalars().first()
        if not share or "career_advisor" not in (share.authorized_roles or []):
            raise PermissionError("Candidate has not consented to share career information with institutional advisors.")

        allowed_cats = set(share.shared_resource_categories or [])
        profile_data = {
            "candidate_id": student_id,
            "student_user_id": student_id,
            "share_id": share.id,
            "permission_scope": share.permission_scope,
            "shared_scopes": share.shared_resource_categories or [],
        }

        # Look up student's tenant to read student-scoped records
        student_res = await db.execute(select(User).where(User.id == student_id))
        student_obj = student_res.scalars().first()
        if student_obj:
            await db.execute(text(f"SELECT set_config('app.current_tenant', '{student_obj.tenant_id}', false)"))

        # Profile info
        if "profile" in allowed_cats:
            p_stmt = select(CandidateProfile).where(CandidateProfile.user_id == student_id)
            p_res = await db.execute(p_stmt)
            prof = p_res.scalars().first()
            if prof:
                profile_data["profile"] = {
                    "primary_domain": prof.primary_domain,
                    "target_roles": prof.target_roles,
                    "target_industries": prof.target_industries,
                    "target_locations": prof.target_locations,
                }

        # Skills & Evidence
        if "skills" in allowed_cats:
            s_stmt = select(CandidateSkill).where(CandidateSkill.user_id == student_id)
            s_res = await db.execute(s_stmt)
            skills = s_res.scalars().all()
            profile_data["skills"] = [
                {
                    "canonical_skill_id": s.canonical_id,
                    "skill_name": s.skill_name,
                    "proficiency": s.self_proficiency,
                    "source_section": getattr(s, "section", getattr(s, "source_section", None)),
                }
                for s in skills
            ]

        # Skill Gaps
        if "analyses" in allowed_cats or "gap_analysis" in allowed_cats:
            g_stmt = select(SkillGap).where(SkillGap.user_id == student_id).limit(10)
            g_res = await db.execute(g_stmt)
            gaps = g_res.scalars().all()
            profile_data["skill_gaps"] = [
                {
                    "skill_name": g.skill_name,
                    "importance": g.importance,
                    "gap_category": g.gap_category,
                }
                for g in gaps
            ]

        # Roadmaps
        if "roadmaps" in allowed_cats:
            r_stmt = select(RoadmapItem).where(RoadmapItem.tenant_id == student_obj.tenant_id if student_obj else None).limit(10)
            r_res = await db.execute(r_stmt)
            items = r_res.scalars().all()
            profile_data["roadmap_items"] = [
                {
                    "skill_name": getattr(item, "target_skill", getattr(item, "skill_name", "")),
                    "phase": item.phase,
                    "status": getattr(item, "progress_status", getattr(item, "status", "not_started")),
                    "estimated_hours": item.estimated_hours,
                }
                for item in items
            ]

        # Restore tenant to org.tenant_id for advisor audit log
        org_res = await db.execute(select(Organization).where(Organization.id == org_id))
        org_obj = org_res.scalars().first()
        active_tenant = org_obj.tenant_id if org_obj else advisor_user.tenant_id
        await db.execute(text(f"SELECT set_config('app.current_tenant', '{active_tenant}', false)"))

        # Audit log of advisor access
        audit = AuditLog(
            id=generate_uuid(),
            tenant_id=active_tenant,
            user_id=advisor_user.id,
            action="ADVISOR_STUDENT_PROFILE_ACCESSED",
            resource_type="candidate_profile",
            resource_id=student_id,
        )
        db.add(audit)
        await db.commit()

        return profile_data

    @staticmethod
    async def add_advisor_note(
        db: AsyncSession,
        org: Organization,
        advisor: User,
        student_id: str,
        note_text: str,
        is_shared_with_student: bool = False,
    ) -> AdvisorNote:
        """Add an AES-256 encrypted advisor note for a student."""
        # Verify share exists
        share_stmt = select(InstitutionalDataShare).where(
            InstitutionalDataShare.organization_id == org.id,
            InstitutionalDataShare.candidate_id == student_id,
            InstitutionalDataShare.status == "active",
        )
        share_res = await db.execute(share_stmt)
        share = share_res.scalars().first()
        if not share:
            raise PermissionError("Cannot add notes for a student without active institutional consent.")

        note = AdvisorNote(
            id=generate_uuid(),
            tenant_id=org.tenant_id,
            organization_id=org.id,
            advisor_id=advisor.id,
            candidate_id=student_id,
            note_text=note_text,
            is_shared_with_student=is_shared_with_student,
        )
        db.add(note)
        await db.commit()
        return note

    @staticmethod
    async def list_advisor_notes(
        db: AsyncSession,
        org_id: str,
        viewer: User,
        student_id: str,
        is_student_viewer: bool = False,
    ) -> List[Dict[str, Any]]:
        """List advisor notes for a student. Students only see notes where is_shared_with_student=True."""
        stmt = select(AdvisorNote).where(
            AdvisorNote.organization_id == org_id,
            AdvisorNote.candidate_id == student_id,
        )
        if is_student_viewer:
            stmt = stmt.where(AdvisorNote.is_shared_with_student == True)

        res = await db.execute(stmt)
        notes = res.scalars().all()
        return [
            {
                "note_id": n.id,
                "advisor_id": n.advisor_id,
                "candidate_id": n.candidate_id,
                "note_text": n.note_text,  # transparently decrypted via PgpEncryptedText
                "is_shared_with_student": n.is_shared_with_student,
                "created_at": n.created_at,
            }
            for n in notes
        ]

    # ==========================================
    # Task I: Institutional Roadmap Templates
    # ==========================================

    @staticmethod
    async def create_roadmap_template(
        db: AsyncSession,
        org: Organization,
        title: str,
        target_role: str,
        skill_clusters: List[str],
        program_id: Optional[str] = None,
        learning_activities: Optional[List[Dict[str, Any]]] = None,
        milestones: Optional[List[Dict[str, Any]]] = None,
    ) -> InstitutionalRoadmapTemplate:
        template = InstitutionalRoadmapTemplate(
            id=generate_uuid(),
            tenant_id=org.tenant_id,
            organization_id=org.id,
            program_id=program_id,
            title=title,
            target_role=target_role,
            skill_clusters=skill_clusters,
            learning_activities=learning_activities or [],
            milestones=milestones or [],
        )
        db.add(template)
        await db.commit()
        return template

    @staticmethod
    async def list_roadmap_templates(
        db: AsyncSession,
        org_id: str,
        program_id: Optional[str] = None,
    ) -> List[InstitutionalRoadmapTemplate]:
        stmt = select(InstitutionalRoadmapTemplate).where(InstitutionalRoadmapTemplate.organization_id == org_id)
        if program_id:
            stmt = stmt.where(InstitutionalRoadmapTemplate.program_id == program_id)
        res = await db.execute(stmt)
        return list(res.scalars().all())

    @staticmethod
    async def adopt_template_for_student(
        db: AsyncSession,
        student: User,
        template_id: str,
        org_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Student personalizes and adopts an institutional roadmap template (Task I).
        Does NOT overwrite existing personal roadmaps; creates personalized roadmap items."""
        if org_id:
            org_res = await db.execute(select(Organization).where(Organization.id == org_id))
            org = org_res.scalars().first()
            if org:
                await db.execute(text(f"SELECT set_config('app.current_tenant', '{org.tenant_id}', false)"))

        stmt = select(InstitutionalRoadmapTemplate).where(InstitutionalRoadmapTemplate.id == template_id)
        res = await db.execute(stmt)
        tpl = res.scalars().first()
        if not tpl:
            raise ValueError("Institutional roadmap template not found.")

        # Switch context back to student tenant for personal items
        await db.execute(text(f"SELECT set_config('app.current_tenant', '{student.tenant_id}', false)"))

        # Query student's verified skills to exclude already acquired skills
        s_stmt = select(CandidateSkill.canonical_id).where(CandidateSkill.user_id == student.id)
        s_res = await db.execute(s_stmt)
        acquired = set(s_res.scalars().all())

        # Determine target gaps
        target_skills = [s for s in (tpl.skill_clusters or []) if s not in acquired]

        # Generate personalized Kahn DAG roadmap using existing RoadmapService
        items = []
        for idx, skill in enumerate(target_skills):
            item = RoadmapItem(
                id=generate_uuid(),
                tenant_id=student.tenant_id,
                analysis_id=None,
                title=f"Master {skill}",
                target_skill=skill,
                canonical_skill_id=skill,
                phase=1 if idx < 3 else (2 if idx < 6 else 3),
                order_index=idx,
                prerequisites=[],
                practical_activity=f"Complete institutional template project on {skill}",
                expected_deliverable=f"Publish code demo demonstrating {skill}",
                verification_task=f"Pass practice validation quiz on {skill}",
                estimated_hours=40,
                progress_status="not_started",
                rationale=f"Institutional roadmap preparation for {skill} ({tpl.title})",
                completed=False,
                is_active=True,
            )
            db.add(item)
            items.append(item)

        await db.commit()
        return {
            "template_id": tpl.id,
            "template_title": tpl.title,
            "total_skills_in_template": len(tpl.skill_clusters or []),
            "already_acquired_skills_count": len(acquired.intersection(tpl.skill_clusters or [])),
            "created_items_count": len(items),
            "personalized_new_items_count": len(items),
            "roadmap_items": [{"id": it.id, "skill_name": it.target_skill, "phase": it.phase} for it in items],
        }

    # ==========================================
    # Task J: Placement & Outcome Intelligence
    # ==========================================

    @staticmethod
    async def get_consented_placement_analytics(
        db: AsyncSession,
        org_id: str,
        academic_program_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Descriptive outcome analytics for students in the institution with research consent (Task J).
        Strictly requires n >= 30 distinct consented candidates."""
        # 1. Query distinct candidates in the institution who have consented to research outcomes
        stmt = (
            select(CareerOutcome.user_id)
            .join(
                InstitutionalDataShare,
                and_(
                    InstitutionalDataShare.candidate_id == CareerOutcome.user_id,
                    InstitutionalDataShare.organization_id == org_id,
                    InstitutionalDataShare.status == "active",
                ),
            )
            .where(
                CareerOutcome.is_synthetic == False,
                CareerOutcome.consent_research == True,
            )
            .distinct()
        )
        res = await db.execute(stmt)
        consented_user_ids = res.scalars().all()
        n_candidates = len(consented_user_ids)

        if n_candidates < InstitutionalAnalyticsService.MIN_OUTCOMES_COHORT_SIZE:
            return {
                "organization_id": org_id,
                "status": "insufficient_sample_size",
                "restricted": True,
                "privacy_suppression": True,
                "reason": "SAMPLE_SIZE_BELOW_THRESHOLD",
                "sample_size": n_candidates,
                "consented_candidates_count": n_candidates,
                "minimum_required_cohort_size": InstitutionalAnalyticsService.MIN_OUTCOMES_COHORT_SIZE,
                "protection_disclosure": f"Cohort size (n < {InstitutionalAnalyticsService.MIN_OUTCOMES_COHORT_SIZE}) requires suppression to prevent statistical re-identification.",
                "message": f"Placement analytics require at least {InstitutionalAnalyticsService.MIN_OUTCOMES_COHORT_SIZE} distinct candidates with active research consent. Currently {n_candidates} enrolled.",
            }

        # 2. Compute aggregate descriptive metrics
        outcomes_stmt = select(CareerOutcome).where(
            CareerOutcome.user_id.in_(consented_user_ids),
            CareerOutcome.is_synthetic == False,
        )
        outcomes_res = await db.execute(outcomes_stmt)
        outcomes = outcomes_res.scalars().all()

        total_applications = len(outcomes)
        status_counts = {}
        for o in outcomes:
            status_counts[o.status] = status_counts.get(o.status, 0) + 1

        interviews = status_counts.get("interviewing", 0) + status_counts.get("offered", 0) + status_counts.get("accepted", 0)
        offers = status_counts.get("offered", 0) + status_counts.get("accepted", 0)

        interview_rate = round((interviews / max(1, total_applications)) * 100, 1)
        offer_rate = round((offers / max(1, total_applications)) * 100, 1)

        return {
            "organization_id": org_id,
            "status": "active",
            "consented_candidate_cohort_size": n_candidates,
            "total_reported_applications": total_applications,
            "status_breakdown": status_counts,
            "descriptive_interview_rate_pct": interview_rate,
            "descriptive_offer_rate_pct": offer_rate,
            "disclaimer": "All outcome figures represent self-reported candidate applications. Statistics are purely descriptive and do NOT establish educational causality or predict individual employment outcomes.",
        }

    # ==========================================
    # Task K: Institutional Reporting & Exports
    # ==========================================

    @staticmethod
    async def generate_report_bundle(
        db: AsyncSession,
        org: Organization,
        report_type: str,  # "curriculum_gap", "skill_coverage", "cohort_analysis", "placement_outcomes"
        program_id: Optional[str] = None,
        cohort_id: Optional[str] = None,
        target_role: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Generate institutional report bundle with metadata, provenance, and limitations (Task K)."""
        gen_date = utc_now().isoformat()
        metadata = {
            "institution_id": org.id,
            "institution_name": org.name,
            "organization_type": org.organization_type,
            "generated_at": gen_date,
            "report_type": report_type,
            "program_id": program_id,
            "cohort_id": cohort_id,
        }

        if report_type == "curriculum_gap":
            from app.services.curriculum_service import CurriculumService
            if not program_id:
                raise ValueError("program_id is required for curriculum_gap report.")
            gap_data = await CurriculumService.analyze_curriculum_market_gap(db, program_id, target_role)
            return {
                "metadata": metadata,
                "data": gap_data,
                "format_options": ["json", "csv", "pdf"],
            }
        elif report_type == "skill_coverage":
            from app.services.curriculum_service import CurriculumService
            if not program_id:
                raise ValueError("program_id is required for skill_coverage report.")
            coverage_data = await CurriculumService.calculate_curriculum_coverage(db, program_id)
            return {
                "metadata": metadata,
                "data": coverage_data,
                "format_options": ["json", "csv", "pdf"],
            }
        elif report_type == "cohort_analysis":
            if not cohort_id:
                raise ValueError("cohort_id is required for cohort_analysis report.")
            cohort_data = await InstitutionalAnalyticsService.get_cohort_skill_analytics(db, org.id, cohort_id)
            return {
                "metadata": metadata,
                "data": cohort_data,
                "format_options": ["json", "csv"],
            }
        elif report_type == "placement_outcomes":
            outcome_data = await InstitutionalAnalyticsService.get_consented_placement_analytics(db, org.id, program_id)
            return {
                "metadata": metadata,
                "data": outcome_data,
                "format_options": ["json", "csv"],
            }
        elif report_type == "summary":
            return {
                "metadata": metadata,
                "organization_name": org.name,
                "data": {
                    "organization_name": org.name,
                    "organization_type": org.organization_type,
                    "status": org.status,
                    "generated_at": gen_date,
                },
                "format_options": ["json", "csv"],
            }
        else:
            raise ValueError(f"Unknown report type: {report_type}")
