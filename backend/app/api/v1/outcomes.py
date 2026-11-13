"""Application Outcome Tracking & Consent-Gated Cohort Intelligence API (Task A)."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rbac import require_permission
from app.models.models import Analysis, AuditLog, CareerOutcome, ConsentRecord, User
from app.services.notification_service import create_notification

router = APIRouter(prefix="/outcomes", tags=["Application Outcomes"])

VALID_OUTCOME_STATUSES = {
    "saved",
    "applied",
    "screen",
    "interview",
    "offer",
    "hired",
    "rejected",
    "withdrawn",
    "no_response",
}

_STATUS_ALIASES = {
    "interviewed": "interview",
    "offered": "offer",
    "screening": "screen",
    "phone_screen": "screen",
    "pending": "applied",
}

MINIMUM_COHORT_CANDIDATES = 30
CURRENT_CONSENT_VERSION = "1.0"


def _normalize_status(raw: str) -> str:
    cleaned = (raw or "saved").strip().lower().replace(" ", "_")
    normalized = _STATUS_ALIASES.get(cleaned, cleaned)
    if normalized not in VALID_OUTCOME_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid status '{raw}'. Allowed values: {sorted(VALID_OUTCOME_STATUSES)}",
        )
    return normalized


class OutcomeCreateRequest(BaseModel):
    analysis_id: Optional[str] = None
    job_id: Optional[str] = None
    target_role: str = Field(..., min_length=1, max_length=100)
    company: str = Field(..., min_length=1, max_length=100)
    status: str = "applied"
    application_date: Optional[datetime] = None
    consent_research: bool = False  # Strict opt-in default
    comment: Optional[str] = None
    note: Optional[str] = None


class OutcomeUpdateRequest(BaseModel):
    target_role: Optional[str] = Field(None, min_length=1, max_length=100)
    company: Optional[str] = Field(None, min_length=1, max_length=100)
    status: Optional[str] = None
    application_date: Optional[datetime] = None
    comment: Optional[str] = None
    note: Optional[str] = None
    is_archived: Optional[bool] = None
    consent_research: Optional[bool] = None


class OutcomeMilestoneRequest(BaseModel):
    status: Optional[str] = None
    note: str = Field(..., min_length=1, max_length=500)


class OutcomeConsentRequest(BaseModel):
    outcome_id: Optional[str] = None
    consent_research: bool
    apply_to_all: bool = False


def _serialize_outcome(r: CareerOutcome) -> Dict[str, Any]:
    return {
        "id": r.id,
        "analysis_id": r.analysis_id,
        "job_id": r.job_id,
        "target_role": r.target_role,
        "company": r.company,
        "status": r.status,
        "predicted_readiness": round(float(r.predicted_readiness), 1)
        if r.predicted_readiness is not None
        else None,
        "application_date": r.application_date.isoformat() if r.application_date else None,
        "status_updated_at": r.status_updated_at.isoformat() if r.status_updated_at else None,
        "milestones": r.milestones or [],
        "is_archived": bool(r.is_archived),
        "consent_research": bool(r.consent_research),
        "consent_version": r.consent_version,
        "consent_updated_at": r.consent_updated_at.isoformat() if r.consent_updated_at else None,
        "consent_revoked_at": r.consent_revoked_at.isoformat() if r.consent_revoked_at else None,
        "comment": r.comment or "",
        "note": r.comment or "",
        "is_synthetic": bool(r.is_synthetic),
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "updated_at": r.updated_at.isoformat() if r.updated_at else None,
    }


async def _set_tenant(db: AsyncSession, tenant_id: str) -> None:
    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, true)"),
        {"tid": str(tenant_id)},
    )


async def _compute_cohort_aggregate_gate(db: AsyncSession) -> Dict[str, Any]:
    """Enforce n >= 30 distinct opted-in non-synthetic real candidates before aggregate reporting."""
    stmt = select(
        func.count(func.distinct(CareerOutcome.user_id)),
        func.count(CareerOutcome.id),
    ).where(
        CareerOutcome.consent_research.is_(True),
        CareerOutcome.is_synthetic.is_(False),
    )
    row = (await db.execute(stmt)).first()
    unique_candidates = int(row[0] or 0) if row else 0
    total_consented_outcomes = int(row[1] or 0) if row else 0

    if unique_candidates < MINIMUM_COHORT_CANDIDATES:
        return {
            "status": "insufficient_sample_size",
            "insufficient_data": True,
            "minimum_required_candidates": MINIMUM_COHORT_CANDIDATES,
            "current_unique_candidates": unique_candidates,
            "consented_records": total_consented_outcomes,
            "message": (
                f"Aggregate cohort intelligence requires at least {MINIMUM_COHORT_CANDIDATES} "
                f"distinct opted-in candidates (currently {unique_candidates})."
            ),
        }

    consented_rows = (
        await db.execute(
            select(CareerOutcome.status, CareerOutcome.predicted_readiness).where(
                CareerOutcome.consent_research.is_(True),
                CareerOutcome.is_synthetic.is_(False),
            )
        )
    ).all()

    positive = [
        float(r[1])
        for r in consented_rows
        if r[0] in {"interview", "offer", "hired"} and r[1] is not None
    ]
    with_readiness = [float(r[1]) for r in consented_rows if r[1] is not None]
    return {
        "status": "ready",
        "insufficient_data": False,
        "minimum_required_candidates": MINIMUM_COHORT_CANDIDATES,
        "current_unique_candidates": unique_candidates,
        "consented_records": total_consented_outcomes,
        "avg_readiness_all": round(sum(with_readiness) / len(with_readiness), 1)
        if with_readiness
        else None,
        "avg_readiness_positive_outcomes": round(sum(positive) / len(positive), 1)
        if positive
        else None,
    }


@router.post("", status_code=201)
@router.post("/", status_code=201)
async def create_outcome(
    req: OutcomeCreateRequest,
    user: User = Depends(require_permission("outcomes", "create")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    await _set_tenant(db, user.tenant_id)
    norm_status = _normalize_status(req.status)
    now = datetime.now(timezone.utc)

    linked_analysis_id: Optional[str] = None
    linked_readiness: Optional[float] = None
    if req.analysis_id:
        an = (
            await db.execute(
                select(Analysis).where(
                    Analysis.id == req.analysis_id,
                    Analysis.user_id == user.id,
                    Analysis.tenant_id == user.tenant_id,
                )
            )
        ).scalar_one_or_none()
        if not an:
            raise HTTPException(status_code=404, detail="Referenced analysis not found")
        linked_analysis_id = an.id
        linked_readiness = float(an.readiness_raw) if an.readiness_raw is not None else None
    elif req.job_id:
        an = (
            await db.execute(
                select(Analysis)
                .where(
                    Analysis.job_id == req.job_id,
                    Analysis.user_id == user.id,
                    Analysis.tenant_id == user.tenant_id,
                )
                .order_by(Analysis.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if an:
            linked_analysis_id = an.id
            linked_readiness = float(an.readiness_raw) if an.readiness_raw is not None else None

    comment_text = (req.comment if req.comment is not None else req.note) or None
    consented = bool(req.consent_research)
    initial_milestone = {
        "id": str(uuid.uuid4()),
        "status": norm_status,
        "note": f"Tracked as {norm_status}",
        "recorded_at": now.isoformat(),
    }

    outcome = CareerOutcome(
        id=str(uuid.uuid4()),
        tenant_id=user.tenant_id,
        user_id=user.id,
        analysis_id=linked_analysis_id,
        job_id=req.job_id,
        target_role=req.target_role.strip(),
        company=req.company.strip(),
        status=norm_status,
        predicted_readiness=linked_readiness,
        application_date=req.application_date or (now if norm_status != "saved" else None),
        status_updated_at=now,
        milestones=[initial_milestone],
        is_archived=False,
        consent_research=consented,
        consent_version=CURRENT_CONSENT_VERSION if consented else None,
        consent_updated_at=now if consented else None,
        consent_revoked_at=None,
        comment=comment_text,
        is_synthetic=False,
        created_at=now,
        updated_at=now,
    )
    db.add(outcome)
    db.add(
        AuditLog(
            tenant_id=user.tenant_id,
            user_id=user.id,
            action="OUTCOME_RECORD",
            resource_type="outcome",
            resource_id=outcome.id,
        )
    )
    await db.flush()

    if norm_status in {"interview", "offer", "hired"}:
        await create_notification(
            db,
            user_id=user.id,
            tenant_id=user.tenant_id,
            notification_type="outcome_updated",
            title="Application Milestone Recorded",
            message=f"{outcome.target_role} at {outcome.company} recorded with status '{norm_status}'.",
            resource_type="outcome",
            resource_id=outcome.id,
            dedup_key=f"outcome:{outcome.id}:{norm_status}",
            metadata={"href": "/outcomes", "status": norm_status},
        )

    await db.flush()
    payload = _serialize_outcome(outcome)
    await db.commit()
    return {"data": payload, **payload}


@router.get("")
@router.get("/")
async def list_outcomes(
    status_filter: Optional[str] = Query(None, alias="status"),
    include_archived: bool = Query(False),
    search: Optional[str] = Query(None),
    user: User = Depends(require_permission("outcomes", "read")),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    await _set_tenant(db, user.tenant_id)
    stmt = select(CareerOutcome).where(
        CareerOutcome.user_id == user.id,
        CareerOutcome.tenant_id == user.tenant_id,
    )
    if not include_archived:
        stmt = stmt.where(CareerOutcome.is_archived.is_(False))
    if status_filter:
        norm = _normalize_status(status_filter)
        stmt = stmt.where(CareerOutcome.status == norm)

    stmt = stmt.order_by(CareerOutcome.status_updated_at.desc(), CareerOutcome.created_at.desc())
    rows = (await db.execute(stmt)).scalars().all()

    results = [_serialize_outcome(r) for r in rows]
    if search:
        q = search.strip().lower()
        results = [
            item
            for item in results
            if q in item["target_role"].lower()
            or q in item["company"].lower()
            or q in item["status"].lower()
        ]
    return results


@router.get("/admin/analytics")
async def get_outcome_analytics_admin_alias(
    _admin: User = Depends(require_permission("admin", "read")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Backward-compatible RBAC-gated alias for /admin/outcomes/analytics."""
    from app.api.v1.admin import get_outcomes_analytics

    return await get_outcomes_analytics(_admin=_admin, db=db)


@router.get("/analytics")
async def get_outcome_analytics(
    user: User = Depends(require_permission("outcomes", "read")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    await _set_tenant(db, user.tenant_id)
    rows = (
        await db.execute(
            select(CareerOutcome).where(
                CareerOutcome.user_id == user.id,
                CareerOutcome.tenant_id == user.tenant_id,
                CareerOutcome.is_archived.is_(False),
            )
        )
    ).scalars().all()

    stage_counts: Dict[str, int] = {s: 0 for s in sorted(VALID_OUTCOME_STATUSES)}
    readiness_vals: List[float] = []
    positive_readiness: List[float] = []
    consented_count = 0

    for r in rows:
        stage_counts[r.status] = stage_counts.get(r.status, 0) + 1
        if r.consent_research:
            consented_count += 1
        if r.predicted_readiness is not None:
            val = float(r.predicted_readiness)
            readiness_vals.append(val)
            if r.status in {"interview", "offer", "hired"}:
                positive_readiness.append(val)

    cohort_gate = await _compute_cohort_aggregate_gate(db)
    data = {
        "total_applications": len(rows),
        "stage_counts": stage_counts,
        "consented_records": consented_count,
        "personal_avg_readiness": round(sum(readiness_vals) / len(readiness_vals), 1)
        if readiness_vals
        else None,
        "personal_positive_avg_readiness": round(sum(positive_readiness) / len(positive_readiness), 1)
        if positive_readiness
        else None,
        "aggregate_cohort": cohort_gate,
    }
    return {"data": data, **data}


@router.get("/reminders/due")
async def get_due_reminders(
    stale_days: int = Query(7, ge=1, le=90),
    user: User = Depends(require_permission("outcomes", "read")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Compute genuine follow-up reminders from the user's non-archived active applications."""
    await _set_tenant(db, user.tenant_id)
    cutoff = datetime.now(timezone.utc) - timedelta(days=stale_days)
    rows = (
        await db.execute(
            select(CareerOutcome)
            .where(
                CareerOutcome.user_id == user.id,
                CareerOutcome.tenant_id == user.tenant_id,
                CareerOutcome.is_archived.is_(False),
                CareerOutcome.status.in_(["saved", "applied", "screen", "interview"]),
            )
            .order_by(CareerOutcome.status_updated_at.asc())
        )
    ).scalars().all()

    reminders: List[Dict[str, Any]] = []
    now = datetime.now(timezone.utc)
    for r in rows:
        anchor = r.status_updated_at or r.created_at or now
        if anchor.tzinfo is None:
            anchor = anchor.replace(tzinfo=timezone.utc)
        days_since = (now - anchor).days
        if r.status == "saved" or anchor <= cutoff:
            reminders.append(
                {
                    "outcome_id": r.id,
                    "target_role": r.target_role,
                    "company": r.company,
                    "status": r.status,
                    "days_since_update": max(0, days_since),
                    "reason": (
                        "Saved role has not been submitted yet."
                        if r.status == "saved"
                        else f"Application in '{r.status}' stage for {max(0, days_since)} days without status update."
                    ),
                }
            )
    payload = {"reminders": reminders, "count": len(reminders)}
    return {"data": payload, **payload}


@router.post("/consent")
async def update_research_consent(
    req: OutcomeConsentRequest,
    user: User = Depends(require_permission("outcomes", "update")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    await _set_tenant(db, user.tenant_id)
    now = datetime.now(timezone.utc)
    consented = bool(req.consent_research)
    updated_ids: List[str] = []

    if req.outcome_id and not req.apply_to_all:
        outcome = (
            await db.execute(
                select(CareerOutcome).where(
                    CareerOutcome.id == req.outcome_id,
                    CareerOutcome.user_id == user.id,
                    CareerOutcome.tenant_id == user.tenant_id,
                )
            )
        ).scalar_one_or_none()
        if not outcome:
            raise HTTPException(status_code=404, detail="Outcome not found")
        targets = [outcome]
    else:
        targets = (
            await db.execute(
                select(CareerOutcome).where(
                    CareerOutcome.user_id == user.id,
                    CareerOutcome.tenant_id == user.tenant_id,
                )
            )
        ).scalars().all()

    for outcome in targets:
        outcome.consent_research = consented
        outcome.consent_version = CURRENT_CONSENT_VERSION
        outcome.consent_updated_at = now
        outcome.consent_revoked_at = None if consented else now
        outcome.updated_at = now
        updated_ids.append(outcome.id)

    consent_rec = (
        await db.execute(
            select(ConsentRecord).where(
                ConsentRecord.user_id == user.id,
                ConsentRecord.purpose == "research_outcomes",
            )
        )
    ).scalar_one_or_none()
    if consent_rec is None:
        consent_rec = ConsentRecord(
            id=str(uuid.uuid4()),
            tenant_id=user.tenant_id,
            user_id=user.id,
            purpose="research_outcomes",
            granted=consented,
            version=CURRENT_CONSENT_VERSION,
            granted_at=now if consented else None,
            revoked_at=None if consented else now,
            created_at=now,
            updated_at=now,
        )
        db.add(consent_rec)
    else:
        consent_rec.granted = consented
        consent_rec.version = CURRENT_CONSENT_VERSION
        if consented:
            consent_rec.granted_at = now
            consent_rec.revoked_at = None
        else:
            consent_rec.revoked_at = now
        consent_rec.updated_at = now

    db.add(
        AuditLog(
            tenant_id=user.tenant_id,
            user_id=user.id,
            action="OUTCOME_CONSENT_GRANT" if consented else "OUTCOME_CONSENT_REVOKE",
            resource_type="consent",
            resource_id=req.outcome_id or user.id,
        )
    )
    await db.commit()
    data = {
        "consent_research": consented,
        "updated_count": len(updated_ids),
        "updated_ids": updated_ids,
        "version": CURRENT_CONSENT_VERSION,
    }
    return {"data": data, **data}


@router.get("/learning/cohorts")
async def get_outcome_learning_cohorts(
    user: User = Depends(require_permission("outcomes", "read")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """
    Task K: Privacy-preserving descriptive cohort statistics across explicitly
    opted-in real candidates (strictly gated at n >= 30 distinct candidates).
    """
    from app.services.outcome_learning_service import build_consented_outcome_cohorts

    await _set_tenant(db, user.tenant_id)
    payload = await build_consented_outcome_cohorts(db)
    return {"data": payload, **payload}


@router.patch("/{outcome_id}")
@router.put("/{outcome_id}")
async def update_outcome(
    outcome_id: str,
    req: OutcomeUpdateRequest,
    user: User = Depends(require_permission("outcomes", "update")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    await _set_tenant(db, user.tenant_id)
    outcome = (
        await db.execute(
            select(CareerOutcome).where(
                CareerOutcome.id == outcome_id,
                CareerOutcome.user_id == user.id,
                CareerOutcome.tenant_id == user.tenant_id,
            )
        )
    ).scalar_one_or_none()
    if not outcome:
        raise HTTPException(status_code=404, detail="Outcome not found")

    now = datetime.now(timezone.utc)
    status_changed = False
    if req.target_role is not None:
        outcome.target_role = req.target_role.strip()
    if req.company is not None:
        outcome.company = req.company.strip()
    if req.application_date is not None:
        outcome.application_date = req.application_date
    if req.is_archived is not None:
        outcome.is_archived = bool(req.is_archived)
    if req.comment is not None or req.note is not None:
        outcome.comment = req.comment if req.comment is not None else req.note
    if req.consent_research is not None:
        consented = bool(req.consent_research)
        outcome.consent_research = consented
        outcome.consent_version = CURRENT_CONSENT_VERSION
        outcome.consent_updated_at = now
        outcome.consent_revoked_at = None if consented else now

    if req.status is not None:
        norm = _normalize_status(req.status)
        if norm != outcome.status:
            status_changed = True
            outcome.status = norm
            outcome.status_updated_at = now
            milestones = list(outcome.milestones or [])
            milestones.append(
                {
                    "id": str(uuid.uuid4()),
                    "status": norm,
                    "note": req.note or f"Status transitioned to {norm}",
                    "recorded_at": now.isoformat(),
                }
            )
            outcome.milestones = milestones

    outcome.updated_at = now
    db.add(
        AuditLog(
            tenant_id=user.tenant_id,
            user_id=user.id,
            action="OUTCOME_UPDATE",
            resource_type="outcome",
            resource_id=outcome.id,
        )
    )

    if status_changed and outcome.status in {"interview", "offer", "hired"}:
        await create_notification(
            db,
            user_id=user.id,
            tenant_id=user.tenant_id,
            notification_type="outcome_updated",
            title="Application Progress Updated",
            message=f"{outcome.target_role} at {outcome.company} moved to '{outcome.status}'.",
            resource_type="outcome",
            resource_id=outcome.id,
            dedup_key=f"outcome:{outcome.id}:{outcome.status}",
            metadata={"href": "/outcomes", "status": outcome.status},
        )

    await db.flush()
    payload = _serialize_outcome(outcome)
    await db.commit()
    return {"data": payload, **payload}


@router.post("/{outcome_id}/milestones")
async def add_outcome_milestone(
    outcome_id: str,
    req: OutcomeMilestoneRequest,
    user: User = Depends(require_permission("outcomes", "update")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    await _set_tenant(db, user.tenant_id)
    outcome = (
        await db.execute(
            select(CareerOutcome).where(
                CareerOutcome.id == outcome_id,
                CareerOutcome.user_id == user.id,
                CareerOutcome.tenant_id == user.tenant_id,
            )
        )
    ).scalar_one_or_none()
    if not outcome:
        raise HTTPException(status_code=404, detail="Outcome not found")

    now = datetime.now(timezone.utc)
    target_status = _normalize_status(req.status) if req.status else outcome.status
    if req.status and target_status != outcome.status:
        outcome.status = target_status
        outcome.status_updated_at = now

    milestones = list(outcome.milestones or [])
    milestones.append(
        {
            "id": str(uuid.uuid4()),
            "status": target_status,
            "note": req.note.strip(),
            "recorded_at": now.isoformat(),
        }
    )
    outcome.milestones = milestones
    outcome.updated_at = now
    await db.flush()
    payload = _serialize_outcome(outcome)
    await db.commit()
    return {"data": payload, **payload}


@router.delete("/{outcome_id}")
async def delete_outcome(
    outcome_id: str,
    user: User = Depends(require_permission("outcomes", "delete")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    await _set_tenant(db, user.tenant_id)
    outcome = (
        await db.execute(
            select(CareerOutcome).where(
                CareerOutcome.id == outcome_id,
                CareerOutcome.user_id == user.id,
                CareerOutcome.tenant_id == user.tenant_id,
            )
        )
    ).scalar_one_or_none()
    if not outcome:
        raise HTTPException(status_code=404, detail="Outcome not found")

    await db.delete(outcome)
    db.add(
        AuditLog(
            tenant_id=user.tenant_id,
            user_id=user.id,
            action="OUTCOME_DELETE",
            resource_type="outcome",
            resource_id=outcome_id,
        )
    )
    await db.commit()
    return {"data": {"deleted": True, "id": outcome_id}, "deleted": True, "id": outcome_id}
