from typing import Any, Dict, List, Optional, Union
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.models import User
from app.services.market_observatory_service import (
    build_market_observatory,
    check_market_subscriptions_against_new_jobs,
    compare_market_roles,
    create_market_subscription,
    import_user_market_dataset,
    list_market_subscriptions_and_alerts,
)
from app.services.market_service import build_market_snapshot

router = APIRouter(prefix="/market", tags=["Market Intelligence"])


class MarketSubscriptionCreateRequest(BaseModel):
    watch_type: str = Field(..., pattern="^(role|skill)$")
    watch_value: str = Field(..., min_length=1, max_length=160)
    location_filter: Optional[str] = Field(default=None, max_length=120)


class MarketUserImportRequest(BaseModel):
    records: List[Dict[str, Any]] = Field(..., min_length=1, max_length=100)


@router.get("/snapshot")
async def get_market_snapshot(
    skill: Optional[str] = Query(None, description="Optional skill name or canonical ID"),
    role: Optional[str] = Query(None, description="Optional target role filter"),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    return await build_market_snapshot(db, skill=skill, role=role)


@router.get("/observatory")
async def get_market_observatory(
    role: Optional[str] = Query(default=None),
    location: Optional[str] = Query(default=None),
    country: Optional[str] = Query(default=None),
    provenance: Optional[str] = Query(default=None),
    min_emerging_sample: int = Query(default=5, ge=2, le=50),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Return source-aware Advanced Market Observatory analytics with data quality indicator."""
    return await build_market_observatory(
        db,
        role=role,
        location=location,
        country=country,
        provenance=provenance,
        min_emerging_sample=min_emerging_sample,
    )


@router.get("/compare")
async def compare_roles_in_market(
    roles: str = Query(..., description="Comma-separated role titles to compare"),
    location: Optional[str] = Query(default=None),
    provenance: Optional[str] = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    role_list = [r.strip() for r in roles.split(",") if r.strip()]
    if len(role_list) < 2:
        raise HTTPException(status_code=422, detail="Provide at least two comma-separated role titles to compare.")
    return await compare_market_roles(db, roles=role_list, location=location, provenance=provenance)


@router.post("/import", status_code=201)
async def import_user_market_records(
    req: MarketUserImportRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Validate and import tenant-scoped user job records without altering public benchmarks."""
    try:
        return await import_user_market_dataset(db, user, req.records)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.get("/subscriptions")
async def get_market_subscriptions(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    return await list_market_subscriptions_and_alerts(db, user)


@router.post("/subscriptions", status_code=201)
async def subscribe_market_watch(
    req: MarketSubscriptionCreateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    return await create_market_subscription(
        db,
        user,
        watch_type=req.watch_type,
        watch_value=req.watch_value,
        location_filter=req.location_filter,
    )


@router.post("/subscriptions/check")
async def check_market_watch_alerts(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    return await check_market_subscriptions_against_new_jobs(db, user)


@router.get("")
@router.get("/")
async def get_market(
    format: Optional[str] = Query(None),
    skill: Optional[str] = Query(None),
    role: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
) -> Union[List[Dict[str, Any]], Dict[str, Any]]:
    snapshot = await build_market_snapshot(db, skill=skill, role=role)
    if format == "snapshot":
        return snapshot
    return snapshot["series"]
