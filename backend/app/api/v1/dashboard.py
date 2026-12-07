from typing import Any, Dict, List
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.models import User, Analysis, CandidateSkill
from app.services.pipeline_service import get_candidate_matched_jobs

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])

INITIAL_DIMENSIONS = [
    {"label": "Skill Coverage", "short": "Skills", "value": 0, "weight": 35, "color": "#2E5BFF"},
    {"label": "Critical Coverage", "short": "Critical", "value": 0, "weight": 30, "color": "#00DFC1"},
    {"label": "Semantic Match", "short": "Semantic", "value": 0, "weight": 15, "color": "#D0BCFF"},
    {"label": "Experience Fit", "short": "Experience", "value": 0, "weight": 10, "color": "#F5B544"},
    {"label": "Market Alignment", "short": "Market", "value": 0, "weight": 10, "color": "#49FCDD"},
]

@router.get("")
@router.get("/")
async def get_dashboard(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    latest_analysis = None
    skill_names: List[str] = []

    # 1. Fetch authenticated user's active analysis snapshot and extracted skills
    stmt_analysis = (
        select(Analysis)
        .where(Analysis.user_id == user.id, Analysis.tenant_id == user.tenant_id)
        .options(selectinload(Analysis.gaps), selectinload(Analysis.roadmap_items))
        .order_by(Analysis.created_at.desc())
        .limit(1)
    )
    res_analysis = await db.execute(stmt_analysis)
    latest_analysis = res_analysis.scalars().first()

    # Check candidate skills
    stmt_skills = select(CandidateSkill).where(
        CandidateSkill.user_id == user.id,
        CandidateSkill.tenant_id == user.tenant_id,
    )
    res_skills = await db.execute(stmt_skills)
    cand_skills = res_skills.scalars().all()
    if cand_skills:
        skill_names = [s.skill_name for s in cand_skills if s.review_status != "rejected"]

    # 2. Query hybrid-ranked matching jobs from PostgreSQL
    jobs_list = await get_candidate_matched_jobs(skill_names, db, limit=6, tenant_id=user.tenant_id)

    # 3. Build dashboard payload from real uploaded resume calculation or initial zero state
    if latest_analysis:
        overall = round(latest_analysis.readiness_raw) if latest_analysis.readiness_raw is not None else None
        dimensions = [
            {"label": "Skill Coverage", "short": "Skills", "value": round(latest_analysis.skill_coverage) if latest_analysis.skill_coverage is not None else None, "status": "available" if latest_analysis.skill_coverage is not None else "unavailable", "weight": 35, "color": "#2E5BFF"},
            {"label": "Critical Coverage", "short": "Critical", "value": round(latest_analysis.critical_coverage) if latest_analysis.critical_coverage is not None else None, "status": "available" if latest_analysis.critical_coverage is not None else "unavailable", "weight": 30, "color": "#00DFC1"},
            {"label": "Semantic Match", "short": "Semantic", "value": round(latest_analysis.semantic_alignment) if latest_analysis.semantic_alignment is not None else None, "status": "available" if latest_analysis.semantic_alignment is not None else "unavailable", "weight": 15, "color": "#D0BCFF"},
            {"label": "Experience Fit", "short": "Experience", "value": round(latest_analysis.experience_score) if latest_analysis.experience_score is not None else None, "status": "available" if latest_analysis.experience_score is not None else "unavailable", "weight": 10, "color": "#F5B544"},
            {"label": "Market Alignment", "short": "Market", "value": round(latest_analysis.market_score) if latest_analysis.market_score is not None else None, "status": "available" if latest_analysis.market_score is not None else "unavailable", "weight": 10, "color": "#49FCDD"},
        ]
        def _classify_criticality(g) -> str:
            if g.is_critical:
                return "Critical"
            imp = (g.importance or "").lower()
            if imp == "optional":
                return "Optional"
            if imp == "preferred":
                return "Moderate"
            p = float(g.priority or 0.0)
            if p >= 0.7:
                return "High"
            if p >= 0.4:
                return "Moderate"
            return "Low"

        gaps_list = [
            {
                "name": g.skill_name,
                "level": round(g.user_proficiency * 100 if g.user_proficiency <= 1.0 else g.user_proficiency),
                "required": round(g.required_level * 100 if g.required_level <= 1.0 else g.required_level),
                "category": "Technical",
                "evidence": g.evidence_snippet or "Identified gap",
                "criticality": _classify_criticality(g),
                "reason_code": g.reason_code,
                "explanation": f"Gap size of {round(g.gap_size * 100 if g.gap_size <= 1.0 else g.gap_size)}% against target role requirement",
                "status": g.status,
            }
            for g in latest_analysis.gaps
        ]
        roadmap_completed = sum(1 for r in latest_analysis.roadmap_items if r.completed)
        roadmap_total = len(latest_analysis.roadmap_items)
        skill_count = len(skill_names)
    else:
        # Zero/Initial State before user uploads a resume (Zero placeholder data)
        overall = 0
        dimensions = INITIAL_DIMENSIONS
        gaps_list = []
        roadmap_completed = 0
        roadmap_total = 0
        skill_count = 0

    return {
        "overall_readiness": overall,
        "overall": overall,
        "dimensions": dimensions,
        "readiness": dimensions,
        "skills": gaps_list,
        "top_gaps": gaps_list[:4],
        "best_fit_roles": jobs_list[:3],
        "jobs": jobs_list[:3],
        "skill_count": skill_count,
        "roadmap_progress": {"completed": roadmap_completed, "total": roadmap_total},
    }

