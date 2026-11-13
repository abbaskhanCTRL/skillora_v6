"""Candidate Share Management & Consent-Based Recruiter Workspace Routes (Task E)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rbac import require_permission
from app.models.models import Job, User
from app.services.recruiter_service import (
    ADVISORY_DISCLAIMER,
    compare_shared_candidate_to_job,
    create_candidate_share,
    get_recruiter_candidate_detail,
    list_candidate_shares,
    list_recruiter_shared_candidates,
    revoke_candidate_share,
    save_recruiter_review_note,
)

shares_router = APIRouter(prefix="/shares", tags=["Candidate Sharing"])
recruiter_router = APIRouter(prefix="/recruiter", tags=["Recruiter Workspace"])


class CreateShareRequest(BaseModel):
    recruiter_email: str = Field(..., min_length=3, max_length=255)
    shared_resources: List[str] = Field(default_factory=lambda: ["passport", "skills", "analyses", "gaps"])
    expires_in_days: int = Field(default=30, ge=1, le=180)
    notes: Optional[str] = Field(None, max_length=500)


class RecruiterCompareRequest(BaseModel):
    share_id: str
    job_id: str


class RecruiterReviewNoteRequest(BaseModel):
    job_id: Optional[str] = None
    advisory_summary: str = Field(..., min_length=3, max_length=1500)
    interview_focus: List[str] = Field(default_factory=list)
    notes: Optional[str] = Field(None, max_length=2000)


@shares_router.post("", status_code=201)
@shares_router.post("/", status_code=201)
async def create_share(
    req: CreateShareRequest,
    user: User = Depends(require_permission("shares", "create")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    created = await create_candidate_share(
        db,
        user,
        recruiter_email=req.recruiter_email,
        shared_resources=req.shared_resources,
        expires_in_days=req.expires_in_days,
        notes=req.notes,
    )
    return {"data": created, **created}


@shares_router.get("")
@shares_router.get("/")
async def get_my_shares(
    user: User = Depends(require_permission("shares", "read")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    items = await list_candidate_shares(db, user)
    return {"data": items, "shares": items}


@shares_router.post("/{share_id}/revoke")
@shares_router.delete("/{share_id}")
async def revoke_share(
    share_id: str,
    user: User = Depends(require_permission("shares", "revoke")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    updated = await revoke_candidate_share(db, user, share_id)
    return {"data": updated, **updated}


@recruiter_router.get("/candidates")
async def recruiter_list_candidates(
    user: User = Depends(require_permission("recruiter", "read")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    items = await list_recruiter_shared_candidates(db, user)
    payload = {
        "candidates": items,
        "count": len(items),
        "advisory_only": True,
        "disclaimer": ADVISORY_DISCLAIMER,
    }
    return {"data": payload, **payload}


@recruiter_router.get("/candidates/{share_id}")
async def recruiter_get_candidate(
    share_id: str,
    user: User = Depends(require_permission("recruiter", "read")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    detail = await get_recruiter_candidate_detail(db, user, share_id)
    return {"data": detail, **detail}


@recruiter_router.get("/jobs")
async def recruiter_list_jobs(
    limit: int = Query(30, ge=1, le=100),
    user: User = Depends(require_permission("recruiter", "read")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, true)"),
        {"tid": str(user.tenant_id)},
    )
    rows = (
        await db.execute(select(Job).order_by(Job.created_at.desc()).limit(limit))
    ).scalars().all()
    jobs = [
        {
            "id": j.id,
            "title": j.title,
            "company": j.company,
            "location": j.location,
            "years_required": j.years_required,
            "data_provenance": j.data_provenance,
            "is_synthetic": (getattr(j, "data_provenance", None) == "synthetic"),
        }
        for j in rows
    ]
    return {"data": jobs, "jobs": jobs}


@recruiter_router.post("/compare")
async def recruiter_compare_candidate(
    req: RecruiterCompareRequest,
    user: User = Depends(require_permission("recruiter", "read")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    res = await compare_shared_candidate_to_job(
        db,
        user,
        share_id=req.share_id,
        job_id=req.job_id,
    )
    return {"data": res, **res}


@recruiter_router.post("/candidates/{share_id}/notes")
async def recruiter_add_note(
    share_id: str,
    req: RecruiterReviewNoteRequest,
    user: User = Depends(require_permission("recruiter", "create")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    res = await save_recruiter_review_note(
        db,
        user,
        share_id=share_id,
        job_id=req.job_id,
        advisory_summary=req.advisory_summary,
        interview_focus=req.interview_focus,
        notes=req.notes,
    )
    return {"data": res, **res}
