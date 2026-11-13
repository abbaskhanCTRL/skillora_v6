"""Portfolio & Project Intelligence router (Task G)."""
from __future__ import annotations

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.rbac import require_permission
from app.models.models import User
from app.services.portfolio_service import (
    add_portfolio_artifact,
    confirm_portfolio_contribution,
    list_portfolio_artifacts,
)

router = APIRouter(prefix="/portfolio", tags=["Portfolio & Project Intelligence"])


class CreatePortfolioArtifactRequest(BaseModel):
    source_type: str = Field(
        default="github_repo",
        pattern="^(github_repo|github_profile|portfolio_url|project_doc|project_docs|project_summary|demo_link|uploaded_doc)$",
    )
    title: str = Field(..., min_length=2, max_length=200)
    url: Optional[str] = Field(default=None, max_length=512)
    documentation_text: Optional[str] = None
    contribution_role: Optional[str] = Field(default=None, max_length=120)
    fetch_github: bool = True


class ConfirmPortfolioContributionRequest(BaseModel):
    contribution_role: str = Field(..., min_length=2, max_length=120)
    confirmed_skills: Optional[List[str]] = None
    shared_with_recruiters: Optional[bool] = None


@router.get("")
@router.get("/")
async def get_portfolio_artifacts(
    user: User = Depends(require_permission("portfolio", "read")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """List tenant-scoped portfolio artifacts showing separate inferred vs user-confirmed skills."""
    items = await list_portfolio_artifacts(db, user)
    return {
        "artifacts": items,
        "count": len(items),
        "policy": (
            "Inferred repository/documentation skills require explicit candidate contribution confirmation "
            "before entering confirmed records or opt-in recruiter shares."
        ),
    }


@router.post("", status_code=201)
@router.post("/", status_code=201)
async def create_portfolio_artifact(
    req: CreatePortfolioArtifactRequest,
    user: User = Depends(require_permission("portfolio", "create")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Submit a public GitHub repository, portfolio URL, or project documentation excerpt."""
    if not req.url and not (req.documentation_text and req.documentation_text.strip()):
        raise HTTPException(status_code=422, detail="Provide either a public URL or project documentation text.")
    return await add_portfolio_artifact(
        db,
        user,
        source_type=req.source_type,
        title=req.title,
        url=req.url,
        documentation_text=req.documentation_text,
        contribution_role=req.contribution_role,
        fetch_github=req.fetch_github,
    )


@router.post("/{artifact_id}/confirm")
async def confirm_artifact_contribution(
    artifact_id: str,
    req: ConfirmPortfolioContributionRequest,
    user: User = Depends(require_permission("portfolio", "update")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Confirm candidate's contribution role, verified skills, and optional recruiter visibility."""
    try:
        return await confirm_portfolio_contribution(
            db,
            user,
            artifact_id,
            contribution_role=req.contribution_role,
            confirmed_skills=req.confirmed_skills,
            shared_with_recruiters=req.shared_with_recruiters,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
