from typing import Any, Dict, List, Optional
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text, update

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.rbac import require_permission
from app.core.security import generate_api_key
from app.models.models import (
    Analysis,
    ApiKey,
    AuditLog,
    CandidateProfile,
    CandidateProjectProgress,
    CandidateShare,
    CandidateSkill,
    CareerOutcome,
    ConsentRecord,
    Notification,
    Resume,
    RoadmapItem,
    SkillAssessmentAttempt,
    User,
)
from app.schemas.schemas import UserPreferencesUpdateRequest
from app.services.profile_service import (
    DEFAULT_PREFERENCES,
    ensure_tenant_rls,
    get_or_create_profile,
    update_preferences,
)

router = APIRouter(prefix="/settings", tags=["Settings & API Keys"])

class ApiKeyReq(BaseModel):
    name: Optional[str] = "Default API Key"

@router.get("/api-keys")
async def list_api_keys(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> List[Dict[str, Any]]:
    stmt = (
        select(ApiKey)
        .where(ApiKey.tenant_id == user.tenant_id, ApiKey.is_revoked == False)
        .order_by(ApiKey.created_at.desc())
    )
    res = await db.execute(stmt)
    keys = res.scalars().all()
    return [
        {
            "id": k.id,
            "name": k.name,
            "secret": f"{k.prefix}********************",
            "last_used_at": None,
        }
        for k in keys
    ]

@router.post("/api-keys")
async def create_api_key(
    req: ApiKeyReq,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    generated = generate_api_key()
    api_key = ApiKey(
        tenant_id=user.tenant_id,
        user_id=user.id,
        name=req.name or "Developer API Key",
        prefix=generated["prefix"],
        key_digest=generated["key_digest"],
        scopes=["*"],
        rate_tier="standard",
        is_revoked=False,
    )
    db.add(api_key)

    audit = AuditLog(
        tenant_id=user.tenant_id,
        user_id=user.id,
        action="API_KEY_CREATED",
        resource_type="api_key",
        resource_id=api_key.id,
    )
    db.add(audit)
    await db.commit()

    return {
        "id": api_key.id,
        "name": api_key.name,
        "secret": generated["full_key"],
        "last_used_at": None,
    }

@router.delete("/api-keys/{key_id}")
async def revoke_api_key(
    key_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(ApiKey).where(ApiKey.id == key_id, ApiKey.tenant_id == user.tenant_id)
    res = await db.execute(stmt)
    key_rec = res.scalar_one_or_none()
    if not key_rec:
        raise HTTPException(status_code=404, detail="API key not found")

    key_rec.is_revoked = True
    audit = AuditLog(
        tenant_id=user.tenant_id,
        user_id=user.id,
        action="API_KEY_REVOKED",
        resource_type="api_key",
        resource_id=key_id,
    )
    db.add(audit)
    await db.commit()
    return {"message": "Key revoked successfully"}


@router.get("/preferences")
async def get_user_preferences(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Retrieve persistent user preferences stored on CandidateProfile."""
    profile = await get_or_create_profile(db, user)
    await ensure_tenant_rls(db, user.tenant_id)
    await db.commit()
    return {**DEFAULT_PREFERENCES, **(profile.preferences or {})}


@router.patch("/preferences")
async def patch_user_preferences(
    req: UserPreferencesUpdateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Persist updated user preferences."""
    return await update_preferences(db, user, req.model_dump(exclude_unset=True))


CONSENT_PURPOSES: Dict[str, Dict[str, str]] = {
    "research_outcomes": {
        "label": "Outcome & Cohort Evaluation Consent",
        "description": "Allow anonymized readiness vs application outcome telemetry in aggregate cohorts (n >= 30 only).",
    },
    "recruiter_sharing": {
        "label": "Recruiter Share Authorization",
        "description": "Permit generating scoped read-only recruiter sharing links for your career profile and analyses.",
    },
    "optional_ai_processing": {
        "label": "Optional Local AI Enhancement",
        "description": "Allow optional local Ollama / LLM narrative refinement when enabled.",
    },
    "product_analytics": {
        "label": "Privacy-Preserving Product Diagnostics",
        "description": "Allow strictly non-PII diagnostic metrics within your workspace.",
    },
}


class ConsentUpdatePayload(BaseModel):
    consents: Dict[str, bool]


@router.get("/consents")
async def list_consents(
    user: User = Depends(require_permission("settings", "read")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    await ensure_tenant_rls(db, user.tenant_id)
    rows = (
        await db.execute(
            select(ConsentRecord).where(
                ConsentRecord.user_id == user.id,
                ConsentRecord.tenant_id == user.tenant_id,
            )
        )
    ).scalars().all()
    by_purpose = {r.purpose: r for r in rows}

    items: List[Dict[str, Any]] = []
    for purpose, meta in CONSENT_PURPOSES.items():
        rec = by_purpose.get(purpose)
        items.append(
            {
                "purpose": purpose,
                "label": meta["label"],
                "description": meta["description"],
                "granted": bool(rec.granted) if rec else False,
                "version": rec.version if rec else "1.0",
                "granted_at": rec.granted_at.isoformat() if rec and rec.granted_at else None,
                "revoked_at": rec.revoked_at.isoformat() if rec and rec.revoked_at else None,
                "updated_at": rec.updated_at.isoformat() if rec and rec.updated_at else None,
            }
        )
    return {"data": items, "consents": items}


@router.patch("/consents")
@router.post("/consents")
async def update_consents(
    req: ConsentUpdatePayload,
    user: User = Depends(require_permission("settings", "update")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    await ensure_tenant_rls(db, user.tenant_id)
    now = datetime.now(timezone.utc)
    unknown = [p for p in req.consents.keys() if p not in CONSENT_PURPOSES]
    if unknown:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unknown consent purposes: {unknown}",
        )

    existing_rows = (
        await db.execute(
            select(ConsentRecord).where(
                ConsentRecord.user_id == user.id,
                ConsentRecord.tenant_id == user.tenant_id,
            )
        )
    ).scalars().all()
    by_purpose = {r.purpose: r for r in existing_rows}

    for purpose, granted in req.consents.items():
        flag = bool(granted)
        rec = by_purpose.get(purpose)
        if rec is None:
            rec = ConsentRecord(
                id=str(uuid.uuid4()),
                tenant_id=user.tenant_id,
                user_id=user.id,
                purpose=purpose,
                granted=flag,
                version="1.0",
                granted_at=now if flag else None,
                revoked_at=None if flag else now,
                created_at=now,
                updated_at=now,
            )
            db.add(rec)
            by_purpose[purpose] = rec
        else:
            rec.granted = flag
            rec.version = "1.0"
            if flag:
                rec.granted_at = now
                rec.revoked_at = None
            else:
                rec.revoked_at = now
            rec.updated_at = now

        if purpose == "research_outcomes":
            await db.execute(
                update(CareerOutcome)
                .where(CareerOutcome.user_id == user.id, CareerOutcome.tenant_id == user.tenant_id)
                .values(
                    consent_research=flag,
                    consent_version="1.0",
                    consent_updated_at=now,
                    consent_revoked_at=None if flag else now,
                )
            )
        elif purpose == "recruiter_sharing" and not flag:
            await db.execute(
                update(CandidateShare)
                .where(
                    CandidateShare.candidate_user_id == user.id,
                    CandidateShare.tenant_id == user.tenant_id,
                    CandidateShare.status == "active",
                )
                .values(status="revoked", revoked_at=now, updated_at=now)
            )

    db.add(
        AuditLog(
            tenant_id=user.tenant_id,
            user_id=user.id,
            action="CONSENTS_UPDATED",
            resource_type="consent",
            resource_id=user.id,
        )
    )
    await db.commit()
    return await list_consents(user=user, db=db)


@router.get("/export")
@router.post("/export")
async def export_user_data(
    include_raw_resume: bool = Query(False),
    user: User = Depends(require_permission("settings", "export")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Export authenticated user's career data bundle; excludes raw resume text unless requested."""
    await ensure_tenant_rls(db, user.tenant_id)
    profile = (
        await db.execute(
            select(CandidateProfile).where(CandidateProfile.user_id == user.id)
        )
    ).scalar_one_or_none()
    resumes = (
        await db.execute(
            select(Resume).where(Resume.user_id == user.id, Resume.tenant_id == user.tenant_id)
        )
    ).scalars().all()
    skills = (
        await db.execute(
            select(CandidateSkill).where(CandidateSkill.user_id == user.id)
        )
    ).scalars().all()
    analyses = (
        await db.execute(
            select(Analysis).where(Analysis.user_id == user.id).order_by(Analysis.created_at.desc())
        )
    ).scalars().all()
    analysis_ids = [a.id for a in analyses]
    roadmaps = (
        (
            await db.execute(
                select(RoadmapItem).where(RoadmapItem.analysis_id.in_(analysis_ids))
            )
        )
        .scalars()
        .all()
        if analysis_ids
        else []
    )
    outcomes = (
        await db.execute(
            select(CareerOutcome).where(CareerOutcome.user_id == user.id)
        )
    ).scalars().all()
    assessments = (
        await db.execute(
            select(SkillAssessmentAttempt).where(SkillAssessmentAttempt.user_id == user.id)
        )
    ).scalars().all()
    projects = (
        await db.execute(
            select(CandidateProjectProgress).where(CandidateProjectProgress.user_id == user.id)
        )
    ).scalars().all()
    consents = (
        await db.execute(
            select(ConsentRecord).where(ConsentRecord.user_id == user.id)
        )
    ).scalars().all()
    shares = (
        await db.execute(
            select(CandidateShare).where(CandidateShare.candidate_user_id == user.id)
        )
    ).scalars().all()
    notifs = (
        await db.execute(
            select(Notification).where(Notification.user_id == user.id).order_by(Notification.created_at.desc())
        )
    ).scalars().all()

    db.add(
        AuditLog(
            tenant_id=user.tenant_id,
            user_id=user.id,
            action="USER_DATA_EXPORTED",
            resource_type="user",
            resource_id=user.id,
        )
    )
    await db.commit()

    bundle = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "include_raw_resume": bool(include_raw_resume),
        "account": {
            "id": user.id,
            "tenant_id": user.tenant_id,
            "email": user.email,
            "role": user.role,
            "created_at": user.created_at.isoformat() if user.created_at else None,
        },
        "profile": {
            "display_name": profile.display_name if profile else None,
            "headline": profile.headline if profile else None,
            "target_role": profile.target_role if profile else None,
            "target_career_path": profile.target_career_path if profile else None,
            "experience_years": profile.experience_years if profile else None,
            "preferences": profile.preferences if profile else {},
        },
        "resumes": [
            {
                "id": r.id,
                "filename": r.filename,
                "extraction_quality": r.extraction_quality,
                "parsed_sections": r.parsed_sections or {},
                "raw_text": r.raw_text if include_raw_resume else "[OMITTED — pass include_raw_resume=true to include]",
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in resumes
        ],
        "skills": [
            {
                "id": s.id,
                "skill_name": s.skill_name,
                "canonical_id": s.canonical_id,
                "section": s.section,
                "confidence": s.confidence,
                "self_proficiency": s.self_proficiency,
                "review_status": s.review_status,
            }
            for s in skills
        ],
        "analyses": [
            {
                "id": a.id,
                "job_id": a.job_id,
                "readiness_raw": a.readiness_raw,
                "scoring_version": a.scoring_version,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in analyses
        ],
        "roadmap_items": [
            {
                "id": rm.id,
                "title": rm.title,
                "target_skill": rm.target_skill,
                "progress_status": rm.progress_status,
                "roadmap_version": rm.roadmap_version,
            }
            for rm in roadmaps
        ],
        "outcomes": [
            {
                "id": o.id,
                "target_role": o.target_role,
                "company": o.company,
                "status": o.status,
                "consent_research": bool(o.consent_research),
                "predicted_readiness": o.predicted_readiness,
            }
            for o in outcomes
        ],
        "assessments": [
            {
                "id": asmt.id,
                "skill_name": asmt.skill_name,
                "percentage": asmt.percentage,
                "status": asmt.status,
            }
            for asmt in assessments
        ],
        "projects": [
            {
                "id": prj.id,
                "project_id": prj.project_id,
                "status": prj.status,
            }
            for prj in projects
        ],
        "consents": [
            {
                "purpose": c.purpose,
                "granted": bool(c.granted),
                "version": c.version,
                "granted_at": c.granted_at.isoformat() if c.granted_at else None,
                "revoked_at": c.revoked_at.isoformat() if c.revoked_at else None,
            }
            for c in consents
        ],
        "candidate_shares": [
            {
                "id": sh.id,
                "status": sh.status,
                "shared_resources": sh.shared_resources,
                "expires_at": sh.expires_at.isoformat() if sh.expires_at else None,
            }
            for sh in shares
        ],
        "notifications_count": len(notifs),
    }
    return {"data": bundle, **bundle}


