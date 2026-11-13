from typing import Any, Dict, List
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.models import User
from app.services.recommendation_service import build_role_recommendations

router = APIRouter(prefix="/recommendations", tags=["Role Recommendations"])


@router.get("")
@router.get("/")
async def get_recommendations(
    limit: int = Query(default=10, ge=1, le=25),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    """Return real ScoringEngine-evaluated role and transition recommendations."""
    result = await build_role_recommendations(db, user, limit=limit)
    return result["recommendations"]


@router.get("/transitions")
async def get_career_transitions(
    limit: int = Query(default=12, ge=1, le=25),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Return full career transition intelligence payload with honest empty state when no evidence exists."""
    return await build_role_recommendations(db, user, limit=limit)
