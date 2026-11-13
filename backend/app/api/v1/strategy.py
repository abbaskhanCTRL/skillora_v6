"""Personalized Career Strategy API endpoints: pathways, plan persistence, and milestones."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.models import User
from app.services.career_strategy_service import (
    create_or_update_milestone,
    generate_career_pathways,
    list_career_plans,
    save_career_plan,
)

router = APIRouter(prefix="/strategy", tags=["Career Strategy Engine"])


class CareerPlanSaveRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=180)
    pathway_id: str = Field(..., min_length=2, max_length=80)
    target_role: str = Field(..., min_length=2, max_length=180)
    stages: List[Dict[str, Any]] = Field(default_factory=list)
    assumptions: List[str] = Field(default_factory=list)
    initial_milestones: List[Dict[str, Any]] = Field(default_factory=list)
    existing_plan_id: Optional[str] = None


class MilestoneCreateRequest(BaseModel):
    plan_id: str
    title: str = Field(..., min_length=2, max_length=200)
    milestone_type: str = Field(default="learning_module", max_length=50)
    target_skill: Optional[str] = Field(default=None, max_length=120)
    linked_record_type: Optional[str] = Field(default=None, max_length=50)
    linked_record_id: Optional[str] = Field(default=None, max_length=80)
    due_date: Optional[str] = Field(default=None, max_length=30)
    notes: Optional[str] = Field(default=None, max_length=500)


class MilestoneUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=200)
    status: Optional[str] = Field(default=None, max_length=30)
    due_date: Optional[str] = Field(default=None, max_length=30)
    notes: Optional[str] = Field(default=None, max_length=500)


@router.get("/pathways")
async def get_career_pathways(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    return await generate_career_pathways(db, user)


@router.get("/plans")
async def get_career_plans(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    return await list_career_plans(db, user)


@router.post("/plans", status_code=201)
async def post_save_career_plan(
    req: CareerPlanSaveRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return await save_career_plan(
            db,
            user,
            title=req.title,
            pathway_id=req.pathway_id,
            target_role=req.target_role,
            stages=req.stages,
            assumptions=req.assumptions,
            initial_milestones=req.initial_milestones,
            existing_plan_id=req.existing_plan_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/milestones", status_code=201)
async def post_create_milestone(
    req: MilestoneCreateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return await create_or_update_milestone(
            db,
            user,
            plan_id=req.plan_id,
            title=req.title,
            milestone_type=req.milestone_type,
            target_skill=req.target_skill,
            linked_record_type=req.linked_record_type,
            linked_record_id=req.linked_record_id,
            due_date=req.due_date,
            notes=req.notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.patch("/milestones/{milestone_id}")
async def patch_update_milestone(
    milestone_id: str,
    req: MilestoneUpdateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    if req.status and req.status not in ("pending", "in_progress", "completed"):
        raise HTTPException(status_code=422, detail="status must be pending, in_progress, or completed")
    try:
        return await create_or_update_milestone(
            db,
            user,
            milestone_id=milestone_id,
            title=req.title,
            status_val=req.status,
            due_date=req.due_date,
            notes=req.notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

