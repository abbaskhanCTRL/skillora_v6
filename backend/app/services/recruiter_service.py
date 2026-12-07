"""Consent-based candidate sharing & advisory recruiter workspace service (Task E)."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import compute_blind_index
from app.ml.scoring import ScoringEngine
from app.models.models import (
    Analysis,
    AuditLog,
    CandidateProfile,
    CandidateShare,
    CandidateSkill,
    ConsentRecord,
    Job,
    JobRequirement,
    PortfolioArtifact,
    RecruiterReviewNote,
    SkillGap,
    User,
)
from app.services.notification_service import create_notification

ALLOWED_SHARE_SCOPES = {"passport", "skills", "analyses", "gaps", "profile", "portfolio"}
ADVISORY_DISCLAIMER = (
    "Advisory decision-support view only; compatibility indicator is not a hiring probability "
    "and SKILLORA never automatically rejects candidates."
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _is_share_active(share: CandidateShare, now: Optional[datetime] = None) -> bool:
    ref = now or _now()
    if share.status != "active" or share.revoked_at is not None:
        return False
    if share.expires_at is not None:
        exp = share.expires_at if share.expires_at.tzinfo else share.expires_at.replace(tzinfo=timezone.utc)
        if exp <= ref:
            return False
    return True


def _serialize_share(share: CandidateShare) -> Dict[str, Any]:
    now = _now()
    active = _is_share_active(share, now)
    effective_status = share.status
    if share.status == "active" and not active and share.revoked_at is None:
        effective_status = "expired"
    return {
        "id": share.id,
        "candidate_user_id": share.candidate_user_id,
        "recruiter_user_id": share.recruiter_user_id,
        "shared_resources": share.shared_resources or [],
        "permission_scope": share.permission_scope,
        "consent_version": share.consent_version,
        "status": effective_status,
        "is_active": active,
        "expires_at": share.expires_at.isoformat() if share.expires_at else None,
        "revoked_at": share.revoked_at.isoformat() if share.revoked_at else None,
        "last_accessed_at": share.last_accessed_at.isoformat() if share.last_accessed_at else None,
        "notes": share.notes or "",
        "created_at": share.created_at.isoformat() if share.created_at else None,
    }


async def create_candidate_share(
    db: AsyncSession,
    candidate: User,
    *,
    recruiter_email: str,
    shared_resources: Optional[List[str]] = None,
    expires_in_days: int = 30,
    notes: Optional[str] = None,
) -> Dict[str, Any]:
    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, true)"),
        {"tid": str(candidate.tenant_id)},
    )
    target_email = (recruiter_email or "").strip().lower()
    if not target_email:
        raise HTTPException(status_code=422, detail="recruiter_email is required")

    bidx = compute_blind_index(target_email)
    row = (
        await db.execute(
            text("SELECT id, tenant_id, password_hash, role, is_active FROM lookup_user_for_auth(:idx)"),
            {"idx": bidx},
        )
    ).fetchone()
    if not row or not bool(row[4]) or row[3] not in {"recruiter", "admin"}:
        raise HTTPException(
            status_code=404,
            detail="Active recruiter account not found for the specified email",
        )

    rec_user_id, rec_tenant_id = str(row[0]), str(row[1])
    if rec_user_id == candidate.id:
        raise HTTPException(status_code=422, detail="Cannot share profile with yourself")

    scopes = [s for s in (shared_resources or ["passport", "skills", "analyses", "gaps"]) if s in ALLOWED_SHARE_SCOPES]
    if not scopes:
        raise HTTPException(
            status_code=422,
            detail=f"Select at least one allowed scope: {sorted(ALLOWED_SHARE_SCOPES)}",
        )

    days = max(1, min(int(expires_in_days), 180))
    now = _now()
    share = CandidateShare(
        id=str(uuid.uuid4()),
        tenant_id=candidate.tenant_id,
        candidate_user_id=candidate.id,
        recruiter_user_id=rec_user_id,
        recruiter_tenant_id=rec_tenant_id,
        shared_resources=scopes,
        permission_scope="read_only",
        consent_version="1.0",
        status="active",
        expires_at=now + timedelta(days=days),
        notes=(notes or "").strip() or None,
        created_at=now,
        updated_at=now,
    )
    db.add(share)

    # Record explicit recruiter_sharing consent
    consent = (
        await db.execute(
            select(ConsentRecord).where(
                ConsentRecord.user_id == candidate.id,
                ConsentRecord.purpose == "recruiter_sharing",
            )
        )
    ).scalar_one_or_none()
    if consent is None:
        db.add(
            ConsentRecord(
                id=str(uuid.uuid4()),
                tenant_id=candidate.tenant_id,
                user_id=candidate.id,
                purpose="recruiter_sharing",
                granted=True,
                version="1.0",
                granted_at=now,
                created_at=now,
                updated_at=now,
            )
        )
    else:
        consent.granted = True
        consent.granted_at = now
        consent.revoked_at = None
        consent.updated_at = now

    db.add(
        AuditLog(
            tenant_id=candidate.tenant_id,
            user_id=candidate.id,
            action="CANDIDATE_SHARE_CREATED",
            resource_type="candidate_share",
            resource_id=share.id,
        )
    )
    await db.flush()

    await create_notification(
        db,
        user_id=rec_user_id,
        tenant_id=rec_tenant_id,
        notification_type="share_granted",
        title="Candidate Shared Profile Access",
        message="A candidate granted you time-limited read-only access to their skill compatibility bundle.",
        resource_type="candidate_share",
        resource_id=share.id,
        dedup_key=f"share:{share.id}:granted",
        metadata={"href": "/recruiter", "share_id": share.id},
    )
    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, true)"),
        {"tid": str(candidate.tenant_id)},
    )
    await db.flush()
    payload = _serialize_share(share)
    await db.commit()
    return payload


async def list_candidate_shares(db: AsyncSession, candidate: User) -> List[Dict[str, Any]]:
    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, true)"),
        {"tid": str(candidate.tenant_id)},
    )
    rows = (
        await db.execute(
            select(CandidateShare)
            .where(
                CandidateShare.candidate_user_id == candidate.id,
                CandidateShare.tenant_id == candidate.tenant_id,
            )
            .order_by(CandidateShare.created_at.desc())
        )
    ).scalars().all()
    return [_serialize_share(r) for r in rows]


async def revoke_candidate_share(db: AsyncSession, candidate: User, share_id: str) -> Dict[str, Any]:
    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, true)"),
        {"tid": str(candidate.tenant_id)},
    )
    share = (
        await db.execute(
            select(CandidateShare).where(
                CandidateShare.id == share_id,
                CandidateShare.candidate_user_id == candidate.id,
                CandidateShare.tenant_id == candidate.tenant_id,
            )
        )
    ).scalar_one_or_none()
    if not share:
        raise HTTPException(status_code=404, detail="Share record not found")

    now = _now()
    share.status = "revoked"
    share.revoked_at = now
    share.updated_at = now
    db.add(
        AuditLog(
            tenant_id=candidate.tenant_id,
            user_id=candidate.id,
            action="CANDIDATE_SHARE_REVOKED",
            resource_type="candidate_share",
            resource_id=share.id,
        )
    )
    await db.flush()
    payload = _serialize_share(share)
    await db.commit()
    return payload


async def _load_consented_candidate_snapshot(
    db: AsyncSession,
    recruiter: User,
    share: CandidateShare,
) -> Dict[str, Any]:
    """Read scoped non-PII candidate resources under explicit consent without persisting cross-tenant context."""
    scopes = set(share.shared_resources or [])
    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, true)"),
        {"tid": str(share.tenant_id)},
    )
    try:
        profile = (
            await db.execute(
                select(CandidateProfile).where(CandidateProfile.user_id == share.candidate_user_id)
            )
        ).scalar_one_or_none()
        skills = (
            (
                await db.execute(
                    select(CandidateSkill)
                    .where(CandidateSkill.user_id == share.candidate_user_id)
                    .order_by(CandidateSkill.confidence.desc())
                )
            )
            .scalars()
            .all()
            if ({"skills", "passport"} & scopes)
            else []
        )
        latest_analysis = (
            (
                await db.execute(
                    select(Analysis)
                    .where(Analysis.user_id == share.candidate_user_id)
                    .order_by(Analysis.created_at.desc())
                    .limit(1)
                )
            )
            .scalars()
            .first()
            if ({"analyses", "gaps", "passport"} & scopes)
            else None
        )
        gaps = (
            (
                await db.execute(
                    select(SkillGap)
                    .where(SkillGap.analysis_id == latest_analysis.id)
                    .order_by(SkillGap.priority.asc())
                )
            )
            .scalars()
            .all()
            if (latest_analysis and ("gaps" in scopes or "analyses" in scopes))
            else []
        )
        portfolio_items = (
            (
                await db.execute(
                    select(PortfolioArtifact)
                    .where(
                        PortfolioArtifact.user_id == share.candidate_user_id,
                        PortfolioArtifact.shared_with_recruiters.is_(True),
                        PortfolioArtifact.user_confirmed_contribution.is_(True),
                    )
                    .order_by(PortfolioArtifact.updated_at.desc())
                )
            )
            .scalars()
            .all()
            if ({"portfolio", "passport"} & scopes)
            else []
        )
    finally:
        await db.execute(
            text("SELECT set_config('app.current_tenant', :tid, true)"),
            {"tid": str(recruiter.tenant_id)},
        )

    display_name = (profile.display_name if profile and profile.display_name else f"Candidate {share.candidate_user_id[:6]}")
    skill_list = [
        {
            "skill_name": s.skill_name,
            "canonical_id": s.canonical_id,
            "section": s.section,
            "confidence": round(float(s.confidence or 0.0), 2),
            "proficiency": round(
                float(s.self_proficiency or 0.65) * 100
                if (s.self_proficiency or 0.65) <= 1.0
                else float(s.self_proficiency)
            ),
            "review_status": s.review_status,
        }
        for s in skills
    ]
    return {
        "share_id": share.id,
        "candidate_user_id": share.candidate_user_id,
        "display_name": display_name,
        "headline": profile.headline if (profile and ("profile" in scopes or "passport" in scopes)) else None,
        "target_role": profile.target_role if profile else None,
        "experience_years": profile.experience_years if profile else None,
        "shared_resources": sorted(scopes),
        "expires_at": share.expires_at.isoformat() if share.expires_at else None,
        "skills": skill_list[:40],
        "skill_count": len(skill_list),
        "latest_analysis": {
            "id": latest_analysis.id,
            "readiness_raw": round(float(latest_analysis.readiness_raw), 1)
            if latest_analysis.readiness_raw is not None
            else None,
            "skill_score": round(float(latest_analysis.skill_coverage or 0.0), 1),
            "critical_score": round(float(latest_analysis.critical_coverage or 0.0), 1),
            "semantic_score": round(float(latest_analysis.semantic_alignment or 0.0), 1),
            "experience_score": round(float(latest_analysis.experience_score or 0.0), 1),
            "market_score": round(float(latest_analysis.market_score or 0.0), 1),
            "scoring_version": latest_analysis.scoring_version,
            "created_at": latest_analysis.created_at.isoformat() if latest_analysis.created_at else None,
        }
        if latest_analysis and ("analyses" in scopes or "passport" in scopes)
        else None,
        "gaps": [
            {
                "skill_name": g.skill_name,
                "status": g.status,
                "is_critical": bool(g.is_critical),
                "gap_size": round(float(g.gap_size or 0.0), 2),
                "reason_code": g.reason_code,
            }
            for g in gaps[:20]
        ],
        "confirmed_portfolio": [
            {
                "id": p.id,
                "title": p.title,
                "source_type": p.source_type,
                "url": p.url,
                "contribution_role": p.contribution_role,
                "confirmed_skills": p.confirmed_skills or [],
                "ownership_status": "user_confirmed_contribution",
            }
            for p in portfolio_items[:15]
        ],
        "advisory_only": True,
        "disclaimer": ADVISORY_DISCLAIMER,
    }


async def list_recruiter_shared_candidates(db: AsyncSession, recruiter: User) -> List[Dict[str, Any]]:
    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, true)"),
        {"tid": str(recruiter.tenant_id)},
    )
    shares = (
        await db.execute(
            select(CandidateShare)
            .where(
                CandidateShare.recruiter_user_id == recruiter.id,
                CandidateShare.status == "active",
            )
            .order_by(CandidateShare.created_at.desc())
        )
    ).scalars().all()

    now = _now()
    active_shares = [s for s in shares if _is_share_active(s, now)]
    items: List[Dict[str, Any]] = []
    for sh in active_shares:
        snap = await _load_consented_candidate_snapshot(db, recruiter, sh)
        items.append(
            {
                "share_id": snap["share_id"],
                "candidate_user_id": snap["candidate_user_id"],
                "display_name": snap["display_name"],
                "headline": snap["headline"],
                "target_role": snap["target_role"],
                "shared_resources": snap["shared_resources"],
                "expires_at": snap["expires_at"],
                "skill_count": snap["skill_count"],
                "top_skills": [sk["skill_name"] for sk in snap["skills"][:8]],
                "latest_readiness": snap["latest_analysis"]["readiness_raw"] if snap["latest_analysis"] else None,
                "advisory_only": True,
            }
        )
    return items


async def _get_authorized_share_for_recruiter(
    db: AsyncSession, recruiter: User, share_id: str
) -> CandidateShare:
    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, true)"),
        {"tid": str(recruiter.tenant_id)},
    )
    share = (
        await db.execute(
            select(CandidateShare).where(
                CandidateShare.id == share_id,
                CandidateShare.recruiter_user_id == recruiter.id,
            )
        )
    ).scalar_one_or_none()
    if not share:
        raise HTTPException(status_code=404, detail="Shared candidate profile not found")
    if not _is_share_active(share):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Candidate share consent has been revoked or expired",
        )
    return share


async def get_recruiter_candidate_detail(
    db: AsyncSession, recruiter: User, share_id: str
) -> Dict[str, Any]:
    share = await _get_authorized_share_for_recruiter(db, recruiter, share_id)
    snapshot = await _load_consented_candidate_snapshot(db, recruiter, share)
    notes = (
        await db.execute(
            select(RecruiterReviewNote)
            .where(
                RecruiterReviewNote.share_id == share_id,
                RecruiterReviewNote.tenant_id == recruiter.tenant_id,
            )
            .order_by(RecruiterReviewNote.created_at.desc())
        )
    ).scalars().all()

    db.add(
        AuditLog(
            tenant_id=recruiter.tenant_id,
            user_id=recruiter.id,
            action="RECRUITER_SHARE_VIEWED",
            resource_type="candidate_share",
            resource_id=share_id,
        )
    )
    await db.commit()

    snapshot["review_notes"] = [
        {
            "id": n.id,
            "job_id": n.job_id,
            "advisory_summary": n.advisory_summary,
            "interview_focus": n.interview_focus or [],
            "notes": n.notes or "",
            "created_at": n.created_at.isoformat() if n.created_at else None,
        }
        for n in notes
    ]
    return snapshot


async def compare_shared_candidate_to_job(
    db: AsyncSession,
    recruiter: User,
    *,
    share_id: str,
    job_id: str,
) -> Dict[str, Any]:
    share = await _get_authorized_share_for_recruiter(db, recruiter, share_id)
    scopes = set(share.shared_resources or [])
    if not ({"skills", "passport", "analyses"} & scopes):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Candidate did not consent to share skills or analysis data for comparison",
        )

    snapshot = await _load_consented_candidate_snapshot(db, recruiter, share)
    job = (
        await db.execute(select(Job).where(Job.id == job_id))
    ).scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Target job benchmark not found")

    reqs = (
        await db.execute(select(JobRequirement).where(JobRequirement.job_id == job.id))
    ).scalars().all()
    job_reqs = [
        {
            "skill_name": r.skill_name,
            "importance": r.importance,
            "expected_level": r.expected_level,
        }
        for r in reqs
    ]
    cand_skills = [
        {
            "skill_name": s["skill_name"],
            "section": s["section"],
            "confidence": s["confidence"],
        }
        for s in snapshot["skills"]
    ]
    profs = {s["skill_name"]: float(s["proficiency"]) for s in snapshot["skills"]}

    cand_yrs = float(snapshot["experience_years"]) if snapshot.get("experience_years") is not None else None
    job_yrs = float(job.years_required) if job.years_required is not None else None

    score_res = ScoringEngine.compute_scores(
        candidate_skills=cand_skills,
        job_requirements=job_reqs,
        proficiencies=profs,
        candidate_years=cand_yrs,
        job_years_required=job_yrs,
    )

    cand_map = {s["skill_name"].lower(): s for s in snapshot["skills"]}
    matched = []
    gaps = []
    for r in job_reqs:
        key = r["skill_name"].lower()
        if key in cand_map:
            matched.append(
                {
                    "skill_name": r["skill_name"],
                    "importance": r["importance"],
                    "candidate_proficiency": cand_map[key]["proficiency"],
                    "expected_level": round(float(r["expected_level"] or 0.7) * 100),
                }
            )
        else:
            gaps.append(
                {
                    "skill_name": r["skill_name"],
                    "importance": r["importance"],
                    "expected_level": round(float(r["expected_level"] or 0.7) * 100),
                    "reason": f"Not evidenced in candidate's consented skills ({r['importance']}).",
                }
            )

    interview_focus = [
        f"Validate depth on {g['skill_name']} ({g['importance']})" for g in gaps[:4]
    ] + [
        f"Discuss hands-on projects using {m['skill_name']}" for m in matched[:3]
    ]

    db.add(
        AuditLog(
            tenant_id=recruiter.tenant_id,
            user_id=recruiter.id,
            action="RECRUITER_ADVISORY_COMPARE",
            resource_type="candidate_share",
            resource_id=share_id,
        )
    )
    await db.commit()

    return {
        "share_id": share_id,
        "candidate_display_name": snapshot["display_name"],
        "job": {"id": job.id, "title": job.title, "company": job.company, "years_required": job.years_required},
        "readiness_indicator": score_res["readiness_raw"],
        "dimensions": [
            {"key": "skill_coverage", "label": "Skill Coverage", "weight": 0.35, **score_res["skill_coverage"]},
            {"key": "critical_coverage", "label": "Critical Coverage", "weight": 0.30, **score_res["critical_coverage"]},
            {"key": "semantic_alignment", "label": "Semantic Alignment", "weight": 0.15, **score_res["semantic_alignment"]},
            {"key": "experience", "label": "Experience Match", "weight": 0.10, **score_res["experience"]},
            {"key": "market", "label": "Market Alignment", "weight": 0.10, **score_res["market"]},
        ],
        "matched_skills": matched,
        "skill_gaps": gaps,
        "interview_focus": interview_focus,
        "advisory_only": True,
        "decision_support_disclaimer": ADVISORY_DISCLAIMER,
    }


async def save_recruiter_review_note(
    db: AsyncSession,
    recruiter: User,
    *,
    share_id: str,
    job_id: Optional[str],
    advisory_summary: str,
    interview_focus: Optional[List[str]] = None,
    notes: Optional[str] = None,
) -> Dict[str, Any]:
    share = await _get_authorized_share_for_recruiter(db, recruiter, share_id)
    now = _now()
    rec = RecruiterReviewNote(
        id=str(uuid.uuid4()),
        tenant_id=recruiter.tenant_id,
        recruiter_user_id=recruiter.id,
        share_id=share_id,
        candidate_user_id=share.candidate_user_id,
        job_id=job_id,
        advisory_summary=advisory_summary.strip(),
        interview_focus=interview_focus or [],
        notes=(notes or "").strip() or None,
        created_at=now,
        updated_at=now,
    )
    db.add(rec)
    db.add(
        AuditLog(
            tenant_id=recruiter.tenant_id,
            user_id=recruiter.id,
            action="RECRUITER_REVIEW_NOTE_ADDED",
            resource_type="recruiter_review_note",
            resource_id=rec.id,
        )
    )
    await db.commit()
    return {
        "id": rec.id,
        "share_id": rec.share_id,
        "job_id": rec.job_id,
        "advisory_summary": rec.advisory_summary,
        "interview_focus": rec.interview_focus or [],
        "notes": rec.notes or "",
        "advisory_only": True,
        "created_at": rec.created_at.isoformat() if rec.created_at else None,
    }
