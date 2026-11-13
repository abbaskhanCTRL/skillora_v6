"""Longitudinal Skill Intelligence (Task B): append-only history, timelines, version-aware progression & decay warnings."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ml.taxonomy import taxonomy_service
from app.models.models import (
    Analysis,
    CandidateProfile,
    CandidateProjectProgress,
    CandidateSkill,
    PortfolioArtifact,
    RoadmapItem,
    SkillAssessmentAttempt,
    SkillHistoryEvent,
    User,
)
from app.services.evidence_graph_service import compute_freshness_metadata
from app.services.profile_service import ensure_tenant_rls


async def record_skill_history_event(
    db: AsyncSession,
    *,
    tenant_id: str,
    user_id: str,
    skill_name: str,
    canonical_skill_id: Optional[str],
    event_type: str,
    source_type: str,
    source_id: Optional[str] = None,
    proficiency_value: Optional[float] = None,
    assessment_version: Optional[str] = None,
    rubric_version: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
) -> SkillHistoryEvent:
    """Append an immutable skill history record. Never overwrites historical proficiency entries."""
    await ensure_tenant_rls(db, tenant_id)
    norm = taxonomy_service.normalize_skill(canonical_skill_id or skill_name)
    cid = norm[0] if norm else (canonical_skill_id or skill_name).strip().lower()
    display = norm[1] if norm else skill_name.strip()
    ev = SkillHistoryEvent(
        tenant_id=tenant_id,
        user_id=user_id,
        canonical_skill_id=cid,
        skill_name=display,
        event_type=event_type,
        source_type=source_type,
        source_id=source_id,
        proficiency_value=proficiency_value,
        assessment_version=assessment_version,
        rubric_version=rubric_version,
        details=details or {},
        recorded_at=datetime.now(timezone.utc),
    )
    db.add(ev)
    return ev


async def build_skill_timeline(
    db: AsyncSession,
    user: User,
    skill_id: str,
) -> Dict[str, Any]:
    """Assemble chronological skill timeline, version-aware assessment comparisons, and non-destructive freshness."""
    await ensure_tenant_rls(db, user.tenant_id)
    norm = taxonomy_service.normalize_skill(skill_id)
    cid = norm[0] if norm else skill_id.strip().lower()
    display = norm[1] if norm else skill_id.strip()
    meta = taxonomy_service.get_skill(cid) or {}

    events: List[Dict[str, Any]] = []

    # 1. Explicit append-only SkillHistoryEvent rows
    hist_rows = (
        await db.execute(
            select(SkillHistoryEvent)
            .where(
                SkillHistoryEvent.tenant_id == user.tenant_id,
                SkillHistoryEvent.user_id == user.id,
                SkillHistoryEvent.canonical_skill_id == cid,
            )
            .order_by(SkillHistoryEvent.recorded_at.asc())
            .limit(200)
        )
    ).scalars().all()
    recorded_source_ids = {(h.source_type, h.source_id) for h in hist_rows if h.source_id}
    for h in hist_rows:
        events.append({
            "id": h.id,
            "event_type": h.event_type,
            "source_type": h.source_type,
            "claim_origin": "user_claim" if h.source_type in ("user_claim", "project", "portfolio_confirmed") else "system_observed",
            "source_id": h.source_id,
            "proficiency_value": h.proficiency_value,
            "assessment_version": h.assessment_version,
            "rubric_version": h.rubric_version,
            "details": h.details or {},
            "recorded_at": h.recorded_at.isoformat() if h.recorded_at else None,
        })

    # 2. Merge existing persisted resume skills if not yet echoed in history
    cs_rows = (
        await db.execute(
            select(CandidateSkill).where(
                CandidateSkill.tenant_id == user.tenant_id,
                CandidateSkill.user_id == user.id,
            )
        )
    ).scalars().all()
    for cs in cs_rows:
        c_norm = taxonomy_service.normalize_skill(cs.canonical_id or cs.skill_name)
        c_cid = c_norm[0] if c_norm else (cs.canonical_id or cs.skill_name).strip().lower()
        if c_cid != cid or ("resume_evidence", cs.id) in recorded_source_ids:
            continue
        events.append({
            "id": f"cs:{cs.id}",
            "event_type": f"resume_{cs.review_status}",
            "source_type": "resume_evidence",
            "claim_origin": "system_observed",
            "source_id": cs.id,
            "proficiency_value": cs.self_proficiency,
            "assessment_version": None,
            "rubric_version": None,
            "details": {"section": cs.section, "sentence_text": cs.sentence_text},
            "recorded_at": cs.created_at.isoformat() if getattr(cs, "created_at", None) else None,
        })

    # 3. Assessment attempts (version-aware)
    att_rows = (
        await db.execute(
            select(SkillAssessmentAttempt)
            .where(
                SkillAssessmentAttempt.tenant_id == user.tenant_id,
                SkillAssessmentAttempt.user_id == user.id,
                SkillAssessmentAttempt.status == "submitted",
            )
            .order_by(SkillAssessmentAttempt.submitted_at.asc())
        )
    ).scalars().all()
    matching_attempts = [a for a in att_rows if (a.canonical_skill_id or "").lower() == cid]
    for a in matching_attempts:
        if ("assessment", a.id) not in recorded_source_ids:
            events.append({
                "id": f"att:{a.id}",
                "event_type": "assessment_submitted",
                "source_type": "assessment",
                "claim_origin": "system_observed",
                "source_id": a.id,
                "proficiency_value": a.percentage,
                "assessment_version": a.assessment_version,
                "rubric_version": a.assessment_version,
                "details": {
                    "score": a.score,
                    "max_score": a.max_score,
                    "is_validated_exam": a.is_validated_exam,
                },
                "recorded_at": a.submitted_at.isoformat() if a.submitted_at else None,
            })

    # 4. Projects & Portfolio demonstrations
    proj_rows = (
        await db.execute(
            select(CandidateProjectProgress).where(
                CandidateProjectProgress.tenant_id == user.tenant_id,
                CandidateProjectProgress.user_id == user.id,
            )
        )
    ).scalars().all()
    for p in proj_rows:
        target_cids = {
            (taxonomy_service.normalize_skill(str(s))[0] if taxonomy_service.normalize_skill(str(s)) else str(s).lower())
            for s in (p.target_skills or [])
        }
        if cid in target_cids and ("project", p.id) not in recorded_source_ids:
            events.append({
                "id": f"proj:{p.id}",
                "event_type": "project_demonstrated" if p.status == "completed" else "project_saved",
                "source_type": "project",
                "claim_origin": "user_claim",
                "source_id": p.id,
                "proficiency_value": None,
                "assessment_version": None,
                "rubric_version": None,
                "details": {"project_id": p.project_id, "status": p.status, "evidence_url": p.evidence_url},
                "recorded_at": (p.completed_at or p.updated_at or p.created_at).isoformat()
                if (p.completed_at or p.updated_at or p.created_at)
                else None,
            })

    # 5. Roadmap completions (join through Analysis for user_id ownership)
    rm_rows = (
        await db.execute(
            select(RoadmapItem)
            .join(Analysis, RoadmapItem.analysis_id == Analysis.id)
            .where(
                RoadmapItem.tenant_id == user.tenant_id,
                Analysis.user_id == user.id,
                RoadmapItem.completed == True,
            )
        )
    ).scalars().all()
    for r in rm_rows:
        r_norm = taxonomy_service.normalize_skill(r.canonical_skill_id or r.target_skill)
        r_cid = r_norm[0] if r_norm else (r.canonical_skill_id or r.target_skill).lower()
        if r_cid == cid and ("roadmap", r.id) not in recorded_source_ids:
            events.append({
                "id": f"rm:{r.id}",
                "event_type": "roadmap_completed",
                "source_type": "roadmap",
                "claim_origin": "user_claim",
                "source_id": r.id,
                "proficiency_value": None,
                "assessment_version": None,
                "rubric_version": None,
                "details": {"title": r.title, "phase": r.phase},
                "recorded_at": (r.completed_at or r.created_at).isoformat() if (r.completed_at or r.created_at) else None,
            })

    events.sort(key=lambda e: e.get("recorded_at") or "")

    # Version-aware assessment progression
    by_version: Dict[str, List[SkillAssessmentAttempt]] = {}
    for a in matching_attempts:
        by_version.setdefault(str(a.assessment_version or "1.0"), []).append(a)

    progression: List[Dict[str, Any]] = []
    for ver, arr in by_version.items():
        if len(arr) >= 2:
            first_pct = float(arr[0].percentage or 0.0)
            last_pct = float(arr[-1].percentage or 0.0)
            progression.append({
                "assessment_version": ver,
                "comparable": True,
                "attempt_count": len(arr),
                "initial_percentage": round(first_pct, 2),
                "latest_percentage": round(last_pct, 2),
                "delta_percentage": round(last_pct - first_pct, 2),
                "interpretation": "Formative practice rubric delta; does not prove general professional mastery.",
            })
        elif len(arr) == 1:
            progression.append({
                "assessment_version": ver,
                "comparable": True,
                "attempt_count": 1,
                "initial_percentage": round(float(arr[0].percentage or 0.0), 2),
                "latest_percentage": round(float(arr[0].percentage or 0.0), 2),
                "delta_percentage": None,
                "interpretation": "Single attempt under this rubric version; complete a second attempt to compare.",
            })
    incompatible = len(by_version) > 1

    latest_dt: Optional[datetime] = None
    if events and events[-1].get("recorded_at"):
        try:
            latest_dt = datetime.fromisoformat(str(events[-1]["recorded_at"]))
        except ValueError:
            latest_dt = None
    freshness = compute_freshness_metadata(latest_dt, meta.get("category"))
    if freshness["freshness_tier"] in ("aging", "dated"):
        freshness["decay_policy"] = "Absence of recent uploads never automatically downgrades your skill."

    return {
        "canonical_skill_id": cid,
        "skill_name": display,
        "category": meta.get("category", "General"),
        "first_recorded_at": events[0]["recorded_at"] if events else None,
        "last_recorded_at": events[-1]["recorded_at"] if events else None,
        "timeline": events,
        "assessment_progression": progression,
        "has_incompatible_assessment_versions": incompatible,
        "version_comparison_note": (
            "Multiple assessment versions detected; deltas are calculated strictly within matching versions."
            if incompatible
            else "Assessment attempts compared strictly within the same rubric version."
        ),
        "freshness": freshness,
    }


async def build_longitudinal_analytics(
    db: AsyncSession,
    user: User,
) -> Dict[str, Any]:
    """Compute personal longitudinal skill analytics strictly from persisted DB records."""
    await ensure_tenant_rls(db, user.tenant_id)
    now = datetime.now(timezone.utc)
    recent_cutoff = now - timedelta(days=30)
    reassess_cutoff = now - timedelta(days=180)

    cs_rows = (
        await db.execute(
            select(CandidateSkill).where(
                CandidateSkill.tenant_id == user.tenant_id,
                CandidateSkill.user_id == user.id,
                CandidateSkill.review_status != "rejected",
            )
        )
    ).scalars().all()

    att_rows = (
        await db.execute(
            select(SkillAssessmentAttempt)
            .where(
                SkillAssessmentAttempt.tenant_id == user.tenant_id,
                SkillAssessmentAttempt.user_id == user.id,
                SkillAssessmentAttempt.status == "submitted",
            )
            .order_by(SkillAssessmentAttempt.submitted_at.asc())
        )
    ).scalars().all()

    rm_rows = (
        await db.execute(
            select(RoadmapItem)
            .join(Analysis, RoadmapItem.analysis_id == Analysis.id)
            .where(
                RoadmapItem.tenant_id == user.tenant_id,
                Analysis.user_id == user.id,
            )
        )
    ).scalars().all()

    hist_rows = (
        await db.execute(
            select(SkillHistoryEvent).where(
                SkillHistoryEvent.tenant_id == user.tenant_id,
                SkillHistoryEvent.user_id == user.id,
            )
        )
    ).scalars().all()

    portfolio_rows = (
        await db.execute(
            select(PortfolioArtifact).where(
                PortfolioArtifact.tenant_id == user.tenant_id,
                PortfolioArtifact.user_id == user.id,
            )
        )
    ).scalars().all()

    new_evidence_skills: set[str] = set()
    cluster_counts: Dict[str, int] = {}
    skill_latest_dt: Dict[str, datetime] = {}

    for cs in cs_rows:
        norm = taxonomy_service.normalize_skill(cs.canonical_id or cs.skill_name)
        cid = norm[0] if norm else (cs.canonical_id or cs.skill_name).lower()
        meta = taxonomy_service.get_skill(cid) or {}
        cluster = str(meta.get("category") or "General")
        cluster_counts[cluster] = cluster_counts.get(cluster, 0) + 1
        cs_dt = getattr(cs, "created_at", None)
        dt = cs_dt if (cs_dt and cs_dt.tzinfo) else (cs_dt.replace(tzinfo=timezone.utc) if cs_dt else now)
        if dt >= recent_cutoff:
            new_evidence_skills.add(meta.get("name", cs.skill_name))
        if cid not in skill_latest_dt or dt > skill_latest_dt[cid]:
            skill_latest_dt[cid] = dt

    for h in hist_rows:
        dt = h.recorded_at if (h.recorded_at and h.recorded_at.tzinfo) else (h.recorded_at.replace(tzinfo=timezone.utc) if h.recorded_at else now)
        if dt >= recent_cutoff:
            new_evidence_skills.add(h.skill_name)
        if h.canonical_skill_id not in skill_latest_dt or dt > skill_latest_dt[h.canonical_skill_id]:
            skill_latest_dt[h.canonical_skill_id] = dt

    att_by_skill_ver: Dict[tuple, List[SkillAssessmentAttempt]] = {}
    for a in att_rows:
        att_by_skill_ver.setdefault((a.canonical_skill_id.lower(), a.assessment_version or "1.0"), []).append(a)
        dt = a.submitted_at if (a.submitted_at and a.submitted_at.tzinfo) else (a.submitted_at.replace(tzinfo=timezone.utc) if a.submitted_at else now)
        if a.canonical_skill_id.lower() not in skill_latest_dt or dt > skill_latest_dt[a.canonical_skill_id.lower()]:
            skill_latest_dt[a.canonical_skill_id.lower()] = dt

    improving_skills: List[Dict[str, Any]] = []
    for (cid, ver), grp in att_by_skill_ver.items():
        if len(grp) >= 2 and float(grp[-1].percentage or 0.0) > float(grp[0].percentage or 0.0):
            improving_skills.append({
                "canonical_skill_id": cid,
                "skill_name": grp[-1].skill_name,
                "assessment_version": ver,
                "delta_percentage": round(float(grp[-1].percentage or 0.0) - float(grp[0].percentage or 0.0), 2),
            })

    needs_reassessment = [
        {
            "canonical_skill_id": cid,
            "skill_name": (taxonomy_service.get_skill(cid) or {}).get("name", cid),
            "last_activity_at": dt.isoformat(),
        }
        for cid, dt in skill_latest_dt.items()
        if dt < reassess_cutoff
    ][:20]

    completed_roadmap = [r.target_skill for r in rm_rows if r.completed]
    total_roadmap = len(rm_rows)

    return {
        "skills_with_new_evidence_30d": sorted(new_evidence_skills),
        "skills_with_improving_assessments": improving_skills,
        "skills_needing_reassessment": needs_reassessment,
        "roadmap_completion": {
            "completed_count": len(completed_roadmap),
            "total_count": total_roadmap,
            "completed_skills": sorted(set(completed_roadmap)),
        },
        "portfolio_artifacts_count": len(portfolio_rows),
        "history_events_count": len(hist_rows),
        "skill_clusters": [{"cluster": k, "skill_count": v} for k, v in sorted(cluster_counts.items(), key=lambda x: -x[1])],
        "policy_note": "Derived strictly from persisted candidate records. Absence of recent activity never downgrades existing proficiency.",
    }
