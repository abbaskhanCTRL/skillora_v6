import uuid
import structlog
from typing import Any, Dict, List, Optional
from sqlalchemy import text, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.lineage import get_model_lineage_snapshot
from app.models.models import (
    Resume,
    CandidateSkill,
    CandidateProfile,
    Job,
    JobRequirement,
    Analysis,
    SkillGap,
    RoadmapItem,
    AgentRunEvent,
)
from app.agents.state import AnalysisState
from app.agents.orchestrator import orchestrator

logger = structlog.get_logger(__name__)

async def find_best_matching_job_id(
    cand_skill_names: List[str],
    db: AsyncSession,
    tenant_id: Optional[str] = None,
) -> Optional[str]:
    """
    Finds the top hybrid-ranked job in PostgreSQL via dense+lexical RRF over real requirements.
    """
    from app.services.job_matching import search_and_rank_jobs

    ranked = await search_and_rank_jobs(
        db,
        cand_skills=cand_skill_names,
        tenant_id=tenant_id,
        limit=1,
    )
    if ranked:
        return str(ranked[0]["id"])
    return None


async def match_and_analyze_resume(
    resume_id: str,
    user_id: str,
    tenant_id: str,
    db: AsyncSession,
    target_job_id: Optional[str] = None
) -> Optional[Analysis]:
    """
    Executes the full 10-Agent Multi-Agent pipeline on a candidate's uploaded resume
    against the real job requirements from the Data Kit.
    Persists Analysis, SkillGap, and RoadmapItem records in PostgreSQL.
    """
    # 0. Ensure tenant context for RLS
    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, false)"),
        {"tid": str(tenant_id)}
    )

    # 1. Fetch resume and candidate skills
    stmt_res = (
        select(Resume)
        .where(Resume.id == resume_id, Resume.user_id == user_id)
        .options(selectinload(Resume.skills))
    )
    res_r = await db.execute(stmt_res)
    resume = res_r.scalar_one_or_none()
    if not resume:
        logger.warning("match_and_analyze_resume_not_found", resume_id=resume_id)
        return None

    cand_skills = [s.skill_name for s in resume.skills if s.review_status != "rejected"]

    # 2. Identify target real job from Data Kit
    chosen_job_id = target_job_id
    cand_prof = None
    if not chosen_job_id:
        stmt_prof = select(CandidateProfile).where(CandidateProfile.user_id == user_id)
        res_prof = await db.execute(stmt_prof)
        cand_prof = res_prof.scalar_one_or_none()
        if cand_prof and cand_prof.target_role:
            role_kw = cand_prof.target_role.strip()
            stmt_tj = (
                select(Job.id)
                .where(
                    (Job.tenant_id == tenant_id) | (Job.is_public == True),
                    Job.title.ilike(f"%{role_kw}%"),
                )
                .order_by(Job.created_at.desc())
                .limit(1)
            )
            res_tj = await db.execute(stmt_tj)
            matched_tj_id = res_tj.scalar_one_or_none()
            if matched_tj_id:
                chosen_job_id = str(matched_tj_id)

    if not chosen_job_id:
        chosen_job_id = await find_best_matching_job_id(cand_skills, db, tenant_id=tenant_id)

    if not chosen_job_id:
        logger.warning("no_real_jobs_found_in_db")
        return None

    stmt_job = (
        select(Job)
        .where(Job.id == chosen_job_id)
        .options(selectinload(Job.requirements))
    )
    res_j = await db.execute(stmt_job)
    job = res_j.scalar_one_or_none()
    if not job:
        logger.warning("target_job_not_found", job_id=chosen_job_id)
        return None

    # 3. Assemble typed state for the multi-agent orchestrator
    extracted_skills_data = [
        {
            "skill_name": s.skill_name,
            "canonical_id": s.canonical_id,
            "section": s.section,
            "sentence_text": s.sentence_text,
            "span_start": s.span_start,
            "span_end": s.span_end,
            "extraction_method": s.extraction_method,
            "confidence": s.confidence,
            "explicit": s.explicit,
            "review_status": s.review_status,
            "self_proficiency": s.self_proficiency,
        }
        for s in resume.skills
        if s.review_status != "rejected"
    ]

    proficiencies_data = {
        s.skill_name: s.self_proficiency for s in resume.skills
    }

    if not cand_prof:
        stmt_prof = select(CandidateProfile).where(CandidateProfile.user_id == user_id)
        res_prof = await db.execute(stmt_prof)
        cand_prof = res_prof.scalar_one_or_none()

    if cand_prof and cand_prof.user_confirmed_skills:
        from app.ml.scoring import _normalize_cid
        for cs in cand_prof.user_confirmed_skills:
            s_name = cs.get("skill_name")
            if not s_name:
                continue
            p_val = cs.get("proficiency", 0.7)
            p_val_scaled = float(p_val * 100.0 if p_val <= 1.0 else p_val)
            if s_name not in proficiencies_data:
                proficiencies_data[s_name] = p_val_scaled
            existing = any(es["skill_name"].lower() == s_name.lower() for es in extracted_skills_data)
            if not existing:
                extracted_skills_data.append({
                    "skill_name": s_name,
                    "canonical_id": cs.get("canonical_skill_id") or _normalize_cid(s_name),
                    "section": "user_confirmed",
                    "sentence_text": None,
                    "span_start": 0,
                    "span_end": 0,
                    "extraction_method": "user_confirmed",
                    "confidence": 0.5,
                    "explicit": False,
                    "review_status": "confirmed",
                    "self_proficiency": p_val_scaled,
                })

    job_requirements_data = [
        {
            "skill_name": r.skill_name,
            "canonical_id": r.canonical_id,
            "importance": r.importance,
            "expected_level": r.expected_level,
            "evidence_snippet": r.evidence_snippet or f"Required by {job.title}",
        }
        for r in job.requirements
    ]

    from app.ml.extractor import estimate_candidate_years
    from app.services.market_service import compute_skill_demand_context

    market_ctx = await compute_skill_demand_context(db, role_query=job.title)
    cand_years = estimate_candidate_years(resume.raw_text, resume.parsed_sections or {})

    state = AnalysisState(
        tenant_id=tenant_id,
        user_id=user_id,
        resume_id=resume.id,
        job_id=job.id,
        raw_resume_text=resume.raw_text,
        resume_sections=resume.parsed_sections or {},
        candidate_years=cand_years,
        extraction_quality=resume.extraction_quality or 1.0,
        extracted_skills=extracted_skills_data,
        proficiencies=proficiencies_data,
        target_job_title=job.title,
        target_company=job.company,
        job_description=job.description,
        job_years_required=job.years_required,
        job_requirements=job_requirements_data,
        market_insights=market_ctx,
    )

    # 4. Run the 10-Agent Pipeline
    final_state = await orchestrator.run_pipeline(state)
    if final_state.terminal_status == "failed":
        logger.error("multi_agent_pipeline_failed", resume_id=resume.id)
        try:
            from app.services.notification_service import create_notification

            await create_notification(
                db,
                user_id=user_id,
                tenant_id=tenant_id,
                notification_type="agent_run_failed",
                title="Compatibility Pipeline Failed",
                message="Automated compatibility analysis encountered a pipeline error.",
                resource_type="resume",
                resource_id=resume.id,
                dedup_key=f"pipeline:{final_state.run_id}:failed",
                metadata={"href": "/agents"},
                commit=True,
            )
        except Exception as notif_err:
            logger.warning("failure_notification_failed", error=str(notif_err))
        return None

    # 5. Persist run events
    for ev in final_state.events:
        db_ev = AgentRunEvent(
            tenant_id=tenant_id,
            job_id=final_state.run_id,
            sequence_number=ev.sequence_number,
            agent_name=ev.agent_name,
            status=ev.status,
            duration_ms=ev.duration_ms,
            progress_pct=ev.progress_pct,
            details=ev.details,
        )
        db.add(db_ev)

    analysis = persist_analysis_from_state(
        db=db,
        final_state=final_state,
        tenant_id=tenant_id,
        user_id=user_id,
        resume_id=resume.id,
        job_id=job.id,
    )
    try:
        from app.services.notification_service import create_notification

        await db.flush()
        await create_notification(
            db,
            user_id=user_id,
            tenant_id=tenant_id,
            notification_type="analysis_completed",
            title="Compatibility Analysis Ready",
            message=f"Compatibility indicator computed at {round(analysis.readiness_raw or 0.0)}% for '{job.title}'.",
            resource_type="analysis",
            resource_id=analysis.id,
            dedup_key=f"analysis:{analysis.id}:completed",
            metadata={"href": "/compatibility", "analysis_id": analysis.id},
        )
    except Exception as notif_err:
        logger.warning("analysis_notification_failed", error=str(notif_err))
    await db.commit()
    logger.info(
        "analysis_pipeline_completed",
        analysis_id=analysis.id,
        user_id=user_id,
        score=analysis.readiness_raw,
        gaps_count=len(final_state.gaps),
    )
    return analysis


def persist_analysis_from_state(
    db: AsyncSession,
    final_state: AnalysisState,
    tenant_id: str,
    user_id: str,
    resume_id: str,
    job_id: str,
) -> Analysis:
    """Adds immutable Analysis, SkillGap, and RoadmapItem records from final_state."""
    scores = final_state.scores
    lineage = get_model_lineage_snapshot()
    analysis = Analysis(
        id=final_state.run_id,
        tenant_id=tenant_id,
        user_id=user_id,
        resume_id=resume_id,
        job_id=job_id,
        scoring_version=settings.SCORING_VERSION,
        embedding_model=lineage["embedding_model"],
        taxonomy_version=lineage["taxonomy_version"],
        extractor_version=lineage["extractor_version"],
        prompt_version=lineage["prompt_version"],
        config_hash=lineage["config_hash"],
        skill_coverage=scores.get("skill_coverage", {}).get("value"),
        critical_coverage=scores.get("critical_coverage", {}).get("value"),
        semantic_alignment=scores.get("semantic_alignment", {}).get("value"),
        experience_score=scores.get("experience", {}).get("value"),
        market_score=scores.get("market", {}).get("value"),
        readiness_raw=scores.get("readiness_raw"),
        readiness_calibrated=None,
        weights=scores.get("weights", {}),
        effective_weights=scores.get("effective_weights", {}),
        partial=scores.get("partial", False),
        evidence_quality=scores.get("evidence_quality", {}).get("score"),
        disclaimer=settings.DISCLAIMER_TEXT,
        status=final_state.terminal_status or "complete",
    )
    db.add(analysis)

    for g in final_state.gaps:
        gap_obj = SkillGap(
            tenant_id=tenant_id,
            analysis_id=analysis.id,
            skill_name=g["skill_name"],
            importance=g["importance"],
            required_level=g["required_level"],
            user_proficiency=g["user_proficiency"],
            gap_size=g["gap_size"],
            status=g["status"],
            is_critical=g["is_critical"],
            priority=g["priority"],
            reason_code=g["reason_code"],
            evidence_snippet=g.get("evidence_snippet"),
        )
        db.add(gap_obj)

    for idx, r in enumerate(final_state.roadmap):
        r_item = RoadmapItem(
            tenant_id=tenant_id,
            analysis_id=analysis.id,
            phase=r.get("phase", 1),
            phase_name=r.get("phase_name", "Phase 1: Core Fundamentals"),
            title=r.get("title", f"Learn {r.get('target_skill', 'Skill')}"),
            target_skill=r.get("target_skill", "Skill"),
            canonical_skill_id=r.get("canonical_skill_id"),
            roadmap_version=1,
            order_index=r.get("order_index", idx),
            progress_status=r.get("progress_status", "not_started"),
            rationale=r.get("rationale", "Addressed gap for target role requirements."),
            prerequisites=r.get("prerequisites", []),
            resources=r.get("resources", []),
            practical_activity=r.get("practical_activity"),
            expected_deliverable=r.get("expected_deliverable"),
            verification_task=r.get("verification_task"),
            estimated_hours=r.get("estimated_hours", 8),
            priority=r.get("priority", 1.0),
            is_active=True,
            completed=r.get("completed", False),
        )
        db.add(r_item)

    return analysis


async def get_candidate_matched_jobs(
    cand_skills: List[str],
    db: AsyncSession,
    limit: int = 6,
    tenant_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Retrieves persisted jobs from PostgreSQL ranked by Hybrid RRF (dense MiniLM + lexical/canonical match).
    """
    from app.services.job_matching import search_and_rank_jobs

    return await search_and_rank_jobs(
        db,
        cand_skills=cand_skills,
        tenant_id=tenant_id,
        limit=limit,
    )
