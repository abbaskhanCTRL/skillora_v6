"""Persistent, idempotent, PII-safe in-app notification service."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import structlog
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.models import Notification, User

logger = structlog.get_logger(__name__)

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def _sanitize_notification_text(value: str, max_len: int = 400) -> str:
    """Strip email patterns and trim excessive whitespace to prevent PII leaks."""
    cleaned = _EMAIL_RE.sub("[redacted-email]", (value or "").strip())
    if len(cleaned) > max_len:
        return cleaned[: max_len - 3].rstrip() + "..."
    return cleaned


def serialize_notification(n: Notification) -> Dict[str, Any]:
    return {
        "id": n.id,
        "notification_type": n.notification_type,
        "title": n.title,
        "message": n.message,
        "resource_type": n.resource_type,
        "resource_id": n.resource_id,
        "delivery_status": n.delivery_status,
        "metadata": n.metadata_json or {},
        "is_read": bool(n.is_read),
        "read_at": n.read_at.isoformat() if n.read_at else None,
        "created_at": n.created_at.isoformat() if n.created_at else None,
    }


async def create_notification(
    db: AsyncSession,
    *,
    user_id: str,
    tenant_id: str,
    notification_type: str,
    title: str,
    message: str,
    resource_type: Optional[str] = None,
    resource_id: Optional[str] = None,
    dedup_key: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
    commit: bool = False,
) -> Optional[Notification]:
    """Create a persistent notification idempotently inside the user's RLS tenant."""
    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, true)"),
        {"tid": str(tenant_id)},
    )

    if dedup_key:
        existing_stmt = select(Notification).where(
            Notification.user_id == user_id,
            Notification.dedup_key == dedup_key,
        )
        existing = (await db.execute(existing_stmt)).scalar_one_or_none()
        if existing:
            return existing

    safe_title = _sanitize_notification_text(title, max_len=155)
    safe_message = _sanitize_notification_text(message, max_len=500)

    notif = Notification(
        id=str(uuid.uuid4()),
        tenant_id=str(tenant_id),
        user_id=str(user_id),
        notification_type=notification_type,
        title=safe_title,
        message=safe_message,
        resource_type=resource_type,
        resource_id=resource_id,
        dedup_key=dedup_key,
        delivery_status="delivered",
        metadata_json=metadata or {},
        is_read=False,
        created_at=datetime.now(timezone.utc),
    )

    try:
        async with db.begin_nested():
            db.add(notif)
            await db.flush()
    except IntegrityError:
        if dedup_key:
            existing_stmt = select(Notification).where(
                Notification.user_id == user_id,
                Notification.dedup_key == dedup_key,
            )
            return (await db.execute(existing_stmt)).scalar_one_or_none()
        raise

    if commit:
        await db.commit()
    return notif


async def list_notifications(
    db: AsyncSession,
    user: User,
    *,
    unread_only: bool = False,
    limit: int = 50,
) -> Dict[str, Any]:
    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, true)"),
        {"tid": str(user.tenant_id)},
    )
    stmt = select(Notification).where(
        Notification.user_id == user.id,
        Notification.tenant_id == user.tenant_id,
    )
    if unread_only:
        stmt = stmt.where(Notification.is_read.is_(False))
    stmt = stmt.order_by(Notification.created_at.desc()).limit(max(1, min(limit, 100)))
    items = (await db.execute(stmt)).scalars().all()

    unread_count = await get_unread_count(db, user)
    return {
        "notifications": [serialize_notification(n) for n in items],
        "unread_count": unread_count,
        "total_returned": len(items),
    }


async def get_unread_count(db: AsyncSession, user: User) -> int:
    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, true)"),
        {"tid": str(user.tenant_id)},
    )
    stmt = select(func.count(Notification.id)).where(
        Notification.user_id == user.id,
        Notification.tenant_id == user.tenant_id,
        Notification.is_read.is_(False),
    )
    return int((await db.execute(stmt)).scalar() or 0)


async def get_notification_detail(
    db: AsyncSession,
    user: User,
    notification_id: str,
) -> Optional[Notification]:
    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, true)"),
        {"tid": str(user.tenant_id)},
    )
    stmt = select(Notification).where(
        Notification.id == notification_id,
        Notification.user_id == user.id,
        Notification.tenant_id == user.tenant_id,
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def mark_notification_read(
    db: AsyncSession,
    user: User,
    notification_id: str,
) -> Optional[Notification]:
    notif = await get_notification_detail(db, user, notification_id)
    if not notif:
        return None
    if not notif.is_read:
        notif.is_read = True
        notif.read_at = datetime.now(timezone.utc)
        await db.commit()
    return notif


async def mark_all_notifications_read(db: AsyncSession, user: User) -> int:
    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, true)"),
        {"tid": str(user.tenant_id)},
    )
    now = datetime.now(timezone.utc)
    stmt = (
        update(Notification)
        .where(
            Notification.user_id == user.id,
            Notification.tenant_id == user.tenant_id,
            Notification.is_read.is_(False),
        )
        .values(is_read=True, read_at=now)
    )
    res = await db.execute(stmt)
    await db.commit()
    return int(res.rowcount or 0)

