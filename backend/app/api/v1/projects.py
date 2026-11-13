from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.models import User
from app.services.project_service import get_project_recommendations, upsert_project_progress

router = APIRouter(prefix="/projects", tags=["Project Recommendations"])


class ProjectSaveRequest(BaseModel):
    analysis_id: Optional[str] = None
    status: str = "saved"
    notes: Optional[str] = None


class ProjectProgressRequest(BaseModel):
    status: str
    analysis_id: Optional[str] = None
    evidence_text: Optional[str] = None
    evidence_url: Optional[str] = None
    notes: Optional[str] = None


@router.get("")
@router.get("/")
@router.get("/recommendations")
async def list_project_recommendations(
    analysis_id: Optional[str] = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Return gap-driven portfolio project recommendations with persisted progress."""
    return await get_project_recommendations(db, user, analysis_id=analysis_id)


@router.post("/{project_id}/save")
async def save_project_bookmark(
    project_id: str,
    req: Optional[ProjectSaveRequest] = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Save or start a curated project without claiming verified skill proficiency."""
    body = req or ProjectSaveRequest()
    return await upsert_project_progress(
        db,
        user,
        project_id=project_id,
        status_val=body.status,
        analysis_id=body.analysis_id,
        notes=body.notes,
    )


@router.patch("/{project_id}/progress")
async def update_project_progress(
    project_id: str,
    req: ProjectProgressRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Update project status and attach portfolio evidence/artifacts (project_evidence)."""
    return await upsert_project_progress(
        db,
        user,
        project_id=project_id,
        status_val=req.status,
        analysis_id=req.analysis_id,
        evidence_text=req.evidence_text,
        evidence_url=req.evidence_url,
        notes=req.notes,
    )

