from typing import Any, Dict, List
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.models import User, Analysis

router = APIRouter(prefix="/gaps", tags=["Skill Gaps"])

@router.get("")
@router.get("/")
async def get_gaps(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> List[Dict[str, Any]]:
    stmt = (
        select(Analysis)
        .where(Analysis.user_id == user.id, Analysis.tenant_id == user.tenant_id)
        .options(selectinload(Analysis.gaps))
        .order_by(Analysis.created_at.desc())
        .limit(1)
    )
    res = await db.execute(stmt)
    latest_analysis = res.scalars().first()

    if latest_analysis and latest_analysis.gaps:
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
                "explanation": f"Gap size of {round(g.gap_size * 100 if g.gap_size <= 1.0 else g.gap_size)}% against required target level",
                "status": g.status,
            }
            for g in latest_analysis.gaps
        ]
        return gaps_list

    # Return empty list if no resume uploaded yet (no placeholder data)
    return []

