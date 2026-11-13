from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.models import Analysis, AuditLog, RoadmapItem, User
from app.services.profile_service import ensure_tenant_rls
from app.services.roadmap_service import regenerate_roadmap_for_analysis, serialize_roadmap_item

router = APIRouter(prefix="/roadmaps", tags=["Roadmaps"])

VALID_PROGRESS_STATUSES = {"not_started", "in_progress", "completed", "skipped"}


class RoadmapGenerateRequest(BaseModel):
    analysis_id: Optional[str] = None
    weekly_hours: int = 8


class RoadmapItemUpdateRequest(BaseModel):
    progress_status: Optional[str] = None
    completed: Optional[bool] = None
    user_notes: Optional[str] = None


@router.get("")
@router.get("/")
async def get_roadmaps(
    analysis_id: Optional[str] = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    """Return active topological roadmap items for the latest or requested analysis."""
    await ensure_tenant_rls(db, user.tenant_id)
    stmt = (
        select(Analysis)
        .where(Analysis.user_id == user.id, Analysis.tenant_id == user.tenant_id)
        .options(selectinload(Analysis.roadmap_items))
    )
    if analysis_id:
        stmt = stmt.where(Analysis.id == analysis_id)
    else:
        stmt = stmt.order_by(Analysis.created_at.desc()).limit(1)

    res = await db.execute(stmt)
    analysis = res.scalars().first()
    if not analysis or not analysis.roadmap_items:
        return []

    items = list(analysis.roadmap_items)
    active_items = [r for r in items if r.is_active]
    if not active_items:
        latest_ver = max((r.roadmap_version or 1) for r in items)
        active_items = [r for r in items if (r.roadmap_version or 1) == latest_ver]

    active_items.sort(key=lambda r: (r.order_index or 0, r.phase or 1, -float(r.priority or 0)))
    return [serialize_roadmap_item(r) for r in active_items]


@router.post("/generate")
async def generate_roadmap(
    req: Optional[RoadmapGenerateRequest] = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Generate a new versioned Kahn-topological roadmap without overwriting history."""
    body = req or RoadmapGenerateRequest()
    return await regenerate_roadmap_for_analysis(
        db,
        user,
        analysis_id=body.analysis_id,
        weekly_hours=max(1, min(80, body.weekly_hours)),
    )


@router.patch("/items/{item_id}")
async def update_roadmap_item_progress(
    item_id: str,
    req: RoadmapItemUpdateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Persist roadmap item completion status, progress state, and candidate notes."""
    await ensure_tenant_rls(db, user.tenant_id)
    clean_id = item_id[3:] if item_id.startswith("rm-") and len(item_id) > 12 else item_id
    stmt = (
        select(RoadmapItem)
        .join(Analysis, RoadmapItem.analysis_id == Analysis.id)
        .where(
            RoadmapItem.id == clean_id,
            RoadmapItem.tenant_id == user.tenant_id,
            Analysis.user_id == user.id,
        )
    )
    item = (await db.execute(stmt)).scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail="Roadmap item not found")

    if req.progress_status is not None:
        st = req.progress_status.strip().lower()
        if st not in VALID_PROGRESS_STATUSES:
            raise HTTPException(status_code=422, detail=f"Invalid progress_status: {req.progress_status}")
        item.progress_status = st
        item.completed = st == "completed"
        item.completed_at = datetime.now(timezone.utc) if item.completed else None
    elif req.completed is not None:
        item.completed = bool(req.completed)
        item.progress_status = "completed" if item.completed else "not_started"
        item.completed_at = datetime.now(timezone.utc) if item.completed else None

    if req.user_notes is not None:
        item.user_notes = req.user_notes.strip() or None

    if item.completed:
        from app.services.longitudinal_service import record_skill_history_event

        await record_skill_history_event(
            db,
            tenant_id=user.tenant_id,
            user_id=user.id,
            skill_name=item.target_skill,
            canonical_skill_id=item.canonical_skill_id,
            event_type="roadmap_completed",
            source_type="roadmap",
            source_id=item.id,
            details={"title": item.title, "phase": item.phase},
        )

    db.add(
        AuditLog(
            tenant_id=user.tenant_id,
            user_id=user.id,
            action="ROADMAP_ITEM_UPDATED",
            resource_type="roadmap_item",
            resource_id=item.id,
        )
    )
    await db.flush()
    payload = serialize_roadmap_item(item)
    await ensure_tenant_rls(db, user.tenant_id)
    await db.commit()
    return payload


@router.get("/history")
async def get_roadmap_history(
    analysis_id: Optional[str] = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Return preserved roadmap versions with per-version completion counts."""
    await ensure_tenant_rls(db, user.tenant_id)
    stmt = (
        select(Analysis)
        .where(Analysis.user_id == user.id, Analysis.tenant_id == user.tenant_id)
        .options(selectinload(Analysis.roadmap_items))
    )
    if analysis_id:
        stmt = stmt.where(Analysis.id == analysis_id)
    else:
        stmt = stmt.order_by(Analysis.created_at.desc()).limit(1)

    analysis = (await db.execute(stmt)).scalars().first()
    if not analysis or not analysis.roadmap_items:
        return {"analysis_id": None, "versions": []}

    grouped: Dict[int, List[RoadmapItem]] = {}
    for item in analysis.roadmap_items:
        ver = int(item.roadmap_version or 1)
        grouped.setdefault(ver, []).append(item)

    versions = []
    for ver in sorted(grouped.keys(), reverse=True):
        rows = sorted(grouped[ver], key=lambda r: (r.order_index or 0, r.phase or 1))
        done_count = sum(1 for r in rows if r.completed or r.progress_status == "completed")
        versions.append(
            {
                "version": ver,
                "is_active": any(r.is_active for r in rows),
                "total_items": len(rows),
                "completed_items": done_count,
                "created_at": rows[0].created_at.isoformat() if rows[0].created_at else None,
                "items": [serialize_roadmap_item(r) for r in rows],
            }
        )

    return {"analysis_id": analysis.id, "versions": versions}
