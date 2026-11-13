"""In-app Notification API routes (Task B)."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rbac import require_permission
from app.models.models import User
from app.services.notification_service import (
    get_notification_detail,
    get_unread_count,
    list_notifications,
    mark_all_notifications_read,
    mark_notification_read,
    serialize_notification,
)

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("")
@router.get("/")
async def get_notifications(
    unread_only: bool = Query(False),
    limit: int = Query(50, ge=1, le=100),
    user: User = Depends(require_permission("notifications", "read")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    data = await list_notifications(db, user, unread_only=unread_only, limit=limit)
    return {"data": data, **data}


@router.get("/unread-count")
async def read_unread_count(
    user: User = Depends(require_permission("notifications", "read")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    count = await get_unread_count(db, user)
    data = {"unread_count": count}
    return {"data": data, **data}


@router.get("/{notification_id}")
async def get_single_notification(
    notification_id: str,
    user: User = Depends(require_permission("notifications", "read")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    notif = await get_notification_detail(db, user, notification_id)
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found")
    item = serialize_notification(notif)
    return {"data": item, **item}


@router.patch("/{notification_id}/read")
@router.post("/{notification_id}/read")
async def mark_single_read(
    notification_id: str,
    user: User = Depends(require_permission("notifications", "update")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    notif = await mark_notification_read(db, user, notification_id)
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found")
    item = serialize_notification(notif)
    unread_count = await get_unread_count(db, user)
    return {"data": item, **item, "unread_count": unread_count}


@router.post("/read-all")
async def read_all_notifications(
    user: User = Depends(require_permission("notifications", "update")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    updated_count = await mark_all_notifications_read(db, user)
    data = {"updated_count": updated_count, "unread_count": 0}
    return {"data": data, **data}

