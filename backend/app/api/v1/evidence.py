"""Evidence Intelligence 2.0 API endpoints: graph, provenance, conflict detection & human resolution."""
from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.models import User
from app.services.evidence_graph_service import build_evidence_graph, resolve_evidence_conflict
from app.services.longitudinal_service import (
    build_longitudinal_analytics,
    build_skill_timeline,
)

router = APIRouter(prefix="/evidence", tags=["Evidence Intelligence 2.0"])

ALLOWED_CONFLICT_STATUSES = frozenset({"pending", "kept_both", "dismissed", "needs_update"})


class ConflictResolveRequest(BaseModel):
    conflict_key: str = Field(..., min_length=4, max_length=160)
    conflict_type: str = Field(..., min_length=3, max_length=60)
    status: str = Field(..., description="pending | kept_both | dismissed | needs_update")
    resolution_note: Optional[str] = Field(default=None, max_length=500)


@router.get("/graph")
async def get_evidence_graph(
    skill: Optional[str] = Query(default=None, description="Optional skill filter for navigation"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Inspect candidate's structured evidence graph, provenance records, conflicts, and freshness."""
    return await build_evidence_graph(db, user, skill_filter=skill)


@router.get("/conflicts")
async def list_evidence_conflicts(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    graph = await build_evidence_graph(db, user)
    return {
        "conflicts": graph["conflicts"],
        "summary": graph["summary"],
        "disclaimer": graph["disclaimer"],
    }


@router.post("/conflicts/resolve")
async def post_resolve_conflict(
    req: ConflictResolveRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    choice = req.status.strip().lower()
    if choice not in ALLOWED_CONFLICT_STATUSES:
        raise HTTPException(
            status_code=422,
            detail=f"status must be one of: {', '.join(sorted(ALLOWED_CONFLICT_STATUSES))}",
        )
    return await resolve_evidence_conflict(
        db,
        user,
        conflict_key=req.conflict_key,
        conflict_type=req.conflict_type,
        status_choice=choice,
        resolution_note=req.resolution_note,
    )


@router.get("/analytics")
async def get_longitudinal_analytics(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Longitudinal progression, improving skill deltas, and cluster trajectories."""
    return await build_longitudinal_analytics(db, user)


@router.get("/timeline/{skill}")
async def get_skill_timeline(
    skill: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Chronological timeline and rubric-version-aware comparisons for a single skill."""
    return await build_skill_timeline(db, user, skill)

