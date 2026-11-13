"""Shared helper to load candidate skills, proficiencies, and experience years with explicit provenance."""

from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.ml.extractor import estimate_candidate_years
from app.ml.taxonomy import taxonomy_service
from app.models.models import CandidateProfile, CandidateSkill, Resume, User
from app.services.profile_service import ensure_tenant_rls


async def load_candidate_scoring_context(
    db: AsyncSession,
    user: User,
) -> Dict[str, Any]:
    """
    Load unified candidate scoring inputs across analyses, job compare, transitions, and copilot.
    Preserves provenance distinction between resume_extracted and user_confirmed skills/years.
    """
    await ensure_tenant_rls(db, user.tenant_id)

    profile_res = await db.execute(
        select(CandidateProfile).where(
            CandidateProfile.tenant_id == user.tenant_id,
            CandidateProfile.user_id == user.id,
        )
    )
    profile = profile_res.scalar_one_or_none()

    resumes_res = await db.execute(
        select(Resume)
        .where(Resume.tenant_id == user.tenant_id, Resume.user_id == user.id)
        .options(selectinload(Resume.skills))
        .order_by(Resume.created_at.desc())
    )
    resumes = list(resumes_res.scalars().all())
    active_resume: Optional[Resume] = None
    if profile and profile.selected_resume_id:
        active_resume = next((r for r in resumes if r.id == profile.selected_resume_id), None)
    if active_resume is None and resumes:
        active_resume = resumes[0]

    cs_res = await db.execute(
        select(CandidateSkill).where(
            CandidateSkill.tenant_id == user.tenant_id,
            CandidateSkill.user_id == user.id,
            CandidateSkill.review_status != "rejected",
        )
    )
    candidate_skill_rows = list(cs_res.scalars().all())

    skills_by_cid: Dict[str, Dict[str, Any]] = {}
    proficiencies: Dict[str, float] = {}

    def _upsert_skill(
        name: str,
        canonical_id: Optional[str],
        source: str,
        prof_val: Optional[float],
        section: str = "skills",
        explicit: bool = True,
        sentence_text: Optional[str] = None,
    ) -> None:
        norm = taxonomy_service.normalize_skill(canonical_id or name)
        cid = (norm[0] if norm else (canonical_id or name).strip().lower())
        display = norm[1] if norm else name
        existing = skills_by_cid.get(cid)
        if existing is None:
            skills_by_cid[cid] = {
                "skill_name": display,
                "canonical_id": cid,
                "section": section,
                "explicit": explicit,
                "sentence_text": sentence_text or "",
                "source": source,
            }
        elif section in ("experience", "projects") and existing.get("section") not in ("experience", "projects"):
            existing["section"] = section

        if prof_val is not None:
            p_pct = round(prof_val * 100.0 if prof_val <= 1.0 else prof_val, 2)
            proficiencies[display] = max(proficiencies.get(display, 0.0), p_pct)
            proficiencies[cid] = max(proficiencies.get(cid, 0.0), p_pct)

    for row in candidate_skill_rows:
        _upsert_skill(
            row.skill_name,
            row.canonical_id,
            source=row.extraction_method or "resume_extracted",
            prof_val=row.self_proficiency,
            section=row.section or "skills",
            explicit=bool(row.explicit),
            sentence_text=row.sentence_text,
        )

    if active_resume:
        for cs in active_resume.skills or []:
            if cs.review_status == "rejected":
                continue
            _upsert_skill(
                cs.skill_name,
                cs.canonical_id,
                source=cs.extraction_method or "resume_extracted",
                prof_val=cs.self_proficiency,
                section=cs.section or "skills",
                explicit=bool(cs.explicit),
                sentence_text=cs.sentence_text,
            )

    if profile:
        for item in profile.user_confirmed_skills or []:
            if not isinstance(item, dict) or not item.get("skill_name"):
                continue
            _upsert_skill(
                item["skill_name"],
                item.get("canonical_skill_id"),
                source=item.get("source") or "user_confirmed",
                prof_val=item.get("proficiency"),
                section="user_confirmed",
                explicit=True,
            )

    resume_years = (
        estimate_candidate_years(active_resume.raw_text, active_resume.parsed_sections or {})
        if (active_resume and active_resume.raw_text)
        else None
    )
    candidate_years = (
        profile.experience_years
        if (profile and profile.experience_years is not None)
        else resume_years
    )
    years_source = (
        "user_confirmed"
        if (profile and profile.experience_years is not None)
        else ("resume_inferred" if resume_years is not None else None)
    )

    return {
        "profile": profile,
        "resume": active_resume,
        "candidate_skills": list(skills_by_cid.values()),
        "proficiencies": proficiencies,
        "candidate_years": candidate_years,
        "years_source": years_source,
        "extraction_quality": 0.9 if active_resume else (0.75 if skills_by_cid else 0.0),
    }


def summarize_dimension_gaps(score_res: Dict[str, Any]) -> Tuple[List[str], List[str], List[str]]:
    """Return (matched_skills, partial_skills, missing_or_critical_skills) from ScoringEngine gaps."""
    matched: List[str] = []
    partial: List[str] = []
    missing: List[str] = []
    for g in score_res.get("gaps") or []:
        st = str(g.get("status") or "").upper()
        name = g.get("skill_name") or ""
        if not name:
            continue
        if st == "MATCHED":
            matched.append(name)
        elif st == "PARTIAL":
            partial.append(name)
        else:
            missing.append(name)
    return matched, partial, missing
