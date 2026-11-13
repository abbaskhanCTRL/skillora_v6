from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.models import Skill, User
from app.ml.taxonomy import taxonomy_service
from app.services.assessment_service import (
    list_assessment_attempts,
    start_or_fetch_assessment,
    submit_and_grade_assessment,
)

router = APIRouter(prefix="/skills", tags=["Skills Assessment & Taxonomy"])


def _serialize_db_skill(skill: Skill) -> Dict[str, Any]:
    return {
        "id": skill.canonical_id,
        "canonical_id": skill.canonical_id,
        "name": skill.name,
        "category": skill.category or "General",
        "aliases": list(skill.aliases or []),
        "prerequisites": list(skill.prerequisites or []),
        "related": list(skill.related or []),
        "external_ids": dict(skill.external_ids or {}),
        "description": skill.description,
    }


@router.get("")
@router.get("/")
async def list_skills(
    q: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    """
    Returns skills from the PostgreSQL persisted skill taxonomy (seeded from skills.json).
    Supports search query (canonical name, canonical_id, category, or alias) and category filtering.
    """
    rows = (await db.execute(select(Skill).order_by(Skill.name.asc()))).scalars().all()
    if rows:
        source_items = [_serialize_db_skill(r) for r in rows]
    else:
        source_items = [
            {
                "id": cid,
                "canonical_id": cid,
                "name": item.get("name", cid),
                "category": item.get("category", "General"),
                "aliases": item.get("aliases", []),
                "prerequisites": item.get("prerequisites", []),
                "related": item.get("related", []),
                "external_ids": {},
                "description": item.get("description"),
            }
            for cid, item in sorted(taxonomy_service.skills.items(), key=lambda kv: kv[1].get("name", ""))
        ]

    results: List[Dict[str, Any]] = []
    q_clean = q.strip().lower() if q else None
    cat_clean = category.strip().lower() if category else None

    for entry in source_items:
        if cat_clean and (entry["category"] or "").lower() != cat_clean:
            continue
        if q_clean:
            match = (
                q_clean in entry["name"].lower()
                or q_clean in entry["canonical_id"].lower()
                or any(q_clean in str(a).lower() for a in entry.get("aliases", []))
                or q_clean in (entry["category"] or "").lower()
            )
            if not match:
                continue
        results.append(entry)
        if len(results) >= limit:
            break

    return results


@router.get("/assessments/history")
async def get_all_assessment_history(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    """List submitted assessment attempts across skills (distinct assessment_evidence)."""
    return await list_assessment_attempts(db, user)


@router.get("/longitudinal/analytics")
async def get_longitudinal_analytics(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Return personal skill evolution metrics computed from persisted history records."""
    from app.services.longitudinal_service import build_longitudinal_analytics

    return await build_longitudinal_analytics(db, user)


@router.get("/{skill_id}/timeline")
async def get_skill_timeline(
    skill_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Return chronological development timeline & version-aware assessment progression."""
    from app.services.longitudinal_service import build_skill_timeline

    return await build_skill_timeline(db, user, skill_id)


@router.get("/{skill_id}")
async def get_skill(
    skill_id: str,
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    norm = taxonomy_service.normalize_skill(skill_id)
    target_cid = norm[0] if norm else skill_id.strip().lower()

    row = (await db.execute(select(Skill).where(Skill.canonical_id == target_cid))).scalar_one_or_none()
    if row is not None:
        return _serialize_db_skill(row)

    item = taxonomy_service.get_skill(target_cid)
    if item is not None:
        return {
            "id": item["canonical_id"],
            "canonical_id": item["canonical_id"],
            "name": item.get("name", item["canonical_id"]),
            "category": item.get("category", "General"),
            "aliases": item.get("aliases", []),
            "prerequisites": item.get("prerequisites", []),
            "related": item.get("related", []),
            "external_ids": {},
            "description": item.get("description"),
        }

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Skill '{skill_id}' was not found in the canonical taxonomy.",
    )

class AssessmentSubmission(BaseModel):
    attempt_id: Optional[str] = None
    answers: Optional[Dict[str, int]] = None
    question_id: Optional[str] = None
    selected_answer: Optional[int] = None
    practical_note: Optional[str] = None
    self_reported_level: Optional[float] = None
    elapsed_seconds: Optional[float] = None


@router.get("/{skill_id}/assessment")
async def get_skill_assessment(
    skill_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Return active diagnostic questions WITHOUT exposing answer keys."""
    return await start_or_fetch_assessment(db, user, skill_id)


@router.post("/{skill_id}/assessment")
async def submit_assessment(
    skill_id: str,
    payload: Optional[AssessmentSubmission] = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Grade submission against curated rubric and persist as separate assessment_evidence."""
    answers_map: Dict[str, int] = dict(payload.answers or {}) if payload else {}
    if not answers_map and payload and payload.question_id and payload.selected_answer is not None:
        answers_map[payload.question_id] = int(payload.selected_answer)
    return await submit_and_grade_assessment(
        db,
        user,
        skill_id=skill_id,
        answers=answers_map,
        attempt_id=payload.attempt_id if payload else None,
        practical_note=payload.practical_note if payload else None,
    )


@router.get("/{skill_id}/attempts")
async def get_skill_attempts(
    skill_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    """Return submitted assessment history for one canonical skill."""
    return await list_assessment_attempts(db, user, canonical_skill_id=skill_id)

