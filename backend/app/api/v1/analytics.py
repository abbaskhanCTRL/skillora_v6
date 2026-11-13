"""
Phase 6 Task M: Privacy-Separated Product Usage Analytics API.

Strictly isolated from career outcomes, scoring calculations, technical telemetry,
and PII. Only records bounded non-sensitive feature/action events under Class C RLS.
"""
from __future__ import annotations

import uuid
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.models import ProductAnalyticsEvent, User
from app.services.profile_service import ensure_tenant_rls

router = APIRouter(prefix="/analytics", tags=["Product Analytics"])

ALLOWED_FEATURES = frozenset(
    {
        "overview",
        "upload",
        "evidence_graph",
        "longitudinal",
        "career_strategy",
        "simulator",
        "roadmap",
        "resources",
        "portfolio",
        "assessments",
        "passport",
        "market_observatory",
        "copilot",
        "agents",
        "integrations",
        "outcomes",
        "feedback",
    }
)

FORBIDDEN_METADATA_KEYS = frozenset(
    {
        "email",
        "phone",
        "full_name",
        "name",
        "resume_text",
        "raw_text",
        "password",
        "token",
        "secret",
        "address",
        "ssn",
    }
)


class AnalyticsEventRequest(BaseModel):
    feature: str = Field(..., min_length=2, max_length=60)
    action: str = Field(..., min_length=2, max_length=60)
    metadata: Dict[str, Any] = Field(default_factory=dict)


def _sanitize_metadata(raw: Dict[str, Any]) -> Dict[str, Any]:
    cleaned: Dict[str, Any] = {}
    for k, v in (raw or {}).items():
        key = str(k).strip().lower()[:40]
        if not key or key in FORBIDDEN_METADATA_KEYS:
            continue
        if isinstance(v, (bool, int, float)):
            cleaned[key] = v
        elif isinstance(v, str):
            cleaned[key] = v.strip()[:120]
    return cleaned


@router.post("/events", status_code=status.HTTP_201_CREATED)
async def record_product_analytics_event(
    req: AnalyticsEventRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Record a strictly non-PII product usage event separated from outcomes and telemetry."""
    feature = req.feature.strip().lower()
    if feature not in ALLOWED_FEATURES:
        raise HTTPException(
            status_code=422,
            detail=f"feature must be one of: {', '.join(sorted(ALLOWED_FEATURES))}",
        )
    action = req.action.strip().lower().replace(" ", "_")[:60]
    if not action:
        raise HTTPException(status_code=422, detail="action cannot be empty")

    safe_meta = _sanitize_metadata(req.metadata)
    await ensure_tenant_rls(db, user.tenant_id)
    ev = ProductAnalyticsEvent(
        id=str(uuid.uuid4()),
        tenant_id=user.tenant_id,
        user_id=user.id,
        feature=feature,
        action=action,
        metadata_json=safe_meta,
    )
    db.add(ev)
    await db.flush()
    payload = {
        "id": ev.id,
        "feature": ev.feature,
        "action": ev.action,
        "metadata": ev.metadata_json,
        "created_at": ev.created_at.isoformat() if ev.created_at else None,
        "isolation_note": "Stored independently from career outcomes, scoring engine, and PII.",
    }
    await db.commit()
    return payload


@router.get("/me/summary")
async def get_my_analytics_summary(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Return aggregated counts of the authenticated user's own feature interactions."""
    await ensure_tenant_rls(db, user.tenant_id)
    rows = (
        await db.execute(
            select(ProductAnalyticsEvent.feature, func.count(ProductAnalyticsEvent.id))
            .where(
                ProductAnalyticsEvent.tenant_id == user.tenant_id,
                ProductAnalyticsEvent.user_id == user.id,
            )
            .group_by(ProductAnalyticsEvent.feature)
            .order_by(func.count(ProductAnalyticsEvent.id).desc())
        )
    ).all()
    return {
        "total_events": sum(int(r[1]) for r in rows),
        "by_feature": [{"feature": r[0], "count": int(r[1])} for r in rows],
    }

