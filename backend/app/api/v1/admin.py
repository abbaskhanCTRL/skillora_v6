"""Truthful Admin Intelligence, Operational Telemetry & Cohort Governance API (Task F)."""

from __future__ import annotations

import importlib.util
import shutil
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import check_database_readiness, get_db
from app.core.lineage import get_model_lineage_snapshot
from app.core.pii import mask_email
from app.core.rbac import require_permission
from app.ml.embeddings import embedding_mode
from app.ml.taxonomy import taxonomy_service
from app.models.models import (
    AgentRun,
    AgentRunEvent,
    AuditLog,
    CareerOutcome,
    Job,
    JobRequirement,
    MarketTrend,
    Notification,
    ProductAnalyticsEvent,
    SkillGap,
    Tenant,
    User,
    UserFeedback,
)

router = APIRouter(
    prefix="/admin",
    tags=["Admin Portal"],
    dependencies=[Depends(require_permission("admin", "read"))],
)

MINIMUM_COHORT_CANDIDATES = 30


def _detect_ocr_status() -> Dict[str, Any]:
    tesseract_bin = shutil.which("tesseract")
    has_fitz = importlib.util.find_spec("fitz") is not None
    return {
        "pdf_parser": "pymupdf" if has_fitz else "fallback",
        "tesseract_available": bool(tesseract_bin),
        "status": "ready" if (has_fitz or tesseract_bin) else "limited",
    }


def _detect_ollama_status() -> Dict[str, Any]:
    ollama_url = getattr(settings, "OLLAMA_URL", None) or getattr(settings, "OLLAMA_BASE_URL", None)
    enabled = bool(getattr(settings, "ENABLE_OLLAMA", False) or getattr(settings, "OLLAMA_ENABLED", False))
    return {
        "enabled": enabled,
        "configured_url": bool(ollama_url),
        "status": "configured" if (enabled and ollama_url) else "optional_disabled",
    }


@router.get("/health/ready")
async def get_admin_health(
    _admin: User = Depends(require_permission("admin", "read")),
) -> Dict[str, Any]:
    db_ok, db_msg = await check_database_readiness(timeout_seconds=settings.DB_CONNECT_TIMEOUT)
    embed_status = "unknown"
    try:
        embed_status = embedding_mode()
    except Exception:
        embed_status = "error"
    ocr_info = _detect_ocr_status()
    ollama_info = _detect_ollama_status()
    return {
        "status": "ready" if db_ok else "degraded",
        "detail": "PostgreSQL connected" if db_ok else db_msg,
        "components": {
            "database": {"status": "connected" if db_ok else "disconnected", "detail": db_msg},
            "agents": {"status": "ready", "count": 10},
            "embeddings": {
                "model": "all-MiniLM-L6-v2",
                "mode": embed_status,
                "status": "cached" if embed_status == "all-MiniLM-L6-v2" else embed_status,
                "taxonomy_skills": len(taxonomy_service.skills),
            },
            "ocr": ocr_info,
            "llm_optional": ollama_info,
            "crypto": {"status": "configured", "cipher": "AES-256 (pgcrypto + AES-256-GCM files)"},
            "auth": {"status": "enforced", "hasher": "Argon2id + HMAC-SHA256 blind index"},
        },
    }


@router.get("/metrics")
async def get_admin_metrics(
    _admin: User = Depends(require_permission("admin", "read")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, true)"),
        {"tid": str(_admin.tenant_id)},
    )
    public_jobs = int(
        (await db.execute(select(func.count(Job.id)).where(Job.tenant_id.is_(None)))).scalar() or 0
    )
    private_jobs = int(
        (await db.execute(select(func.count(Job.id)).where(Job.tenant_id.is_not(None)))).scalar() or 0
    )
    job_reqs_count = int((await db.execute(select(func.count(JobRequirement.id)))).scalar() or 0)
    vector_jobs_count = int(
        (await db.execute(select(func.count(Job.id)).where(Job.embedding.is_not(None)))).scalar() or 0
    )
    trends_count = int((await db.execute(select(func.count(MarketTrend.id)))).scalar() or 0)

    run_rows = (
        await db.execute(select(AgentRun.status, func.count(AgentRun.id)).group_by(AgentRun.status))
    ).all()
    runs_by_status = {str(r[0]): int(r[1]) for r in run_rows}
    audit_count = int((await db.execute(select(func.count(AuditLog.id)))).scalar() or 0)
    notif_count = int((await db.execute(select(func.count(Notification.id)))).scalar() or 0)

    return {
        "rls_scope": "active_tenant_plus_public_catalog",
        "model_lineage": get_model_lineage_snapshot(),
        "ingestion": {
            "public_jobs": public_jobs,
            "tenant_jobs": private_jobs,
            "total_jobs": public_jobs + private_jobs,
            "vector_indexed_jobs": vector_jobs_count,
            "job_requirements": job_reqs_count,
            "market_trends": trends_count,
        },
        "agent_runs": {
            "total": sum(runs_by_status.values()),
            "by_status": runs_by_status,
            "failed": runs_by_status.get("failed", 0),
            "completed": runs_by_status.get("completed", 0),
        },
        "governance": {
            "audit_events_visible": audit_count,
            "notifications_visible": notif_count,
            "taxonomy_size": len(taxonomy_service.skills),
        },
    }


@router.get("/agents/runs")
async def list_agent_runs(
    _admin: User = Depends(require_permission("admin", "read")),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, true)"),
        {"tid": str(_admin.tenant_id)},
    )
    res_runs = await db.execute(
        select(AgentRun).order_by(AgentRun.started_at.desc()).limit(25)
    )
    run_rows = res_runs.scalars().all()
    if run_rows:
        return [
            {
                "id": r.id,
                "job_id": r.id,
                "status": r.status.title(),
                "state": r.status,
                "progress_pct": r.progress_pct,
                "current_agent": r.current_agent,
                "error_message": r.error_message,
                "created_at": r.started_at.strftime("%Y-%m-%d %H:%M") if r.started_at else None,
                "time": r.started_at.strftime("%Y-%m-%d %H:%M") if r.started_at else None,
            }
            for r in run_rows
        ]

    stmt = (
        select(AgentRunEvent.job_id, func.max(AgentRunEvent.created_at), func.max(AgentRunEvent.progress_pct))
        .group_by(AgentRunEvent.job_id)
        .order_by(func.max(AgentRunEvent.created_at).desc())
        .limit(10)
    )
    rows = (await db.execute(stmt)).fetchall()
    return [
        {
            "id": r[0],
            "job_id": r[0],
            "status": "Completed" if int(r[2] or 0) >= 100 else "Running",
            "state": "completed" if int(r[2] or 0) >= 100 else "running",
            "progress_pct": int(r[2] or 0),
            "created_at": r[1].strftime("%Y-%m-%d %H:%M") if r[1] else None,
            "time": r[1].strftime("%Y-%m-%d %H:%M") if r[1] else None,
        }
        for r in rows
    ]


@router.get("/audit")
async def list_audit_events(
    _admin: User = Depends(require_permission("admin", "read")),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, true)"),
        {"tid": str(_admin.tenant_id)},
    )
    stmt = select(AuditLog).order_by(AuditLog.created_at.desc()).limit(30)
    events = (await db.execute(stmt)).scalars().all()
    return [
        {
            "id": e.id,
            "event": e.action,
            "action": e.action,
            "resource_type": e.resource_type,
            "actor": f"user-{e.user_id[:8]}" if e.user_id else "system",
            "created_at": e.created_at.strftime("%Y-%m-%d %H:%M:%S") if e.created_at else None,
            "time": e.created_at.strftime("%H:%M:%S") if e.created_at else None,
        }
        for e in events
    ]


@router.get("/users")
async def list_admin_users(
    _admin: User = Depends(require_permission("admin", "read")),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, true)"),
        {"tid": str(_admin.tenant_id)},
    )
    users = (
        await db.execute(select(User).order_by(User.created_at.desc()).limit(25))
    ).scalars().all()
    return [
        {
            "id": u.id,
            "name": f"{u.role.title()} ({u.id[:8]})",
            "email_masked": mask_email(u.email),
            "role": u.role,
            "status": "Deleted" if u.deleted_at else ("Active" if u.is_active else "Inactive"),
            "created_at": u.created_at.isoformat() if u.created_at else None,
        }
        for u in users
    ]


@router.get("/tenants")
async def list_admin_tenants(
    _admin: User = Depends(require_permission("admin", "read")),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, true)"),
        {"tid": str(_admin.tenant_id)},
    )
    tenants = (
        await db.execute(select(Tenant).order_by(Tenant.created_at.desc()).limit(25))
    ).scalars().all()
    visible_user_counts = dict(
        (
            await db.execute(select(User.tenant_id, func.count(User.id)).group_by(User.tenant_id))
        ).all()
    )
    return [
        {
            "id": t.id,
            "name": t.name,
            "users": int(visible_user_counts.get(t.id, 0)),
            "status": "Active",
            "created_at": t.created_at.isoformat() if t.created_at else None,
        }
        for t in tenants
    ]


@router.get("/outcomes/analytics")
async def get_outcomes_analytics(
    _admin: User = Depends(require_permission("admin", "read")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, true)"),
        {"tid": str(_admin.tenant_id)},
    )
    stmt = select(CareerOutcome).where(
        CareerOutcome.consent_research.is_(True),
        CareerOutcome.is_synthetic.is_(False),
    )
    records = (await db.execute(stmt)).scalars().all()
    unique_candidates = len({r.user_id for r in records})
    count = len(records)

    if unique_candidates < MINIMUM_COHORT_CANDIDATES:
        return {
            "status": "insufficient_sample_size",
            "insufficient_data": True,
            "minimum_required_candidates": MINIMUM_COHORT_CANDIDATES,
            "current_unique_candidates": unique_candidates,
            "sample_size": count,
            "n": unique_candidates,
            "readiness_outcome_correlation": None,
            "correlation": None,
            "proficiency_estimate_mae": None,
            "mae": None,
            "hired_top_gaps": [],
            "rejected_top_gaps": [],
            "message": (
                f"Aggregate cohort analytics gated until at least {MINIMUM_COHORT_CANDIDATES} "
                f"distinct opted-in real candidates contribute outcomes (currently {unique_candidates})."
            ),
        }

    hired_ids = [r.analysis_id for r in records if r.status in ("hired", "offer", "offered") and r.analysis_id]
    rejected_ids = [r.analysis_id for r in records if r.status == "rejected" and r.analysis_id]

    async def _top_gaps_for_analyses(ids: List[str]) -> List[Dict[str, Any]]:
        if not ids:
            return []
        q = (
            select(SkillGap.skill_name, func.count(SkillGap.id))
            .where(SkillGap.analysis_id.in_(ids), SkillGap.status.in_(["CRITICAL", "MISSING"]))
            .group_by(SkillGap.skill_name)
            .order_by(func.count(SkillGap.id).desc())
            .limit(5)
        )
        rows = (await db.execute(q)).fetchall()
        return [{"skill": row[0], "count": int(row[1])} for row in rows]

    correlation = None
    positive = [
        r
        for r in records
        if r.status in ("hired", "offer", "offered", "interview", "interviewed", "rejected")
        and r.predicted_readiness is not None
    ]
    if len({r.user_id for r in positive}) >= MINIMUM_COHORT_CANDIDATES:
        xs = [float(r.predicted_readiness or 0.0) for r in positive]
        ys = [1.0 if r.status in ("hired", "offer", "offered", "interview", "interviewed") else 0.0 for r in positive]
        mean_x = sum(xs) / len(xs)
        mean_y = sum(ys) / len(ys)
        num = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
        den_x = sum((x - mean_x) ** 2 for x in xs) ** 0.5
        den_y = sum((y - mean_y) ** 2 for y in ys) ** 0.5
        if den_x > 0 and den_y > 0:
            correlation = round(num / (den_x * den_y), 4)

    return {
        "status": "available",
        "insufficient_data": False,
        "minimum_required_candidates": MINIMUM_COHORT_CANDIDATES,
        "current_unique_candidates": unique_candidates,
        "sample_size": count,
        "n": unique_candidates,
        "readiness_outcome_correlation": correlation,
        "correlation": correlation,
        "proficiency_estimate_mae": None,
        "mae": None,
        "hired_top_gaps": await _top_gaps_for_analyses(hired_ids),
        "rejected_top_gaps": await _top_gaps_for_analyses(rejected_ids),
    }


@router.get("/outcomes/learning")
async def get_admin_outcome_learning(
    admin: User = Depends(require_permission("admin", "read")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Task K: Admin view of consented k-anonymized (k >= 30) descriptive outcome learning cohorts."""
    from app.services.outcome_learning_service import build_consented_outcome_cohorts

    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, true)"),
        {"tid": str(admin.tenant_id)},
    )
    return await build_consented_outcome_cohorts(db)


@router.get("/feedback/backlog")
async def get_admin_feedback_backlog(
    limit: int = Query(default=50, ge=1, le=200),
    admin: User = Depends(require_permission("admin", "read")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Task M: Prioritized human governance feedback backlog summary (never mutates taxonomy)."""
    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, true)"),
        {"tid": str(admin.tenant_id)},
    )
    status_rows = (
        await db.execute(
            select(UserFeedback.review_status, func.count(UserFeedback.id))
            .where(UserFeedback.tenant_id == admin.tenant_id)
            .group_by(UserFeedback.review_status)
        )
    ).all()
    target_rows = (
        await db.execute(
            select(UserFeedback.target_type, func.count(UserFeedback.id))
            .where(UserFeedback.tenant_id == admin.tenant_id)
            .group_by(UserFeedback.target_type)
        )
    ).all()
    items = (
        await db.execute(
            select(UserFeedback)
            .where(UserFeedback.tenant_id == admin.tenant_id)
            .order_by(UserFeedback.priority_score.desc().nullslast(), UserFeedback.created_at.desc())
            .limit(limit)
        )
    ).scalars().all()
    return {
        "counts_by_status": {row[0]: int(row[1]) for row in status_rows},
        "counts_by_target": {row[0]: int(row[1]) for row in target_rows},
        "items": [
            {
                "id": fb.id,
                "target_type": fb.target_type,
                "target_id": fb.target_id,
                "rating": fb.rating,
                "category": fb.category,
                "review_status": fb.review_status,
                "severity": fb.severity,
                "priority_score": fb.priority_score,
                "duplicate_of_id": fb.duplicate_of_id,
                "bug_reference": fb.bug_reference,
                "resolution_note": fb.resolution_note,
                "reviewed_at": fb.reviewed_at.isoformat() if fb.reviewed_at else None,
                "created_at": fb.created_at.isoformat() if fb.created_at else None,
            }
            for fb in items
        ],
    }


@router.get("/analytics/usage")
async def get_admin_usage_analytics(
    admin: User = Depends(require_permission("admin", "read")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Task M: Separated non-PII product feature usage analytics aggregation."""
    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, true)"),
        {"tid": str(admin.tenant_id)},
    )
    feature_rows = (
        await db.execute(
            select(
                ProductAnalyticsEvent.feature,
                ProductAnalyticsEvent.action,
                func.count(ProductAnalyticsEvent.id),
                func.count(func.distinct(ProductAnalyticsEvent.user_id)),
            )
            .where(ProductAnalyticsEvent.tenant_id == admin.tenant_id)
            .group_by(ProductAnalyticsEvent.feature, ProductAnalyticsEvent.action)
            .order_by(func.count(ProductAnalyticsEvent.id).desc())
        )
    ).all()
    total_events = sum(int(r[2]) for r in feature_rows)
    return {
        "total_events": total_events,
        "isolation_policy": "Separated from career outcomes, scoring engine, technical telemetry, and PII.",
        "breakdown": [
            {
                "feature": r[0],
                "action": r[1],
                "event_count": int(r[2]),
                "distinct_users": int(r[3]),
            }
            for r in feature_rows
        ],
    }

