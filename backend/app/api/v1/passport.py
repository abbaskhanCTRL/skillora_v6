from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.models import User
from app.services.passport_service import (
    build_skill_passport,
    create_passport_share_link,
    export_passport_pdf,
    list_passport_share_links,
    resolve_shared_passport,
    revoke_passport_share_link,
    verify_passport_integrity,
)

router = APIRouter(prefix="/passport", tags=["Portable Skill Passport"])


class PassportExportRequest(BaseModel):
    sections: Optional[List[str]] = None
    format: str = "json"  # json or pdf


class PassportShareCreateRequest(BaseModel):
    label: str = Field(default="Portable Skill Passport Share", min_length=2, max_length=160)
    sections: Optional[List[str]] = None
    expires_in_days: int = Field(default=14, ge=1, le=180)


@router.get("")
@router.get("/")
async def get_skill_passport(
    sections: Optional[str] = Query(default=None, description="Comma-separated passport sections to include"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Return candidate-selectable portable skill passport without raw resume text."""
    sec_list = [s.strip() for s in sections.split(",") if s.strip()] if sections else None
    return await build_skill_passport(db, user, selected_sections=sec_list)


@router.post("/export")
async def export_skill_passport(
    req: Optional[PassportExportRequest] = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Export portable skill passport as JSON or ReportLab PDF."""
    body = req or PassportExportRequest()
    passport = await build_skill_passport(db, user, selected_sections=body.sections)
    if body.format.strip().lower() == "pdf":
        pdf_bytes = export_passport_pdf(passport)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": 'attachment; filename="skillora_skill_passport.pdf"'},
        )
    return passport


@router.get("/pdf")
async def download_passport_pdf(
    sections: Optional[str] = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Direct PDF download of portable skill passport."""
    sec_list = [s.strip() for s in sections.split(",") if s.strip()] if sections else None
    passport = await build_skill_passport(db, user, selected_sections=sec_list)
    pdf_bytes = export_passport_pdf(passport)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="skillora_skill_passport.pdf"'},
    )


@router.post("/verify")
async def verify_exported_passport(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Verify HMAC-SHA256 tamper-evidence envelope on an exported Skillora Skill Passport."""
    target = payload.get("passport") if isinstance(payload.get("passport"), dict) else payload
    return verify_passport_integrity(target)


@router.get("/shares")
async def list_my_passport_shares(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    return {"shares": await list_passport_share_links(db, user)}


@router.post("/shares", status_code=201)
async def create_my_passport_share(
    req: PassportShareCreateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    return await create_passport_share_link(
        db,
        user,
        label=req.label,
        selected_sections=req.sections,
        expires_in_days=req.expires_in_days,
    )


@router.post("/shares/{link_id}/revoke")
async def revoke_my_passport_share(
    link_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return await revoke_passport_share_link(db, user, link_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/shared/{token}")
async def access_shared_passport(
    token: str,
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Read-only recipient view via active revocable token (excludes raw resume text)."""
    try:
        return await resolve_shared_passport(db, token)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


