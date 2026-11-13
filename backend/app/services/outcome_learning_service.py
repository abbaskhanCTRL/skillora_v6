"""
Phase 6 Task K: Privacy-Respecting Consented Outcome Cohort Learning Service.

Computes strictly descriptive cohort aggregations from explicitly opted-in,
non-synthetic candidate outcomes. Enforces k >= 30 distinct-candidate privacy
threshold globally and per subgroup. Never implies causal effect or hiring
probability prediction.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.models import CareerOutcome, ConsentRecord, SkillGap, User

MINIMUM_COHORT_CANDIDATES = 30
COHORT_DISCLAIMER = (
    "Descriptive historical cohort statistics from explicitly opted-in real candidates only. "
    "Results are non-causal, do not establish scoring weights, and must not be interpreted as "
    "a hiring-probability predictor or employment guarantee."
)


def _readiness_band(score: float | None) -> str:
    if score is None:
        return "unscored"
    if score < 50.0:
        return "below_50"
    if score < 70.0:
        return "50_to_69"
    return "70_plus"


def _summarize_group(records: List[CareerOutcome]) -> Dict[str, Any]:
    unique_users = {r.user_id for r in records}
    total = len(records)
    positive = sum(1 for r in records if r.status in ("hired", "offer", "offered", "interview", "interviewed"))
    hired_or_offer = sum(1 for r in records if r.status in ("hired", "offer", "offered"))
    scored = [float(r.predicted_readiness) for r in records if r.predicted_readiness is not None]
    avg_readiness = round(sum(scored) / len(scored), 2) if scored else None
    return {
        "unique_candidates": len(unique_users),
        "outcome_records": total,
        "positive_stage_count": positive,
        "offer_or_hired_count": hired_or_offer,
        "positive_stage_rate": round(positive / max(1, total), 4),
        "offer_or_hired_rate": round(hired_or_offer / max(1, total), 4),
        "mean_readiness_indicator": avg_readiness,
    }


async def build_consented_outcome_cohorts(db: AsyncSession) -> Dict[str, Any]:
    """
    Build k-anonymized (k >= 30 unique real candidates) descriptive outcome cohorts.
    Assumes caller has already set `app.current_tenant` RLS context.
    """
    revoked_users = set(
        (
            await db.execute(
                select(ConsentRecord.user_id).where(
                    ConsentRecord.purpose.in_(["research_outcomes", "outcome_research"]),
                    ConsentRecord.granted.is_(False),
                )
            )
        )
        .scalars()
        .all()
    )

    rows = (
        await db.execute(
            select(CareerOutcome)
            .join(User, User.id == CareerOutcome.user_id)
            .where(
                CareerOutcome.consent_research.is_(True),
                CareerOutcome.is_synthetic.is_(False),
                User.deleted_at.is_(None),
            )
        )
    ).scalars().all()

    eligible = [r for r in rows if r.user_id not in revoked_users]
    unique_candidates = len({r.user_id for r in eligible})

    if unique_candidates < MINIMUM_COHORT_CANDIDATES:
        return {
            "status": "insufficient_sample_size",
            "insufficient_data": True,
            "minimum_required_candidates": MINIMUM_COHORT_CANDIDATES,
            "current_unique_candidates": unique_candidates,
            "eligible_outcome_records": len(eligible),
            "role_cohorts": [],
            "readiness_band_cohorts": [],
            "common_gaps_among_positive_outcomes": [],
            "suppressed_subgroups": 0,
            "disclaimer": COHORT_DISCLAIMER,
            "message": (
                f"Cohort learning requires at least {MINIMUM_COHORT_CANDIDATES} distinct opted-in "
                f"non-synthetic candidates (currently {unique_candidates})."
            ),
        }

    suppressed = 0
    role_buckets: Dict[str, List[CareerOutcome]] = defaultdict(list)
    band_buckets: Dict[str, List[CareerOutcome]] = defaultdict(list)

    for rec in eligible:
        role_key = (rec.target_role or "unspecified").strip().lower()
        role_buckets[role_key].append(rec)
        band_buckets[_readiness_band(rec.predicted_readiness)].append(rec)

    role_cohorts: List[Dict[str, Any]] = []
    for role_key, group in sorted(role_buckets.items(), key=lambda kv: len(kv[1]), reverse=True):
        if len({r.user_id for r in group}) < MINIMUM_COHORT_CANDIDATES:
            suppressed += 1
            continue
        role_cohorts.append({"target_role": role_key, **_summarize_group(group)})

    band_cohorts: List[Dict[str, Any]] = []
    for band_key, group in band_buckets.items():
        if len({r.user_id for r in group}) < MINIMUM_COHORT_CANDIDATES:
            suppressed += 1
            continue
        band_cohorts.append({"readiness_band": band_key, **_summarize_group(group)})

    pos_analysis_ids = [
        r.analysis_id
        for r in eligible
        if r.analysis_id and r.status in ("hired", "offer", "offered", "interview", "interviewed")
    ]
    gap_summary: List[Dict[str, Any]] = []
    if pos_analysis_ids:
        gap_rows = (
            await db.execute(
                select(SkillGap.skill_name, SkillGap.analysis_id)
                .where(
                    SkillGap.analysis_id.in_(pos_analysis_ids),
                    SkillGap.status.in_(["CRITICAL", "MISSING"]),
                )
            )
        ).all()
        analysis_to_user = {r.analysis_id: r.user_id for r in eligible if r.analysis_id}
        skill_users: Dict[str, set[str]] = defaultdict(set)
        for skill_name, aid in gap_rows:
            uid = analysis_to_user.get(aid)
            if uid:
                skill_users[skill_name].add(uid)
        for skill_name, users_set in sorted(skill_users.items(), key=lambda kv: len(kv[1]), reverse=True)[:10]:
            if len(users_set) >= MINIMUM_COHORT_CANDIDATES:
                gap_summary.append({"skill_name": skill_name, "unique_candidates": len(users_set)})

    return {
        "status": "available",
        "insufficient_data": False,
        "minimum_required_candidates": MINIMUM_COHORT_CANDIDATES,
        "current_unique_candidates": unique_candidates,
        "eligible_outcome_records": len(eligible),
        "role_cohorts": role_cohorts,
        "readiness_band_cohorts": band_cohorts,
        "common_gaps_among_positive_outcomes": gap_summary,
        "suppressed_subgroups": suppressed,
        "disclaimer": COHORT_DISCLAIMER,
        "message": "Descriptive cohort aggregations generated with strict subgroup privacy suppression.",
    }
