"""User Feedback API for extraction, matching, recommendation, roadmap, and Copilot quality review."""
from __future__ import annotations

import uuid
from typing import Any, Dict, List, Optional

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.rbac import require_permission
from app.models.models import AuditLog, User, UserFeedback
from app.services.profile_service import ensure_tenant_rls

router = APIRouter(prefix="/feedback", tags=["Feedback"])

ALLOWED_TARGET_TYPES = frozenset(
    {
        "extraction",
        "recommendation",
        "matching",
        "copilot",
        "roadmap",
        "pathway",
        "portfolio",
        "resource",
        "market",
        "assessment",
    }
)
ALLOWED_CATEGORIES = frozenset({"false_positive", "missing_skill", "helpful", "inaccurate", "other"})
ALLOWED_REVIEW_STATUSES = frozenset({"pending_review", "triaged", "accepted_backlog", "resolved", "dismissed"})
ALLOWED_SEVERITIES = frozenset({"low", "medium", "high", "critical"})


class FeedbackCreateRequest(BaseModel):
    target_type: str = Field(..., min_length=3, max_length=50)
    target_id: Optional[str] = Field(default=None, max_length=80)
    rating: int = Field(..., ge=1, le=5)
    category: str = Field(default="quality", max_length=60)
    comment: Optional[str] = Field(default=None, max_length=1000)


@router.post("", status_code=status.HTTP_201_CREATED)
@router.post("/", status_code=status.HTTP_201_CREATED)
async def submit_feedback(
    req: FeedbackCreateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """
    Persists candidate/reviewer feedback as `pending_review` under Class C RLS.
    Strictly review-only: never mutates global taxonomy automatically.
    """
    t_type = req.target_type.strip().lower()
    if t_type not in ALLOWED_TARGET_TYPES:
        raise HTTPException(
            status_code=422,
            detail=f"target_type must be one of: {', '.join(sorted(ALLOWED_TARGET_TYPES))}",
        )
    cat = req.category.strip().lower()
    if cat not in ALLOWED_CATEGORIES and cat != "quality":
        cat = "other"

    await ensure_tenant_rls(db, user.tenant_id)
    fb = UserFeedback(
        id=str(uuid.uuid4()),
        tenant_id=user.tenant_id,
        user_id=user.id,
        target_type=t_type,
        target_id=(req.target_id or "").strip() or None,
        rating=int(req.rating),
        category=cat,
        comment=(req.comment or "").strip() or None,
        review_status="pending_review",
    )
    db.add(fb)
    db.add(
        AuditLog(
            tenant_id=user.tenant_id,
            user_id=user.id,
            action="USER_FEEDBACK_SUBMITTED",
            resource_type="user_feedback",
            resource_id=fb.id,
        )
    )
    await db.commit()
    return {
        "id": fb.id,
        "target_type": fb.target_type,
        "target_id": fb.target_id,
        "rating": fb.rating,
        "category": fb.category,
        "review_status": fb.review_status,
        "created_at": fb.created_at.isoformat() if fb.created_at else None,
        "note": "Saved for human governance review; global taxonomy is never modified automatically.",
    }


@router.get("")
@router.get("/")
async def list_my_feedback(
    limit: int = Query(default=25, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    await ensure_tenant_rls(db, user.tenant_id)
    rows = (
        await db.execute(
            select(UserFeedback)
            .where(UserFeedback.tenant_id == user.tenant_id, UserFeedback.user_id == user.id)
            .order_by(UserFeedback.created_at.desc())
            .limit(limit)
        )
    ).scalars().all()
    return [
        {
            "id": r.id,
            "target_type": r.target_type,
            "target_id": r.target_id,
            "rating": r.rating,
            "category": r.category,
            "comment": r.comment,
            "review_status": r.review_status,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


class FeedbackTriageRequest(BaseModel):
    review_status: str = Field(..., min_length=3, max_length=30)
    severity: Optional[str] = Field(default=None, max_length=20)
    priority_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    duplicate_of_id: Optional[str] = Field(default=None, max_length=36)
    bug_reference: Optional[str] = Field(default=None, max_length=100)
    resolution_note: Optional[str] = Field(default=None, max_length=1000)


def _serialize_triage_item(r: UserFeedback) -> Dict[str, Any]:
    return {
        "id": r.id,
        "target_type": r.target_type,
        "target_id": r.target_id,
        "rating": r.rating,
        "category": r.category,
        "comment": r.comment,
        "review_status": r.review_status,
        "severity": r.severity,
        "priority_score": r.priority_score,
        "duplicate_of_id": r.duplicate_of_id,
        "bug_reference": r.bug_reference,
        "resolution_note": r.resolution_note,
        "reviewed_by": r.reviewed_by,
        "reviewed_at": r.reviewed_at.isoformat() if r.reviewed_at else None,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


@router.get("/review-queue")
async def list_feedback_review_queue(
    limit: int = Query(default=50, ge=1, le=200),
    _admin: User = Depends(require_permission("admin", "read")),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    """Admin-only view of reviewable feedback queue under tenant governance."""
    await ensure_tenant_rls(db, _admin.tenant_id)
    rows = (
        await db.execute(
            select(UserFeedback)
            .where(UserFeedback.tenant_id == _admin.tenant_id)
            .order_by(UserFeedback.created_at.desc())
            .limit(limit)
        )
    ).scalars().all()
    return [_serialize_triage_item(r) for r in rows]


@router.patch("/{feedback_id}/review")
async def review_feedback_item(
    feedback_id: str,
    req: FeedbackTriageRequest,
    admin: User = Depends(require_permission("admin", "update")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """
    Admin-only feedback triage: updates severity, priority score, deduplication link,
    bug reference, and resolution note without touching the global skill taxonomy.
    """
    status_val = req.review_status.strip().lower()
    if status_val not in ALLOWED_REVIEW_STATUSES:
        raise HTTPException(
            status_code=422,
            detail=f"review_status must be one of: {', '.join(sorted(ALLOWED_REVIEW_STATUSES))}",
        )
    sev_val = req.severity.strip().lower() if req.severity else None
    if sev_val and sev_val not in ALLOWED_SEVERITIES:
        raise HTTPException(
            status_code=422,
            detail=f"severity must be one of: {', '.join(sorted(ALLOWED_SEVERITIES))}",
        )

    await ensure_tenant_rls(db, admin.tenant_id)
    fb = (
        await db.execute(
            select(UserFeedback).where(
                UserFeedback.id == feedback_id,
                UserFeedback.tenant_id == admin.tenant_id,
            )
        )
    ).scalar_one_or_none()
    if not fb:
        raise HTTPException(status_code=404, detail="Feedback record not found")

    now = datetime.now(timezone.utc)
    fb.review_status = status_val
    if sev_val:
        fb.severity = sev_val
    if req.priority_score is not None:
        fb.priority_score = float(req.priority_score)
    if req.duplicate_of_id is not None:
        fb.duplicate_of_id = req.duplicate_of_id.strip() or None
    if req.bug_reference is not None:
        fb.bug_reference = req.bug_reference.strip() or None
    if req.resolution_note is not None:
        fb.resolution_note = req.resolution_note.strip() or None
    fb.reviewed_by = admin.id
    fb.reviewed_at = now

    db.add(
        AuditLog(
            tenant_id=admin.tenant_id,
            user_id=admin.id,
            action="USER_FEEDBACK_TRIAGED",
            resource_type="user_feedback",
            resource_id=fb.id,
        )
    )
    await db.flush()
    payload = _serialize_triage_item(fb)
    await db.commit()
    return payload


