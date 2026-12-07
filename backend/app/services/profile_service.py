"""Persistent candidate profile management with explicit provenance and audit history."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.ml.extractor import estimate_candidate_years
from app.ml.taxonomy import taxonomy_service
from app.models.models import AuditLog, CandidateProfile, Resume, User


DEFAULT_PREFERENCES: Dict[str, Any] = {
    "target_weekly_hours": 8,
    "learning_style": "hands_on",
    "ai_copilot_enabled": True,
    "proactive_copilot_enabled": True,
    "allow_ollama_llm": True,
    "email_digest": False,
    "show_confidence_warnings": True,
}

VALID_SKILL_SOURCES = {"user_confirmed", "manual", "resume_extracted", "inferred"}


async def ensure_tenant_rls(db: AsyncSession, tenant_id: str) -> None:
    """Re-assert transaction-local RLS tenant context on AsyncSession."""
    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, true)"),
        {"tid": str(tenant_id)},
    )


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize_confirmed_skills(raw_skills: Optional[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """Normalize user-confirmed skills against canonical taxonomy without inventing confidence."""
    if not raw_skills:
        return []
    seen: set[str] = set()
    normalized: List[Dict[str, Any]] = []
    for entry in raw_skills:
        if not isinstance(entry, dict):
            continue
        raw_name = str(entry.get("skill_name") or entry.get("name") or "").strip()
        if not raw_name:
            continue
        norm = taxonomy_service.normalize_skill(raw_name)
        cid = norm[0] if norm else None
        cname = norm[1] if norm else raw_name
        canonical_id = str(entry.get("canonical_skill_id") or cid or "").strip() or None
        display_name = cname if cid else raw_name
        dedup_key = (canonical_id or display_name).lower()
        if dedup_key in seen:
            continue
        seen.add(dedup_key)

        prof_raw = entry.get("proficiency")
        proficiency: Optional[float] = None
        if prof_raw is not None:
            try:
                p_val = float(prof_raw)
                proficiency = round(max(0.0, min(1.0, p_val if p_val <= 1.0 else p_val / 5.0)), 3)
            except (TypeError, ValueError):
                proficiency = None

        src = str(entry.get("source") or "user_confirmed").strip()
        if src not in VALID_SKILL_SOURCES:
            src = "user_confirmed"

        normalized.append(
            {
                "canonical_skill_id": canonical_id,
                "skill_name": display_name,
                "proficiency": proficiency,
                "source": src,
                "notes": str(entry.get("notes") or "").strip() or None,
                "updated_at": str(entry.get("updated_at") or _utc_iso()),
            }
        )
    return normalized


def _normalize_structured_entries(entries: Optional[List[Dict[str, Any]]], kind: str) -> List[Dict[str, Any]]:
    """Sanitize experience or education entries while preserving provenance."""
    if not entries:
        return []
    out: List[Dict[str, Any]] = []
    for item in entries:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or item.get("degree") or item.get("role") or "").strip()
        org = str(item.get("organization") or item.get("company") or item.get("institution") or "").strip()
        if not title and not org:
            continue
        src = str(item.get("source") or "user_confirmed").strip()
        if src not in {"user_confirmed", "manual", "resume_extracted", "inferred"}:
            src = "user_confirmed"
        cleaned: Dict[str, Any] = {
            "title": title,
            "organization": org,
            "start_date": str(item.get("start_date") or "").strip() or None,
            "end_date": str(item.get("end_date") or "").strip() or None,
            "dates": str(item.get("dates") or "").strip() or None,
            "period": str(item.get("period") or "").strip() or None,
            "duration": str(item.get("duration") or "").strip() or None,
            "year": str(item.get("year") or "").strip() or None,
            "description": str(item.get("description") or "").strip() or None,
            "source": src,
            "entry_type": kind,
        }
        if kind == "experience" and item.get("years") is not None:
            try:
                cleaned["years"] = round(max(0.0, min(60.0, float(item["years"]))), 2)
            except (TypeError, ValueError):
                pass
        out.append(cleaned)
    return out


def compute_completion(
    profile: CandidateProfile,
    has_resume: bool,
    resume_skills_count: int,
) -> Tuple[int, bool, Dict[str, bool]]:
    """Compute transparent profile completion percentage from stored evidence."""
    checks = {
        "identity": bool((profile.display_name or "").strip() and (profile.headline or "").strip()),
        "target_role": bool((profile.target_role or "").strip()),
        "career_context": bool(
            (profile.career_summary or "").strip()
            or (profile.preferred_locations or [])
            or (profile.preferred_employment_type or "").strip()
        ),
        "experience": bool(profile.experience_years is not None or (profile.experience_entries or [])),
        "education": bool(profile.education_entries or []),
        "skills": bool((profile.user_confirmed_skills or []) or resume_skills_count > 0),
        "resume_linked": bool(has_resume),
    }
    weights = {
        "identity": 15,
        "target_role": 20,
        "career_context": 15,
        "experience": 15,
        "education": 10,
        "skills": 15,
        "resume_linked": 10,
    }
    pct = sum(weights[k] for k, ok in checks.items() if ok)
    return pct, pct >= 70, checks


async def get_or_create_profile(db: AsyncSession, user: User) -> CandidateProfile:
    """Fetch tenant-scoped user profile or create an initial persistent record."""
    await ensure_tenant_rls(db, user.tenant_id)
    stmt = select(CandidateProfile).where(
        CandidateProfile.tenant_id == user.tenant_id,
        CandidateProfile.user_id == user.id,
    )
    res = await db.execute(stmt)
    profile = res.scalar_one_or_none()
    if profile is not None:
        return profile

    default_name = getattr(user, "full_name", None) or (
        (user.email or "").split("@")[0].replace(".", " ").title() if getattr(user, "email", None) else None
    )
    profile = CandidateProfile(
        tenant_id=user.tenant_id,
        user_id=user.id,
        display_name=default_name,
        preferred_locations=[],
        career_interests=[],
        experience_entries=[],
        education_entries=[],
        user_confirmed_skills=[],
        preferences=dict(DEFAULT_PREFERENCES),
        profile_history=[
            {
                "timestamp": _utc_iso(),
                "action": "PROFILE_INITIALIZED",
                "source": "system_init",
                "changed_fields": ["display_name"],
                "note": "Initialized persistent candidate profile.",
            }
        ],
    )
    db.add(profile)
    await db.flush()
    return profile


async def _load_candidate_resumes(db: AsyncSession, user: User) -> List[Resume]:
    await ensure_tenant_rls(db, user.tenant_id)
    stmt = (
        select(Resume)
        .where(Resume.tenant_id == user.tenant_id, Resume.user_id == user.id)
        .options(selectinload(Resume.skills))
        .order_by(Resume.created_at.desc())
    )
    res = await db.execute(stmt)
    return list(res.scalars().all())


def _extract_resume_evidence(resume: Optional[Resume]) -> Tuple[List[Dict[str, Any]], Optional[float]]:
    if resume is None:
        return [], None
    skills_out: List[Dict[str, Any]] = []
    for cs in resume.skills or []:
        if cs.review_status == "rejected":
            continue
        skills_out.append(
            {
                "canonical_skill_id": cs.canonical_id,
                "skill_name": cs.skill_name,
                "confidence": cs.confidence,
                "proficiency": cs.self_proficiency,
                "section": cs.section,
                "source": "resume_extracted",
                "evidence_snippet": cs.sentence_text,
            }
        )
    years = None
    if resume.raw_text:
        years = estimate_candidate_years(resume.raw_text, resume.parsed_sections or {})
    return skills_out, years


async def serialize_profile(db: AsyncSession, user: User, profile: CandidateProfile) -> Dict[str, Any]:
    """Build full profile payload with strict provenance separation."""
    resumes = await _load_candidate_resumes(db, user)
    active_resume: Optional[Resume] = None
    auto_selected = False
    if profile.selected_resume_id:
        for r in resumes:
            if r.id == profile.selected_resume_id:
                active_resume = r
                break
    if active_resume is None and resumes:
        active_resume = resumes[0]
        auto_selected = True

    resume_skills, resume_years = _extract_resume_evidence(active_resume)
    pct, is_completed, breakdown = compute_completion(
        profile,
        has_resume=active_resume is not None,
        resume_skills_count=len(resume_skills),
    )

    if profile.completion_pct != pct or profile.is_completed != is_completed:
        profile.completion_pct = pct
        profile.is_completed = is_completed
        profile.updated_at = datetime.now(timezone.utc)
        await db.flush()

    merged_prefs = {**DEFAULT_PREFERENCES, **(profile.preferences or {})}
    return {
        "id": profile.id,
        "user_id": profile.user_id,
        "email": user.email,
        "display_name": profile.display_name,
        "headline": profile.headline,
        "career_summary": profile.career_summary,
        "target_role": profile.target_role,
        "target_career_path": profile.target_career_path,
        "preferred_locations": profile.preferred_locations or [],
        "preferred_employment_type": profile.preferred_employment_type,
        "career_interests": profile.career_interests or [],
        "experience_years": profile.experience_years,
        "experience_years_source": "user_confirmed" if profile.experience_years is not None else ("inferred" if resume_years is not None else None),
        "resume_experience_years": resume_years,
        "experience_entries": profile.experience_entries or [],
        "education_entries": profile.education_entries or [],
        "user_confirmed_skills": profile.user_confirmed_skills or [],
        "resume_extracted_skills": resume_skills,
        "selected_resume_id": active_resume.id if active_resume else None,
        "selected_resume_filename": active_resume.filename if active_resume else None,
        "selected_resume_auto_fallback": auto_selected,
        "available_resumes": [
            {
                "id": r.id,
                "filename": r.filename,
                "created_at": r.created_at.isoformat() if r.created_at else None,
                "skills_count": len(r.skills or []),
            }
            for r in resumes
        ],
        "completion_pct": pct,
        "is_completed": is_completed,
        "completion_breakdown": breakdown,
        "preferences": merged_prefs,
        "history_count": len(profile.profile_history or []),
        "created_at": profile.created_at.isoformat() if profile.created_at else None,
        "updated_at": profile.updated_at.isoformat() if profile.updated_at else None,
    }


async def update_profile(
    db: AsyncSession,
    user: User,
    updates: Dict[str, Any],
    partial: bool = True,
) -> Dict[str, Any]:
    """Update persistent CandidateProfile and record provenance-tagged change history."""
    profile = await get_or_create_profile(db, user)
    changed_fields: List[str] = []

    if "selected_resume_id" in updates:
        rid = updates["selected_resume_id"]
        if rid is not None and rid != "":
            res = await db.execute(
                select(Resume).where(
                    Resume.id == rid,
                    Resume.tenant_id == user.tenant_id,
                    Resume.user_id == user.id,
                )
            )
            owned_resume = res.scalar_one_or_none()
            if not owned_resume:
                raise HTTPException(status_code=404, detail="Selected resume not found for user")
            if profile.selected_resume_id != rid:
                profile.selected_resume_id = rid
                changed_fields.append("selected_resume_id")
        elif profile.selected_resume_id is not None:
            profile.selected_resume_id = None
            changed_fields.append("selected_resume_id")

    scalar_fields = [
        "display_name",
        "headline",
        "career_summary",
        "target_role",
        "target_career_path",
        "preferred_employment_type",
    ]
    for field in scalar_fields:
        if field in updates or not partial:
            val = updates.get(field)
            cleaned = str(val).strip() if val is not None else None
            if cleaned == "":
                cleaned = None
            if getattr(profile, field) != cleaned:
                setattr(profile, field, cleaned)
                changed_fields.append(field)

    if "experience_years" in updates or not partial:
        raw_yrs = updates.get("experience_years")
        yrs: Optional[float] = None
        if raw_yrs is not None and raw_yrs != "":
            yrs = round(max(0.0, min(60.0, float(raw_yrs))), 2)
        if profile.experience_years != yrs:
            profile.experience_years = yrs
            changed_fields.append("experience_years")

    if "preferred_locations" in updates or not partial:
        locs = [str(x).strip() for x in (updates.get("preferred_locations") or []) if str(x).strip()]
        if (profile.preferred_locations or []) != locs:
            profile.preferred_locations = locs
            changed_fields.append("preferred_locations")

    if "career_interests" in updates or not partial:
        interests = [str(x).strip() for x in (updates.get("career_interests") or []) if str(x).strip()]
        if (profile.career_interests or []) != interests:
            profile.career_interests = interests
            changed_fields.append("career_interests")

    if "experience_entries" in updates or not partial:
        exp_entries = _normalize_structured_entries(updates.get("experience_entries"), "experience")
        if (profile.experience_entries or []) != exp_entries:
            profile.experience_entries = exp_entries
            changed_fields.append("experience_entries")

    if "education_entries" in updates or not partial:
        edu_entries = _normalize_structured_entries(updates.get("education_entries"), "education")
        if (profile.education_entries or []) != edu_entries:
            profile.education_entries = edu_entries
            changed_fields.append("education_entries")

    if "user_confirmed_skills" in updates or not partial:
        skills = _normalize_confirmed_skills(updates.get("user_confirmed_skills"))
        if (profile.user_confirmed_skills or []) != skills:
            profile.user_confirmed_skills = skills
            changed_fields.append("user_confirmed_skills")

    if "preferences" in updates and isinstance(updates["preferences"], dict):
        merged = {**DEFAULT_PREFERENCES, **(profile.preferences or {}), **updates["preferences"]}
        if (profile.preferences or {}) != merged:
            profile.preferences = merged
            changed_fields.append("preferences")

    if changed_fields:
        history = list(profile.profile_history or [])
        history.append(
            {
                "timestamp": _utc_iso(),
                "action": "PROFILE_UPDATED",
                "source": "user_confirmed",
                "changed_fields": changed_fields,
                "note": updates.get("change_note") or f"Updated {', '.join(changed_fields)}",
            }
        )
        profile.profile_history = history[-50:]
        profile.updated_at = datetime.now(timezone.utc)

        db.add(
            AuditLog(
                tenant_id=user.tenant_id,
                user_id=user.id,
                action="CANDIDATE_PROFILE_UPDATED",
                resource_type="candidate_profile",
                resource_id=profile.id,
            )
        )

    await db.flush()
    if changed_fields and profile.selected_resume_id:
        if "user_confirmed_skills" in changed_fields or "target_role" in changed_fields:
            try:
                from app.services.pipeline_service import match_and_analyze_resume
                new_analysis = await match_and_analyze_resume(
                    profile.selected_resume_id, user.id, user.tenant_id, db
                )
                if new_analysis:
                    await db.commit()
            except Exception as re_err:
                import structlog
                structlog.get_logger(__name__).warning("profile_change_reanalysis_failed", error=str(re_err))

    payload = await serialize_profile(db, user, profile)
    await ensure_tenant_rls(db, user.tenant_id)
    await db.commit()
    return payload


async def update_preferences(db: AsyncSession, user: User, pref_updates: Dict[str, Any]) -> Dict[str, Any]:
    """Update persistent user preferences inside CandidateProfile."""
    profile = await get_or_create_profile(db, user)
    allowed_keys = set(DEFAULT_PREFERENCES.keys())
    sanitized = {k: v for k, v in pref_updates.items() if k in allowed_keys}
    merged = {**DEFAULT_PREFERENCES, **(profile.preferences or {}), **sanitized}
    profile.preferences = merged
    profile.updated_at = datetime.now(timezone.utc)
    history = list(profile.profile_history or [])
    history.append(
        {
            "timestamp": _utc_iso(),
            "action": "PREFERENCES_UPDATED",
            "source": "user_confirmed",
            "changed_fields": sorted(sanitized.keys()),
            "note": "Updated candidate application preferences.",
        }
    )
    profile.profile_history = history[-50:]
    db.add(
        AuditLog(
            tenant_id=user.tenant_id,
            user_id=user.id,
            action="USER_PREFERENCES_UPDATED",
            resource_type="candidate_profile",
            resource_id=profile.id,
        )
    )
    await db.flush()
    await ensure_tenant_rls(db, user.tenant_id)
    await db.commit()
    return merged
