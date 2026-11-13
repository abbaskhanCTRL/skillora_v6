"""Learning Ecosystem Integration router (Task F)."""
from __future__ import annotations

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.models import User
from app.services.learning_resource_service import (
    add_user_learning_resource,
    list_and_match_learning_resources,
    record_resource_progress,
    verify_learning_resource_link,
)

router = APIRouter(prefix="/resources", tags=["Learning Ecosystem"])


class CreateUserLearningResourceRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=220)
    provider: str = Field(..., min_length=2, max_length=120)
    subject: str = Field(..., min_length=2, max_length=120)
    url: str = Field(..., min_length=8, max_length=512)
    canonical_skills: List[str] = Field(default_factory=list)
    difficulty: str = "intermediate"
    resource_type: str = "user_supplied_link"
    pricing_status: str = "unknown"
    language: str = "en"


class ResourceProgressRequest(BaseModel):
    status: str = Field(..., pattern="^(not_started|in_progress|completed)$")
    roadmap_item_id: Optional[str] = None
    notes: Optional[str] = None


@router.get("")
@router.get("/")
async def get_learning_resources(
    skill: Optional[str] = Query(default=None),
    difficulty: Optional[str] = Query(default=None),
    language: Optional[str] = Query(default=None),
    resource_type: Optional[str] = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """List verified curated and tenant-supplied learning resources with gap-aware explanations."""
    return await list_and_match_learning_resources(
        db,
        user,
        skill=skill,
        difficulty=difficulty,
        language=language,
        resource_type=resource_type,
    )


@router.post("/user", status_code=201)
async def create_user_resource(
    req: CreateUserLearningResourceRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Add a candidate-supplied external learning link scoped cleanly to tenant."""
    try:
        return await add_user_learning_resource(
            db,
            user,
            title=req.title,
            provider=req.provider,
            subject=req.subject,
            url=req.url,
            canonical_skills=req.canonical_skills,
            difficulty=req.difficulty,
            resource_type=req.resource_type,
            pricing_status=req.pricing_status,
            language=req.language,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/{resource_id}/verify-link")
async def verify_resource_link(
    resource_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Perform safe HTTP HEAD verification of a learning resource link without fabricating availability."""
    try:
        return await verify_learning_resource_link(db, user, resource_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/{resource_id}/progress")
async def update_resource_progress(
    resource_id: str,
    req: ResourceProgressRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Persist candidate-reported completion status (`completion_source='user_reported'`)."""
    try:
        return await record_resource_progress(
            db,
            user,
            resource_id,
            status_val=req.status,
            roadmap_item_id=req.roadmap_item_id,
            notes=req.notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

