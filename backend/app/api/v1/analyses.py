from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.core.config import settings
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.lineage import get_model_lineage_snapshot
from app.models.models import (
    User,
    Resume,
    Job,
    JobRequirement,
    CandidateProfile,
    CandidateSkill,
    Analysis,
    SkillGap,
    RoadmapItem,
    AgentRunEvent,
    SimulationScenario,
)
from app.services.profile_service import ensure_tenant_rls
from app.agents.state import AnalysisState
from app.agents.orchestrator import orchestrator
from app.ml.extractor import estimate_candidate_years
from app.ml.scoring import scoring_engine
from app.services.market_service import compute_skill_demand_context
from app.services.pipeline_service import find_best_matching_job_id
from app.schemas.schemas import (
    ResponseEnvelope,
    AnalysisResponse,
    DimensionScore,
    SkillGapSchema,
    RoadmapItemSchema,
    SkillOverride,
    SimulationRequest,
    SimulationResponse,
)

def _dim_from_dict(dim_dict: Optional[Dict[str, Any]], fallback_val: Optional[float], default_reason: str) -> DimensionScore:
    if isinstance(dim_dict, dict) and "status" in dim_dict:
        return DimensionScore(
            value=dim_dict.get("value"),
            status=dim_dict.get("status", "unavailable"),
            evidence_coverage=float(dim_dict.get("evidence_coverage", 0.0)),
            reason_codes=list(dim_dict.get("reason_codes", [default_reason])),
        )
    if fallback_val is None:
        return DimensionScore(value=None, status="unavailable", evidence_coverage=0.0, reason_codes=[f"{default_reason}_UNAVAILABLE"])
    return DimensionScore(value=fallback_val, status="available", evidence_coverage=1.0, reason_codes=[default_reason])


router = APIRouter(prefix="/analyses", tags=["Analyses"])

class AnalysisRunRequest(BaseModel):
    resume_id: Optional[str] = None
    job_id: Optional[str] = None
    target_role: Optional[str] = None

@router.post("")
@router.post("/")
@router.post("/run", response_model=ResponseEnvelope[AnalysisResponse])
async def run_analysis(
    req: Optional[AnalysisRunRequest] = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    target_resume_id = req.resume_id if req else None
    target_job_id = req.job_id if req else None

    # Fetch resume
    if target_resume_id:
        stmt_res = (
            select(Resume)
            .where(
                Resume.id == target_resume_id,
                Resume.user_id == user.id,
                Resume.tenant_id == user.tenant_id,
            )
            .options(selectinload(Resume.skills))
        )
    else:
        stmt_res = (
            select(Resume)
            .where(Resume.user_id == user.id, Resume.tenant_id == user.tenant_id)
            .options(selectinload(Resume.skills))
            .order_by(Resume.created_at.desc())
            .limit(1)
        )
    res_r = await db.execute(stmt_res)
    resume = res_r.scalar_one_or_none()

    # Require real resume to run analysis
    if not resume:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No resume found. Please upload a real resume to run career analysis."
        )

    # Fetch target real job from Data Kit
    chosen_job_id = target_job_id
    if not chosen_job_id:
        target_role_query = req.target_role if req else None
        if not target_role_query:
            stmt_prof = select(CandidateProfile).where(CandidateProfile.user_id == user.id)
            res_prof = await db.execute(stmt_prof)
            cand_prof = res_prof.scalar_one_or_none()
            if cand_prof and cand_prof.target_role:
                target_role_query = cand_prof.target_role

        if target_role_query:
            role_kw = target_role_query.strip()
            stmt_target_job = (
                select(Job.id)
                .where(
                    (Job.tenant_id == user.tenant_id) | (Job.is_public == True),
                    Job.title.ilike(f"%{role_kw}%"),
                )
                .order_by(Job.created_at.desc())
                .limit(1)
            )
            res_tj = await db.execute(stmt_target_job)
            matched_tj_id = res_tj.scalar_one_or_none()
            if matched_tj_id:
                chosen_job_id = str(matched_tj_id)

    if not chosen_job_id:
        cand_skill_names = [s.skill_name for s in resume.skills if s.review_status != "rejected"]
        chosen_job_id = await find_best_matching_job_id(cand_skill_names, db, tenant_id=user.tenant_id)

    if not chosen_job_id:
        stmt_first_job = select(Job.id).where(Job.is_public == True).limit(1)
        res_fj = await db.execute(stmt_first_job)
        chosen_job_id = res_fj.scalar_one_or_none()

    if not chosen_job_id:
        raise HTTPException(status_code=404, detail="No real jobs found in Data Kit")

    stmt_job = (
        select(Job)
        .where(
            Job.id == chosen_job_id,
            (Job.tenant_id == user.tenant_id) | (Job.is_public == True),
        )
        .options(selectinload(Job.requirements))
    )
    res_j = await db.execute(stmt_job)
    job = res_j.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Target job not found in Data Kit")

    # Assemble AnalysisState for multi-agent pipeline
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
        if s.review_status != "rejected"  # Exclude rejected skills from scoring
    ]

    proficiencies_data = {
        s.skill_name: s.self_proficiency for s in resume.skills
    }

    job_requirements_data = [
        {
            "skill_name": r.skill_name,
            "canonical_id": r.canonical_id,
            "importance": r.importance,
            "expected_level": r.expected_level,
            "evidence_snippet": r.evidence_snippet,
        }
        for r in job.requirements
    ]

    market_ctx = await compute_skill_demand_context(db, role_query=job.title)
    cand_years = estimate_candidate_years(resume.raw_text, resume.parsed_sections or {})

    state = AnalysisState(
        tenant_id=user.tenant_id,
        user_id=user.id,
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

    # Execute the 10 AI Agents via Orchestrator
    final_state = await orchestrator.run_pipeline(state)

    if final_state.terminal_status == "failed":
        raise HTTPException(status_code=500, detail="Multi-agent analysis execution failed")

    # Persist agent events
    for ev in final_state.events:
        db_ev = AgentRunEvent(
            tenant_id=user.tenant_id,
            job_id=final_state.run_id,
            sequence_number=ev.sequence_number,
            agent_name=ev.agent_name,
            status=ev.status,
            duration_ms=ev.duration_ms,
            progress_pct=ev.progress_pct,
            details=ev.details,
        )
        db.add(db_ev)

    # Persist immutable Analysis record
    scores = final_state.scores
    lineage = get_model_lineage_snapshot()
    analysis = Analysis(
        id=final_state.run_id,
        tenant_id=user.tenant_id,
        user_id=user.id,
        resume_id=resume.id,
        job_id=job.id,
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
        status="complete",
    )
    db.add(analysis)

    # Persist gaps
    gap_schemas = []
    for g in final_state.gaps:
        gap_obj = SkillGap(
            tenant_id=user.tenant_id,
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
        gap_schemas.append(
            SkillGapSchema(
                skill_name=gap_obj.skill_name,
                importance=gap_obj.importance,
                required_level=gap_obj.required_level,
                user_proficiency=gap_obj.user_proficiency,
                gap_size=gap_obj.gap_size,
                status=gap_obj.status,
                is_critical=gap_obj.is_critical,
                priority=gap_obj.priority,
                reason_code=gap_obj.reason_code,
                evidence_snippet=gap_obj.evidence_snippet,
            )
        )

    # Persist roadmap items
    roadmap_schemas = []
    for r in final_state.roadmap:
        r_item = RoadmapItem(
            tenant_id=user.tenant_id,
            analysis_id=analysis.id,
            phase=r["phase"],
            phase_name=r["phase_name"],
            title=r["title"],
            target_skill=r["target_skill"],
            rationale=r["rationale"],
            prerequisites=r.get("prerequisites", []),
            resources=r.get("resources", []),
            priority=r.get("priority", 1.0),
            completed=False,
        )
        db.add(r_item)
        roadmap_schemas.append(
            RoadmapItemSchema(
                phase=r_item.phase,
                phase_name=r_item.phase_name,
                title=r_item.title,
                target_skill=r_item.target_skill,
                rationale=r_item.rationale,
                prerequisites=r_item.prerequisites or [],
                resources=r_item.resources or [],
                priority=r_item.priority,
                completed=False,
            )
        )

    await db.commit()

    resp_data = AnalysisResponse(
        analysis_id=analysis.id,
        scoring_version=settings.SCORING_VERSION,
        skill_coverage=_dim_from_dict(scores.get("skill_coverage"), analysis.skill_coverage, "SKILL_COVERAGE_EVALUATED"),
        critical_coverage=_dim_from_dict(scores.get("critical_coverage"), analysis.critical_coverage, "CRITICAL_REQUIREMENTS_EVALUATED"),
        semantic_alignment=_dim_from_dict(scores.get("semantic_alignment"), analysis.semantic_alignment, "SEMANTIC_ALIGNMENT_EVALUATED"),
        experience=_dim_from_dict(scores.get("experience"), analysis.experience_score, "EXPERIENCE_DATES_VERIFIED"),
        market=_dim_from_dict(scores.get("market"), analysis.market_score, "MARKET_BENCHMARK_DEMAND"),
        weights=analysis.weights or {},
        effective_weights=analysis.effective_weights or {},
        partial=analysis.partial,
        readiness_raw=analysis.readiness_raw,
        readiness_calibrated=None,
        evidence_quality=scores.get("evidence_quality") or {
            "score": analysis.evidence_quality,
            "definition": "Weighted evidence index (0.30 extraction, 0.25 requirement mapping, 0.25 evidence coverage, 0.20 market freshness)",
        },
        disclaimer=analysis.disclaimer,
        gaps=gap_schemas,
        roadmap=roadmap_schemas,
    )
    return ResponseEnvelope(data=resp_data)

@router.get("/list")
async def list_user_analyses(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    """List saved tenant-owned analyses with target job title and skill gap options for simulator/copilot."""
    await ensure_tenant_rls(db, user.tenant_id)
    stmt = (
        select(Analysis, Job.title, Job.company)
        .join(Job, Analysis.job_id == Job.id)
        .where(Analysis.user_id == user.id, Analysis.tenant_id == user.tenant_id)
        .options(selectinload(Analysis.gaps))
        .order_by(Analysis.created_at.desc())
        .limit(20)
    )
    rows = (await db.execute(stmt)).all()
    out: List[Dict[str, Any]] = []
    for a, job_title, job_company in rows:
        out.append(
            {
                "id": a.id,
                "resume_id": a.resume_id,
                "job_id": a.job_id,
                "job_title": job_title,
                "company": job_company,
                "readiness_raw": a.readiness_raw,
                "partial": a.partial,
                "created_at": a.created_at.isoformat() if a.created_at else None,
                "gaps": [
                    {
                        "skill_name": g.skill_name,
                        "status": g.status,
                        "importance": g.importance,
                        "user_proficiency": g.user_proficiency,
                        "required_level": g.required_level,
                        "gap_size": g.gap_size,
                        "is_critical": g.is_critical,
                    }
                    for g in (a.gaps or [])
                ],
            }
        )
    return out


@router.get("/{analysis_id}", response_model=ResponseEnvelope[AnalysisResponse])
async def get_analysis(
    analysis_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    stmt = (
        select(Analysis)
        .where(
            Analysis.id == analysis_id,
            Analysis.user_id == user.id,
            Analysis.tenant_id == user.tenant_id,
        )
        .options(selectinload(Analysis.gaps), selectinload(Analysis.roadmap_items))
    )
    res = await db.execute(stmt)
    analysis = res.scalar_one_or_none()
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis snapshot not found")

    resp_data = AnalysisResponse(
        analysis_id=analysis.id,
        scoring_version=analysis.scoring_version,
        skill_coverage=_dim_from_dict(None, analysis.skill_coverage, "SKILL_COVERAGE_EVALUATED"),
        critical_coverage=_dim_from_dict(None, analysis.critical_coverage, "CRITICAL_REQUIREMENTS_EVALUATED"),
        semantic_alignment=_dim_from_dict(None, analysis.semantic_alignment, "SEMANTIC_ALIGNMENT_EVALUATED"),
        experience=_dim_from_dict(None, analysis.experience_score, "EXPERIENCE_DATES_VERIFIED"),
        market=_dim_from_dict(None, analysis.market_score, "MARKET_BENCHMARK_DEMAND"),
        weights=analysis.weights or {},
        effective_weights=analysis.effective_weights or {},
        partial=analysis.partial,
        readiness_raw=analysis.readiness_raw,
        readiness_calibrated=None,
        evidence_quality={
            "score": analysis.evidence_quality,
            "definition": "Heuristic quality index based on evidence spans",
        },
        disclaimer=analysis.disclaimer,
        gaps=[
            SkillGapSchema(
                skill_name=g.skill_name,
                importance=g.importance,
                required_level=g.required_level,
                user_proficiency=g.user_proficiency,
                gap_size=g.gap_size,
                status=g.status,
                is_critical=g.is_critical,
                priority=g.priority,
                reason_code=g.reason_code,
                evidence_snippet=g.evidence_snippet,
            )
            for g in analysis.gaps
        ],
        roadmap=[
            RoadmapItemSchema(
                phase=r.phase,
                phase_name=r.phase_name,
                title=r.title,
                target_skill=r.target_skill,
                rationale=r.rationale,
                prerequisites=r.prerequisites or [],
                resources=r.resources or [],
                priority=r.priority,
                completed=r.completed,
            )
            for r in analysis.roadmap_items
        ],
    )
    return ResponseEnvelope(data=resp_data)

@router.post("/{analysis_id}/simulate", response_model=ResponseEnvelope[SimulationResponse])
async def simulate_scenario(
    analysis_id: str,
    req: SimulationRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Section 3.9 & 6.9: What-If simulation.
    Validates ownership, reruns the SAME scoring function in memory
    (ZERO writes, original analysis untouched).
    c_i = 0 stays 0.
    """
    if analysis_id in ("latest", "current"):
        stmt = (
            select(Analysis)
            .where(Analysis.user_id == user.id, Analysis.tenant_id == user.tenant_id)
            .options(selectinload(Analysis.gaps))
            .order_by(Analysis.created_at.desc())
            .limit(1)
        )
    else:
        stmt = (
            select(Analysis)
            .where(
                Analysis.id == analysis_id,
                Analysis.user_id == user.id,
                Analysis.tenant_id == user.tenant_id,
            )
            .options(selectinload(Analysis.gaps))
        )
    res = await db.execute(stmt)
    analysis = res.scalar_one_or_none()
    if not analysis:
        raise HTTPException(status_code=404, detail="No active analysis snapshot found to simulate.")

    # Fetch original resume skills
    stmt_res = (
        select(Resume)
        .where(Resume.id == analysis.resume_id)
        .options(selectinload(Resume.skills))
    )
    res_r = await db.execute(stmt_res)
    resume = res_r.scalar_one_or_none()

    # Fetch original job requirements
    stmt_job = (
        select(Job)
        .where(Job.id == analysis.job_id)
        .options(selectinload(Job.requirements))
    )
    res_j = await db.execute(stmt_job)
    job = res_j.scalar_one_or_none()

    if not resume or not job:
        raise HTTPException(status_code=400, detail="Linked resume or job missing")

    # Build base proficiencies from resume skills
    proficiencies = {s.skill_name: s.self_proficiency for s in resume.skills}

    # Support both overrides list and proficiencies dict
    active_overrides = list(req.overrides) if req.overrides else []
    if req.proficiencies:
        for k, v in req.proficiencies.items():
            active_overrides.append(SkillOverride(skill_name=k, proficiency=float(v)))

    # Apply simulation overrides
    affected_skills = []
    for override in active_overrides:
        proficiencies[override.skill_name] = float(override.proficiency)
        affected_skills.append(override.skill_name)

    extracted_skills_data = [
        {"skill_name": s.skill_name, "section": s.section}
        for s in resume.skills
        if s.review_status != "rejected"
    ]
    base_skill_lowers = {s["skill_name"].strip().lower() for s in extracted_skills_data}
    acquired_skills = []
    for raw_acq in (req.acquired_skills or []):
        clean_acq = str(raw_acq).strip()
        if not clean_acq:
            continue
        acquired_skills.append(clean_acq)
        if clean_acq.lower() not in base_skill_lowers:
            extracted_skills_data.append({"skill_name": clean_acq, "section": "hypothetical"})
            base_skill_lowers.add(clean_acq.lower())
        if clean_acq not in proficiencies:
            proficiencies[clean_acq] = 75.0
        if clean_acq not in affected_skills:
            affected_skills.append(clean_acq)

    job_reqs_data = [
        {
            "skill_name": r.skill_name,
            "importance": r.importance,
            "expected_level": r.expected_level,
        }
        for r in job.requirements
    ]

    prof_res = await db.execute(
        select(CandidateProfile).where(
            CandidateProfile.user_id == user.id,
            CandidateProfile.tenant_id == user.tenant_id,
        )
    )
    cand_profile = prof_res.scalar_one_or_none()
    cand_years = (
        cand_profile.experience_years
        if (cand_profile and cand_profile.experience_years is not None)
        else estimate_candidate_years(resume.raw_text, resume.parsed_sections or {})
    )

    # Re-run scoring in memory using the EXACT same scoring engine and real market/experience context
    market_ctx = await compute_skill_demand_context(db, role_query=job.title)
    sim_scores = scoring_engine.compute_scores(
        candidate_skills=extracted_skills_data,
        job_requirements=job_reqs_data,
        proficiencies=proficiencies,
        candidate_years=cand_years,
        job_years_required=job.years_required,
        market_data=market_ctx,
        extraction_quality=resume.extraction_quality,
    )

    def _safe_delta(a: Optional[float], b: Optional[float]) -> Optional[float]:
        if a is None or b is None:
            return None
        return round(float(a) - float(b), 2)

    current_r = analysis.readiness_raw
    sim_r = sim_scores.get("readiness_raw")
    delta = _safe_delta(sim_r, current_r)

    per_dimension_deltas = {
        "skill_coverage": _safe_delta(sim_scores["skill_coverage"]["value"], analysis.skill_coverage),
        "critical_coverage": _safe_delta(sim_scores["critical_coverage"]["value"], analysis.critical_coverage),
        "semantic_alignment": _safe_delta(sim_scores["semantic_alignment"]["value"], analysis.semantic_alignment),
        "experience": _safe_delta(sim_scores["experience"]["value"], analysis.experience_score),
        "market": _safe_delta(sim_scores["market"]["value"], analysis.market_score),
    }

    old_non_matched = {
        g.skill_name.strip().lower()
        for g in (analysis.gaps or [])
        if str(g.status or "").upper() != "MATCHED"
    }
    newly_covered: List[str] = []
    remaining_gaps: List[str] = []
    for g in sim_scores.get("gaps") or []:
        st = str(g.get("status") or "").upper()
        name = g.get("skill_name") or ""
        if st == "MATCHED" and name.strip().lower() in old_non_matched:
            newly_covered.append(name)
        elif st != "MATCHED":
            remaining_gaps.append(name)

    assumptions: List[str] = ["In-memory simulation only; saved Resume and Analysis records remain unchanged."]
    if req.overrides or req.proficiencies:
        assumptions.append("Proficiency adjustments modify effective credit only for skills with existing evidence (c_i > 0 invariant).")
    if acquired_skills:
        assumptions.append(f"Hypothetically assumed candidate acquires: {', '.join(acquired_skills)}.")
    unavailable_dims = [
        k for k in ("skill_coverage", "critical_coverage", "semantic_alignment", "experience", "market")
        if sim_scores.get(k, {}).get("status") != "available"
    ]

    top_impact = []
    for s_name in affected_skills:
        top_impact.append({
            "skill_name": s_name,
            "new_proficiency": proficiencies.get(s_name, 75.0),
            "impact_delta": delta,
        })

    def _round_dim(v: Optional[float]) -> Optional[int]:
        return round(v) if v is not None else None

    sim_dims = [
        {"label": "Skill Coverage", "short": "Skills", "value": _round_dim(sim_scores["skill_coverage"]["value"]), "status": sim_scores["skill_coverage"]["status"], "weight": 35, "color": "#2E5BFF"},
        {"label": "Critical Coverage", "short": "Critical", "value": _round_dim(sim_scores["critical_coverage"]["value"]), "status": sim_scores["critical_coverage"]["status"], "weight": 30, "color": "#00DFC1"},
        {"label": "Semantic Match", "short": "Semantic", "value": _round_dim(sim_scores["semantic_alignment"]["value"]), "status": sim_scores["semantic_alignment"]["status"], "weight": 15, "color": "#D0BCFF"},
        {"label": "Experience Fit", "short": "Experience", "value": _round_dim(sim_scores["experience"]["value"]), "status": sim_scores["experience"]["status"], "weight": 10, "color": "#F5B544"},
        {"label": "Market Alignment", "short": "Market", "value": _round_dim(sim_scores["market"]["value"]), "status": sim_scores["market"]["status"], "weight": 10, "color": "#49FCDD"},
    ]
    top_skill = affected_skills[0] if affected_skills else None

    resp = SimulationResponse(
        current_readiness=current_r,
        simulated_readiness=sim_r,
        delta=delta,
        per_dimension_deltas=per_dimension_deltas,
        affected_skills=affected_skills,
        acquired_skills=acquired_skills,
        newly_covered_requirements=newly_covered,
        remaining_gaps=remaining_gaps,
        assumptions=assumptions,
        unavailable_dimensions=unavailable_dims,
        scoring_version=sim_scores.get("scoring_version", settings.SCORING_VERSION),
        top_impact_skills=top_impact,
        hypothetical=True,
        overall_readiness=sim_r,
        score=sim_r,
        highest_impact_skill=top_skill,
        dimensions=sim_dims,
        illustrative=True,
    )
    return ResponseEnvelope(data=resp)


class SaveScenarioRequest(BaseModel):
    name: str
    scenario_type: str = "skill_upgrade"
    strategy_mode: Optional[str] = None
    overrides: List[Dict[str, Any]] = []
    acquired_skills: List[str] = []
    baseline_readiness: Optional[float] = None
    simulated_readiness: Optional[float] = None
    delta: Optional[float] = None
    dimensions_snapshot: List[Dict[str, Any]] = []
    assumptions: List[str] = []


class ScenarioRenameRequest(BaseModel):
    name: str


class ScenarioCompareRequest(BaseModel):
    scenario_ids: List[str]


class StrategyOptimizeRequest(BaseModel):
    strategy_mode: str = "foundational_first"
    weekly_hours: int = 8
    horizon_weeks: int = 6


@router.get("/{analysis_id}/scenarios")
async def list_saved_scenarios(
    analysis_id: str,
    include_deleted: bool = False,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    await ensure_tenant_rls(db, user.tenant_id)
    stmt = select(SimulationScenario).where(
        SimulationScenario.analysis_id == analysis_id,
        SimulationScenario.user_id == user.id,
        SimulationScenario.tenant_id == user.tenant_id,
    )
    if not include_deleted:
        stmt = stmt.where(SimulationScenario.is_deleted == False)
    stmt = stmt.order_by(SimulationScenario.created_at.desc())
    rows = (await db.execute(stmt)).scalars().all()
    return [
        {
            "id": s.id,
            "analysis_id": s.analysis_id,
            "name": s.name,
            "scenario_type": s.scenario_type or "skill_upgrade",
            "strategy_mode": s.strategy_mode,
            "is_deleted": bool(s.is_deleted),
            "overrides": s.overrides or [],
            "baseline_readiness": s.baseline_readiness,
            "simulated_readiness": s.simulated_readiness,
            "delta": s.delta,
            "dimensions_snapshot": s.dimensions_snapshot or [],
            "assumptions": s.assumptions or [],
            "scoring_version": s.scoring_version,
            "created_at": s.created_at.isoformat() if s.created_at else None,
        }
        for s in rows
    ]


@router.post("/{analysis_id}/scenarios")
async def save_simulation_scenario(
    analysis_id: str,
    req: SaveScenarioRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    await ensure_tenant_rls(db, user.tenant_id)
    analysis = (
        await db.execute(
            select(Analysis).where(
                Analysis.id == analysis_id,
                Analysis.user_id == user.id,
                Analysis.tenant_id == user.tenant_id,
            )
        )
    ).scalar_one_or_none()
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis not found")

    scenario = SimulationScenario(
        tenant_id=user.tenant_id,
        user_id=user.id,
        analysis_id=analysis.id,
        name=req.name.strip() or "What-If Scenario",
        scenario_type=req.scenario_type or "skill_upgrade",
        strategy_mode=req.strategy_mode,
        overrides=req.overrides + [{"acquired_skills": req.acquired_skills}] if req.acquired_skills else req.overrides,
        baseline_readiness=req.baseline_readiness,
        simulated_readiness=req.simulated_readiness,
        delta=req.delta,
        dimensions_snapshot=req.dimensions_snapshot,
        assumptions=req.assumptions,
        scoring_version=analysis.scoring_version or settings.SCORING_VERSION,
    )
    db.add(scenario)
    await db.flush()
    out = {
        "id": scenario.id,
        "analysis_id": scenario.analysis_id,
        "name": scenario.name,
        "scenario_type": scenario.scenario_type,
        "strategy_mode": scenario.strategy_mode,
        "is_deleted": False,
        "overrides": scenario.overrides,
        "baseline_readiness": scenario.baseline_readiness,
        "simulated_readiness": scenario.simulated_readiness,
        "delta": scenario.delta,
        "dimensions_snapshot": scenario.dimensions_snapshot,
        "assumptions": scenario.assumptions,
        "scoring_version": scenario.scoring_version,
        "created_at": scenario.created_at.isoformat() if scenario.created_at else None,
    }
    await ensure_tenant_rls(db, user.tenant_id)
    await db.commit()
    return out


@router.get("/{analysis_id}/scenarios/compare")
async def compare_all_saved_scenarios_for_analysis(
    analysis_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    await ensure_tenant_rls(db, user.tenant_id)
    stmt_an = select(Analysis).where(
        Analysis.id == analysis_id,
        Analysis.user_id == user.id,
        Analysis.tenant_id == user.tenant_id,
    )
    analysis = (await db.execute(stmt_an)).scalar_one_or_none()

    stmt = select(SimulationScenario).where(
        SimulationScenario.analysis_id == analysis_id,
        SimulationScenario.user_id == user.id,
        SimulationScenario.tenant_id == user.tenant_id,
        SimulationScenario.is_deleted == False,
    ).order_by(SimulationScenario.created_at.desc())
    rows = (await db.execute(stmt)).scalars().all()

    compared = []
    for s in rows:
        compared.append({
            "id": s.id,
            "analysis_id": s.analysis_id,
            "name": s.name,
            "scenario_type": s.scenario_type or "skill_upgrade",
            "strategy_mode": s.strategy_mode,
            "baseline_readiness": s.baseline_readiness,
            "simulated_readiness": s.simulated_readiness,
            "delta": s.delta,
            "overrides": s.overrides or [],
            "override_count": len(s.overrides or []),
            "scoring_version": s.scoring_version,
            "assumptions": s.assumptions or [],
            "hypothetical": True,
            "created_at": s.created_at.isoformat() if s.created_at else None,
        })
    return {
        "analysis_id": analysis_id,
        "baseline_readiness": analysis.readiness_raw if analysis else None,
        "scenarios": compared,
    }


@router.post("/scenarios/compare")
async def compare_scenarios_endpoint(
    req: ScenarioCompareRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    from app.services.scenario_service import compare_saved_scenarios

    return await compare_saved_scenarios(db, user, req.scenario_ids)


@router.patch("/scenarios/{scenario_id}")
async def rename_scenario_endpoint(
    scenario_id: str,
    req: ScenarioRenameRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    await ensure_tenant_rls(db, user.tenant_id)
    sc = (
        await db.execute(
            select(SimulationScenario).where(
                SimulationScenario.id == scenario_id,
                SimulationScenario.user_id == user.id,
                SimulationScenario.tenant_id == user.tenant_id,
            )
        )
    ).scalar_one_or_none()
    if not sc:
        raise HTTPException(status_code=404, detail="Scenario not found")
    sc.name = req.name.strip() or sc.name
    sc.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return {"id": sc.id, "name": sc.name, "is_deleted": bool(sc.is_deleted)}


@router.delete("/scenarios/{scenario_id}")
async def soft_delete_scenario_endpoint(
    scenario_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    await ensure_tenant_rls(db, user.tenant_id)
    sc = (
        await db.execute(
            select(SimulationScenario).where(
                SimulationScenario.id == scenario_id,
                SimulationScenario.user_id == user.id,
                SimulationScenario.tenant_id == user.tenant_id,
            )
        )
    ).scalar_one_or_none()
    if not sc:
        raise HTTPException(status_code=404, detail="Scenario not found")
    sc.is_deleted = True
    sc.deleted_at = datetime.now(timezone.utc)
    sc.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return {"id": sc.id, "is_deleted": True}


@router.post("/scenarios/{scenario_id}/restore")
async def restore_scenario_endpoint(
    scenario_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    await ensure_tenant_rls(db, user.tenant_id)
    sc = (
        await db.execute(
            select(SimulationScenario).where(
                SimulationScenario.id == scenario_id,
                SimulationScenario.user_id == user.id,
                SimulationScenario.tenant_id == user.tenant_id,
            )
        )
    ).scalar_one_or_none()
    if not sc:
        raise HTTPException(status_code=404, detail="Scenario not found")
    sc.is_deleted = False
    sc.deleted_at = None
    sc.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return {"id": sc.id, "is_deleted": False, "name": sc.name}


@router.post("/{analysis_id}/strategy/optimize")
async def optimize_analysis_strategy(
    analysis_id: str,
    req: StrategyOptimizeRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    from app.services.scenario_service import optimize_learning_sequence

    await ensure_tenant_rls(db, user.tenant_id)
    stmt = (
        select(Analysis)
        .where(Analysis.user_id == user.id, Analysis.tenant_id == user.tenant_id)
        .options(selectinload(Analysis.gaps), selectinload(Analysis.roadmap_items))
    )
    if analysis_id in ("latest", "current"):
        stmt = stmt.order_by(Analysis.created_at.desc()).limit(1)
    else:
        stmt = stmt.where(Analysis.id == analysis_id)
    analysis = (await db.execute(stmt)).scalar_one_or_none()
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis not found")

    gaps_payload = [
        {
            "skill_name": g.skill_name,
            "canonical_id": g.skill_name,
            "status": g.status,
            "priority": g.priority,
        }
        for g in (analysis.gaps or [])
    ]
    effort_map = {
        (rm.target_skill or "").strip().lower(): int(rm.estimated_hours)
        for rm in (analysis.roadmap_items or [])
        if rm.estimated_hours
    }
    return optimize_learning_sequence(
        gaps_payload,
        strategy_mode=req.strategy_mode,
        weekly_hours=req.weekly_hours,
        horizon_weeks=req.horizon_weeks,
        known_effort_hours=effort_map,
    )


scenarios_router = APIRouter(prefix="/scenarios", tags=["Scenarios"])

@scenarios_router.patch("/{scenario_id}")
async def top_rename_scenario(
    scenario_id: str,
    req: ScenarioRenameRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await rename_scenario_endpoint(scenario_id, req, user, db)

@scenarios_router.delete("/{scenario_id}")
async def top_soft_delete_scenario(
    scenario_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await soft_delete_scenario_endpoint(scenario_id, user, db)

@scenarios_router.post("/{scenario_id}/restore")
async def top_restore_scenario(
    scenario_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await restore_scenario_endpoint(scenario_id, user, db)


