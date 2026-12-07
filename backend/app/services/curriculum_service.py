import csv
import io
from typing import Any, Dict, List, Optional, Set
from sqlalchemy import select, and_, or_, func, case
from sqlalchemy.ext.asyncio import AsyncSession

from app.ml.extractor import extract_skills_with_evidence
from app.ml.taxonomy import TaxonomyService, taxonomy_service
from app.models.models import (
    Organization,
    AcademicProgram,
    CurriculumCourse,
    CourseSkillMapping,
    CurriculumVersion,
    Job,
    JobRequirement,
    Skill,
    generate_uuid,
    utc_now,
)


class CurriculumService:
    """Service for Curriculum Intelligence (Task E) and Curriculum-to-Market Gap Analysis (Task F)."""

    @staticmethod
    async def create_course(
        db: AsyncSession,
        org: Organization,
        program_id: str,
        course_code: str,
        course_name: str,
        description: Optional[str] = None,
        academic_term: Optional[str] = None,
        learning_outcomes: Optional[List[str]] = None,
        credits: float = 3.0,
    ) -> CurriculumCourse:
        """Create a course in an academic program."""
        course = CurriculumCourse(
            id=generate_uuid(),
            tenant_id=org.tenant_id,
            program_id=program_id,
            course_code=course_code,
            course_name=course_name,
            description=description,
            academic_term=academic_term,
            learning_outcomes=learning_outcomes or [],
            credits=credits,
        )
        db.add(course)
        await db.commit()
        return course

    @staticmethod
    async def list_courses(db: AsyncSession, program_id: str) -> List[CurriculumCourse]:
        stmt = select(CurriculumCourse).where(CurriculumCourse.program_id == program_id)
        res = await db.execute(stmt)
        return list(res.scalars().all())

    @staticmethod
    async def extract_and_suggest_skills(
        db: AsyncSession,
        org: Organization,
        course_id: str,
        syllabus_text: Optional[str] = None,
    ) -> List[CourseSkillMapping]:
        """Extract skills from course description/syllabus using canonical taxonomy and create pending suggestions."""
        stmt = select(CurriculumCourse).where(CurriculumCourse.id == course_id)
        res = await db.execute(stmt)
        course = res.scalars().first()
        if not course:
            raise ValueError("Course not found.")

        # Combine text to analyze
        text_corpus = f"{course.course_name}\n{course.description or ''}\n"
        if course.learning_outcomes:
            text_corpus += "\n".join(course.learning_outcomes) + "\n"
        if syllabus_text:
            text_corpus += syllabus_text

        # Use extract_skills_with_evidence to identify canonical skills
        extracted_skills = extract_skills_with_evidence(text_corpus)

        mappings = []

        # Check existing mappings to avoid duplicate creation
        exist_stmt = select(CourseSkillMapping.canonical_skill_id).where(
            CourseSkillMapping.course_id == course_id
        )
        exist_res = await db.execute(exist_stmt)
        existing_skill_ids = set(exist_res.scalars().all())

        for skill in extracted_skills:
            c_id = skill.get("canonical_id")
            if not c_id:
                canonical = taxonomy_service.get_skill(skill.get("skill_name", "")) or taxonomy_service.normalize_skill(skill.get("skill_name", ""))
                if canonical:
                    c_id = canonical.get("canonical_id") if isinstance(canonical, dict) else canonical
            if not c_id:
                continue

            if c_id in existing_skill_ids:
                continue

            existing_skill_ids.add(c_id)
            confidence = float(skill.get("confidence", 0.85))
            snippet = skill.get("sentence_text") or text_corpus[:200]
            mapping = CourseSkillMapping(
                id=generate_uuid(),
                tenant_id=org.tenant_id,
                course_id=course_id,
                canonical_skill_id=c_id,
                mapping_category="primary" if confidence >= 0.8 else "secondary",
                source_type="ai_extracted",
                review_status="pending_review",
                confidence_score=confidence,
                source_text_snippet=snippet[:400] if snippet else None,
            )
            db.add(mapping)
            mappings.append(mapping)

        if mappings:
            await db.commit()

        return mappings

    @staticmethod
    async def review_mapping(
        db: AsyncSession,
        mapping_id: str,
        review_status: str,  # approved, rejected
        reviewer_id: str,
    ) -> CourseSkillMapping:
        """Approve or reject an AI-suggested course skill mapping."""
        if review_status not in ["approved", "rejected"]:
            raise ValueError("Review status must be 'approved' or 'rejected'.")

        stmt = select(CourseSkillMapping).where(CourseSkillMapping.id == mapping_id)
        res = await db.execute(stmt)
        mapping = res.scalars().first()
        if not mapping:
            raise ValueError("Course skill mapping not found.")

        mapping.review_status = review_status
        mapping.reviewer_id = reviewer_id
        mapping.reviewed_at = utc_now()
        await db.commit()
        return mapping

    @staticmethod
    async def add_manual_mapping(
        db: AsyncSession,
        org: Organization,
        course_id: str,
        canonical_skill_id: str,
        mapping_category: str = "primary",
        snippet: Optional[str] = None,
        reviewer_id: Optional[str] = None,
    ) -> CourseSkillMapping:
        """Manually map a canonical skill to a course with pre-approved status."""
        taxonomy = TaxonomyService()
        skill = taxonomy.get_skill_by_canonical_id(canonical_skill_id) or taxonomy.get_skill_by_name(canonical_skill_id)
        if not skill:
            raise ValueError(f"Unknown canonical skill ID: {canonical_skill_id}")

        mapping = CourseSkillMapping(
            id=generate_uuid(),
            tenant_id=org.tenant_id,
            course_id=course_id,
            canonical_skill_id=skill["canonical_id"],
            mapping_category=mapping_category,
            source_type="manual",
            review_status="approved",
            confidence_score=1.0,
            source_text_snippet=snippet,
            reviewer_id=reviewer_id,
            reviewed_at=utc_now(),
        )
        db.add(mapping)
        await db.commit()
        return mapping

    @staticmethod
    async def list_course_mappings(
        db: AsyncSession,
        course_id: str,
        status_filter: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        stmt = select(CourseSkillMapping).where(CourseSkillMapping.course_id == course_id)
        if status_filter:
            stmt = stmt.where(CourseSkillMapping.review_status == status_filter)
        res = await db.execute(stmt)
        mappings = res.scalars().all()

        taxonomy = TaxonomyService()
        result = []
        for m in mappings:
            skill = taxonomy.get_skill_by_canonical_id(m.canonical_skill_id)
            result.append({
                "mapping_id": m.id,
                "course_id": m.course_id,
                "canonical_skill_id": m.canonical_skill_id,
                "skill_name": skill["name"] if skill else m.canonical_skill_id,
                "category": skill["category"] if skill else "general",
                "mapping_category": m.mapping_category,
                "source_type": m.source_type,
                "review_status": m.review_status,
                "confidence_score": m.confidence_score,
                "source_text_snippet": m.source_text_snippet,
                "reviewed_at": m.reviewed_at,
            })
        return result

    @staticmethod
    async def calculate_curriculum_coverage(
        db: AsyncSession,
        program_id: str,
    ) -> Dict[str, Any]:
        """Calculate explainable skill coverage for a program based strictly on approved course mappings."""
        # Query approved mappings for courses in this program
        stmt = (
            select(CourseSkillMapping, CurriculumCourse)
            .join(CurriculumCourse, CourseSkillMapping.course_id == CurriculumCourse.id)
            .where(
                CurriculumCourse.program_id == program_id,
                CourseSkillMapping.review_status == "approved",
            )
        )
        res = await db.execute(stmt)
        rows = res.all()

        taxonomy = TaxonomyService()
        covered_skills = {}
        for mapping, course in rows:
            c_id = mapping.canonical_skill_id
            skill = taxonomy.get_skill_by_canonical_id(c_id)
            if c_id not in covered_skills:
                covered_skills[c_id] = {
                    "canonical_skill_id": c_id,
                    "skill_name": skill["name"] if skill else c_id,
                    "category": skill["category"] if skill else "general",
                    "mapping_category": mapping.mapping_category,
                    "supporting_courses": [],
                }
            covered_skills[c_id]["supporting_courses"].append({
                "course_code": course.course_code,
                "course_name": course.course_name,
            })

        total_canonical = len(taxonomy.get_all_canonical_ids())
        covered_count = len(covered_skills)
        coverage_pct = round((covered_count / max(1, total_canonical)) * 100, 2)

        # Total courses count in program
        course_cnt_stmt = select(func.count(CurriculumCourse.id)).where(CurriculumCourse.program_id == program_id)
        course_cnt_res = await db.execute(course_cnt_stmt)
        total_courses_count = course_cnt_res.scalar() or 0

        # Categorical breakdown
        by_category = {}
        for s in covered_skills.values():
            cat = s["category"]
            by_category[cat] = by_category.get(cat, 0) + 1

        return {
            "program_id": program_id,
            "total_courses": total_courses_count,
            "total_canonical_skills": total_canonical,
            "unique_canonical_skills_count": covered_count,
            "approved_covered_skills_count": covered_count,
            "global_taxonomy_coverage_pct": coverage_pct,
            "skills_by_category": by_category,
            "covered_skills": list(covered_skills.values()),
            "disclaimer": "Curriculum coverage measures planned course design and learning outcome mapping. It is NOT equivalent to student mastery or learning efficacy.",
        }

    # ==========================================
    # Curriculum-to-Market Gap Analyzer (Task F)
    # ==========================================

    @staticmethod
    async def analyze_curriculum_market_gap(
        db: AsyncSession,
        program_id: str,
        target_role: Optional[str] = None,
        location: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Compare approved curriculum coverage against real job-market requirements (Task F)."""
        # 1. Get approved curriculum skills for the program
        coverage = await CurriculumService.calculate_curriculum_coverage(db, program_id)
        curriculum_skill_ids = {s["canonical_skill_id"] for s in coverage["covered_skills"]}

        # 2. Query real job postings from database
        job_query = select(Job).where(Job.is_active == True)
        if target_role:
            job_query = job_query.where(Job.title.ilike(f"%{target_role}%"))
        if location:
            job_query = job_query.where(Job.location.ilike(f"%{location}%"))

        job_res = await db.execute(job_query)
        matched_jobs = job_res.scalars().all()
        matched_job_ids = [j.id for j in matched_jobs]

        if len(matched_job_ids) == 0:
            # Fallback to general jobs sample if specific role filter yielded 0
            job_query = select(Job).where(Job.is_active == True).limit(50)
            job_res = await db.execute(job_query)
            matched_jobs = job_res.scalars().all()
            matched_job_ids = [j.id for j in matched_jobs]

        total_jobs_evaluated = len(matched_jobs)
        if total_jobs_evaluated == 0:
            return {
                "status": "unavailable",
                "reason": "NO_MATCHING_JOB_POSTINGS",
                "message": "No active job records available to benchmark curriculum requirements.",
            }

        # 3. Aggregate requirement frequencies from JobRequirement table
        req_query = (
            select(
                JobRequirement.canonical_id,
                func.count(JobRequirement.id).label("freq_count"),
                func.sum(case((JobRequirement.importance.in_(["required", "critical"]), 1), else_=0)).label("required_count"),
            )
            .where(JobRequirement.job_id.in_(matched_job_ids))
            .group_by(JobRequirement.canonical_id)
        )
        req_res = await db.execute(req_query)
        req_rows = req_res.all()

        taxonomy = TaxonomyService()
        market_skills = {}
        for canonical_id, freq, req_count in req_rows:
            canon = taxonomy.get_skill_by_canonical_id(canonical_id) or taxonomy.get_skill_by_name(canonical_id)
            c_id = canon["canonical_id"] if canon else canonical_id
            freq_pct = round((freq / total_jobs_evaluated) * 100, 1)

            if c_id not in market_skills:
                market_skills[c_id] = {
                    "canonical_skill_id": c_id,
                    "skill_name": canon["name"] if canon else canonical_id,
                    "category": canon["category"] if canon else "general",
                    "posting_frequency_count": freq,
                    "posting_frequency_pct": freq_pct,
                    "is_critical": freq_pct >= 60.0 or (req_count and (req_count / total_jobs_evaluated) >= 0.4),
                    "prerequisites": canon.get("prerequisites", []) if canon else [],
                }
            else:
                market_skills[c_id]["posting_frequency_count"] += freq

        # 4. Partition gaps into categories
        critical_gaps = []
        important_gaps = []
        secondary_gaps = []
        covered_market_skills = []
        missing_prerequisites = set()

        for c_id, m_skill in market_skills.items():
            is_covered = c_id in curriculum_skill_ids
            if is_covered:
                covered_market_skills.append(m_skill)
            else:
                freq = m_skill["posting_frequency_pct"]
                if m_skill["is_critical"]:
                    critical_gaps.append(m_skill)
                    # Check if prerequisites are also missing
                    for prereq in m_skill["prerequisites"]:
                        p_canon = taxonomy.get_skill_by_canonical_id(prereq) or taxonomy.get_skill_by_name(prereq)
                        if p_canon and p_canon["canonical_id"] not in curriculum_skill_ids:
                            missing_prerequisites.add(p_canon["name"])
                elif freq >= 30.0:
                    important_gaps.append(m_skill)
                else:
                    secondary_gaps.append(m_skill)

        # 5. Identify curriculum surplus / legacy skills
        curriculum_surplus = []
        for s in coverage["covered_skills"]:
            c_id = s["canonical_skill_id"]
            if c_id not in market_skills or market_skills[c_id]["posting_frequency_pct"] < 5.0:
                curriculum_surplus.append({
                    "canonical_skill_id": c_id,
                    "skill_name": s["skill_name"],
                    "category": s["category"],
                    "market_frequency_pct": market_skills[c_id]["posting_frequency_pct"] if c_id in market_skills else 0.0,
                    "note": "Taught in curriculum but observed in < 5% of relevant job postings.",
                })

        # 6. Generate explainable recommendations
        recommendations = []
        for cg in critical_gaps[:5]:
            recommendations.append({
                "type": "syllabus_addition",
                "skill": cg["skill_name"],
                "reason": f"Required in {cg['posting_frequency_pct']}% of job postings for {target_role or 'evaluated roles'} but absent from approved curriculum courses.",
                "suggested_action": f"Introduce a dedicated module or practical project on {cg['skill_name']} into core technical courses.",
            })

        for p in list(missing_prerequisites)[:3]:
            recommendations.append({
                "type": "foundational_reinforcement",
                "skill": p,
                "reason": f"Foundational prerequisite for critical market skill, not explicitly verified in foundational courses.",
                "suggested_action": f"Ensure introductory coursework covers foundational concepts of {p}.",
            })

        total_market_skills = len(market_skills)
        market_coverage_pct = round((len(covered_market_skills) / max(1, total_market_skills)) * 100, 1)

        return {
            "program_id": program_id,
            "target_role_filter": target_role or "All Active Roles",
            "total_job_postings_evaluated": total_jobs_evaluated,
            "market_alignment_pct": market_coverage_pct,
            "market_alignment_score": market_coverage_pct,
            "critical_gaps_count": len(critical_gaps),
            "important_gaps_count": len(important_gaps),
            "critical_gaps": critical_gaps,
            "important_gaps": important_gaps[:10],
            "secondary_gaps_count": len(secondary_gaps),
            "covered_market_skills": covered_market_skills,
            "missing_foundational_prerequisites": list(missing_prerequisites),
            "curriculum_surplus": curriculum_surplus[:10],
            "curriculum_surplus_skills": curriculum_surplus[:10],
            "actionable_recommendations": recommendations,
            "disclaimer": "Curriculum-to-market gaps are derived from empirical job requirements across real postings. Curriculum decisions should balance foundational academic breadth with industry alignment.",
        }

    @staticmethod
    async def import_courses_csv(
        db: AsyncSession,
        org: Organization,
        program_id: str,
        csv_text: str,
    ) -> Dict[str, Any]:
        """Bulk import course catalog from CSV (columns: course_code, course_name, credits, description)."""
        reader = csv.DictReader(io.StringIO(csv_text))
        total = 0
        accepted = 0
        rejected = 0
        errors = []
        created_courses = []

        fieldnames = [f.strip().lower() for f in (reader.fieldnames or [])]
        if "course_code" not in fieldnames or "course_name" not in fieldnames:
            raise ValueError("CSV must include 'course_code' and 'course_name' columns.")

        for row_idx, row in enumerate(reader, start=2):
            total += 1
            code = row.get("course_code", "").strip()
            name = row.get("course_name", "").strip()
            if not code or not name:
                rejected += 1
                errors.append({"row": row_idx, "error": "Missing course_code or course_name", "data": row})
                continue

            try:
                credits_val = float(row.get("credits", 3.0))
            except ValueError:
                credits_val = 3.0

            try:
                course = await CurriculumService.create_course(
                    db,
                    org=org,
                    program_id=program_id,
                    course_code=code,
                    course_name=name,
                    description=row.get("description", "").strip(),
                    academic_term=row.get("academic_term", "").strip() or None,
                    credits=credits_val,
                )
                accepted += 1
                created_courses.append({"course_id": course.id, "course_code": code, "course_name": name})
                # Trigger automatic skill extraction suggestions
                await CurriculumService.extract_and_suggest_skills(db, org, course.id)
            except Exception as e:
                rejected += 1
                errors.append({"row": row_idx, "error": str(e), "data": row})

        return {
            "total_rows": total,
            "accepted_count": accepted,
            "rejected_count": rejected,
            "courses": created_courses,
            "errors": errors,
        }
