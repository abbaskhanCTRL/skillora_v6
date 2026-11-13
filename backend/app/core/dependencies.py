from datetime import datetime, timezone
from typing import Optional
from fastapi import Depends, HTTPException, Header, Request, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text
import structlog

from app.core.database import get_db
from app.core.security import decode_token, verify_api_key
from app.models.models import User

logger = structlog.get_logger(__name__)

async def get_current_user(
    request: Request,
    authorization: Optional[str] = Header(None),
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
    db: AsyncSession = Depends(get_db)
) -> User:
    """
    Extracts and authenticates current user identity via JWT Bearer, Cookie, or X-API-Key.
    Enforces Section 1.7:
      - Never trusts client-supplied user_id / tenant_id
      - Deterministically rejects conflicting JWT and API-key identities
      - Sets PostgreSQL session-scoped RLS tenant context
    """
    jwt_user = None
    api_key_user = None

    # Resolve token from cookie if header is omitted
    if not authorization and request:
        cookie_token = request.cookies.get("skillora_access_token")
        if cookie_token:
            authorization = f"Bearer {cookie_token}"

    # 1. Process JWT Bearer Token if present
    if authorization and authorization.startswith("Bearer "):
        token = authorization.split(" ", 1)[1].strip()
        payload = decode_token(token)
        if not payload or "sub" not in payload or payload.get("token_type", "access") != "access":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired access token",
                headers={"WWW-Authenticate": "Bearer"},
            )
        user_id = payload["sub"]
        tenant_id = payload.get("tenant_id")
        if tenant_id:
            await db.execute(
                text("SELECT set_config('app.current_tenant', :tid, true)"),
                {"tid": str(tenant_id)}
            )
        res = await db.execute(select(User).where(User.id == user_id))
        jwt_user = res.scalar_one_or_none()
        if not jwt_user or not jwt_user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User account inactive or not found",
                headers={"WWW-Authenticate": "Bearer"},
            )

    # 2. Process API Key if present (Pre-tenant lookup via SECURITY DEFINER function)
    if x_api_key:
        key_val = x_api_key.strip()
        if not key_val.startswith("sk_") or "." not in key_val:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid API key format"
            )
        prefix = key_val.split(".", 1)[0].replace("sk_", "")
        res = await db.execute(
            text("SELECT id, tenant_id, user_id, key_digest, scopes, rate_tier, is_revoked, expires_at FROM lookup_api_key_for_auth(:pfx)"),
            {"pfx": prefix}
        )
        matching_key_row = None
        now_utc = datetime.now(timezone.utc)
        for row in res.fetchall():
            k_digest = row[3]
            is_revoked = bool(row[6])
            expires_at = row[7]
            if expires_at is not None and expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            if is_revoked or (expires_at is not None and expires_at <= now_utc):
                continue
            if verify_api_key(key_val, k_digest):
                matching_key_row = row
                break

        if not matching_key_row:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or revoked API key"
            )

        k_tenant_id = matching_key_row[1]
        k_user_id = matching_key_row[2]

        await db.execute(
            text("SELECT set_config('app.current_tenant', :tid, true)"),
            {"tid": str(k_tenant_id)}
        )
        user_res = await db.execute(select(User).where(User.id == k_user_id))
        api_key_user = user_res.scalar_one_or_none()
        if not api_key_user or not api_key_user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User associated with API key not found or inactive"
            )

    # 3. Conflict Detection (Section 1.7: conflicting JWT + API-key identities rejected deterministically)
    if jwt_user and api_key_user:
        if jwt_user.id != api_key_user.id or jwt_user.tenant_id != api_key_user.tenant_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Conflicting authentication credentials provided (JWT and API key point to different identities)"
            )
        effective_user = jwt_user
    elif jwt_user:
        effective_user = jwt_user
    elif api_key_user:
        effective_user = api_key_user
    else:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # 4. Set Session-Scoped RLS Tenant Context (persists across transaction commits)
    try:
        await db.execute(
            text("SELECT set_config('app.current_tenant', :tid, false)"),
            {"tid": str(effective_user.tenant_id)}
        )
    except Exception as exc:
        logger.warning("session_tenant_context_set_failed", error=str(exc))

    return effective_user


async def get_optional_current_user(
    request: Request,
    authorization: Optional[str] = Header(None),
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
    db: AsyncSession = Depends(get_db)
) -> Optional[User]:
    """
    Returns authenticated user if valid credentials are provided,
    or None when unauthenticated. Never falls back to any demo user.
    """
    cookie_token = request.cookies.get("skillora_access_token") if request else None
    if not authorization and not x_api_key and not cookie_token:
        return None
    try:
        return await get_current_user(
            request=request,
            authorization=authorization,
            x_api_key=x_api_key,
            db=db,
        )
    except HTTPException:
        return None
