"""Open Integration Platform router (Task L)."""
from __future__ import annotations

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rbac import require_permission
from app.models.models import User
from app.services.integration_service import (
    INTEGRATION_CATALOG,
    create_integration_token,
    create_webhook_endpoint,
    dispatch_webhook_event,
    export_user_portable_bundle,
    import_user_portable_data,
    list_integration_tokens,
    list_webhooks_and_deliveries,
    revoke_integration_token,
    rotate_webhook_secret,
)

router = APIRouter(prefix="/integrations", tags=["Open Integration Platform"])


class StoreIntegrationTokenRequest(BaseModel):
    provider: str = Field(..., min_length=2, max_length=60)
    label: str = Field(..., min_length=2, max_length=120)
    token: str = Field(..., min_length=6, max_length=512)
    scopes: List[str] = Field(default_factory=list)


class UserImportBundleRequest(BaseModel):
    skills: Optional[List[Dict[str, Any]]] = None
    portfolio: Optional[List[Dict[str, Any]]] = None


class CreateWebhookRequest(BaseModel):
    url: str = Field(..., min_length=8, max_length=512)
    events: List[str] = Field(default_factory=lambda: ["passport.exported", "plan.milestone_completed"])


class DispatchWebhookRequest(BaseModel):
    event_type: str = Field(default="test.ping", max_length=80)
    payload: Optional[Dict[str, Any]] = None
    deliver_http: bool = False


@router.get("/catalog")
async def get_integration_catalog(
    user: User = Depends(require_permission("integrations", "read")),
) -> Dict[str, Any]:
    return {
        "integrations": INTEGRATION_CATALOG,
        "policy": "Zero paid proprietary connectors. User-supplied tokens are encrypted via pgcrypto PGP_SYM.",
    }


@router.get("/tokens")
async def get_my_integration_tokens(
    user: User = Depends(require_permission("integrations", "read")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    return {"tokens": await list_integration_tokens(db, user)}


@router.post("/tokens", status_code=201)
async def store_my_integration_token(
    req: StoreIntegrationTokenRequest,
    user: User = Depends(require_permission("integrations", "create")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return await create_integration_token(
            db,
            user,
            provider=req.provider,
            label=req.label,
            token_plaintext=req.token,
            scopes=req.scopes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/tokens/{token_id}/revoke")
async def revoke_my_integration_token(
    token_id: str,
    user: User = Depends(require_permission("integrations", "update")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return await revoke_integration_token(db, user, token_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/import")
async def import_user_data_bundle(
    req: UserImportBundleRequest,
    user: User = Depends(require_permission("integrations", "create")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return await import_user_portable_data(db, user, skills=req.skills, portfolio=req.portfolio)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.get("/export")
async def export_user_data_bundle(
    user: User = Depends(require_permission("integrations", "read")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    return await export_user_portable_bundle(db, user)


@router.get("/webhooks")
async def get_my_webhooks(
    user: User = Depends(require_permission("integrations", "read")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    return await list_webhooks_and_deliveries(db, user)


@router.post("/webhooks", status_code=201)
async def register_my_webhook(
    req: CreateWebhookRequest,
    user: User = Depends(require_permission("integrations", "create")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return await create_webhook_endpoint(db, user, url=req.url, events=req.events)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/webhooks/{endpoint_id}/rotate-secret")
async def rotate_my_webhook_secret(
    endpoint_id: str,
    user: User = Depends(require_permission("integrations", "update")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return await rotate_webhook_secret(db, user, endpoint_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/webhooks/{endpoint_id}/dispatch")
async def trigger_webhook_dispatch(
    endpoint_id: str,
    req: DispatchWebhookRequest,
    user: User = Depends(require_permission("integrations", "update")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return await dispatch_webhook_event(
            db,
            user,
            endpoint_id,
            event_type=req.event_type,
            payload=req.payload,
            deliver_http=req.deliver_http,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

