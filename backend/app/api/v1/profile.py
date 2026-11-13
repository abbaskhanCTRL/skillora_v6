from typing import Any, Dict, List
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.models import User
from app.schemas.schemas import CandidateProfileUpdateRequest
from app.services.profile_service import (
    ensure_tenant_rls,
    get_or_create_profile,
    serialize_profile,
    update_profile,
)

router = APIRouter(prefix="/profile", tags=["Candidate Profile"])


@router.get("")
async def get_candidate_profile(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Retrieve persistent candidate profile with distinct resume vs user-confirmed sources."""
    profile = await get_or_create_profile(db, user)
    payload = await serialize_profile(db, user, profile)
    await ensure_tenant_rls(db, user.tenant_id)
    await db.commit()
    return payload


@router.put("")
async def replace_candidate_profile(
    req: CandidateProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Full update of candidate profile fields."""
    return await update_profile(db, user, req.model_dump(exclude_unset=False), partial=False)


@router.patch("")
async def patch_candidate_profile(
    req: CandidateProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Partial update of candidate profile fields."""
    return await update_profile(db, user, req.model_dump(exclude_unset=True), partial=True)


@router.get("/history")
async def get_profile_history(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Return recorded provenance-tagged profile change history."""
    profile = await get_or_create_profile(db, user)
    await ensure_tenant_rls(db, user.tenant_id)
    await db.commit()
    history: List[Dict[str, Any]] = list(profile.profile_history or [])
    history.reverse()
    return {
        "profile_id": profile.id,
        "history": history,
    }

