"""Advanced Market Observatory (Task D): source-aware labor-market signals, role comparison, quality score & alerts."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ml.extractor import extract_skills_with_evidence
from app.ml.taxonomy import taxonomy_service
from app.models.models import (
    AuditLog,
    Job,
    JobRequirement,
    MarketAlertEvent,
    MarketAlertSubscription,
    User,
)
from app.services.job_ingestion import compute_job_fingerprint, parse_explicit_years_required
from app.services.market_service import _quarter_label
from app.services.notification_service import create_notification
from app.services.profile_service import ensure_tenant_rls

ADAPTER_METADATA: List[Dict[str, Any]] = [
    {
        "adapter_id": "local_historical_csv",
        "category": "licensed_or_owner_dataset",
        "source_name": "local_historical_csv",
        "requires_auth": False,
        "cost": "free_local",
        "dedup_strategy": "SHA-256 title+company+description fingerprint",
        "coverage_note": "Curated historical corpus in backend/data/processed/jobs_sample.csv.",
    },
    {
        "adapter_id": "local_sample_json",
        "category": "curated_role_skill_dataset",
        "source_name": "local_sample_json",
        "requires_auth": False,
        "cost": "free_local",
        "dedup_strategy": "SHA-256 fingerprint + explicit data_provenance='synthetic'",
        "coverage_note": "Benchmark corpus clearly flagged synthetic.",
    },
    {
        "adapter_id": "remotive_public_feed",
        "category": "public_job_feed",
        "source_name": "remotive",
        "requires_auth": False,
        "cost": "free_keyless",
        "dedup_strategy": "(source, external_id) unique constraint + SHA-256 fingerprint",
        "coverage_note": "Remote software jobs only; regional scope skewed to remote tech roles.",
    },
    {
        "adapter_id": "arbeitnow_public_feed",
        "category": "public_job_api",
        "source_name": "arbeitnow",
        "requires_auth": False,
        "cost": "free_keyless",
        "dedup_strategy": "(source, external_id) unique constraint + SHA-256 fingerprint",
        "coverage_note": "European & remote listings; regional bias explicitly disclosed.",
    },
    {
        "adapter_id": "user_csv_json_import",
        "category": "user_imported_dataset",
        "source_name": "user_import",
        "requires_auth": True,
        "cost": "free_tenant_scoped",
        "dedup_strategy": "SHA-256 fingerprint scoped to importing tenant",
        "coverage_note": "User-imported datasets stay tenant-isolated and never pollute public market benchmarks.",
    },
]


async def build_market_observatory(
    db: AsyncSession,
    *,
    role: Optional[str] = None,
    location: Optional[str] = None,
    country: Optional[str] = None,
    provenance: Optional[str] = None,
    min_emerging_sample: int = 5,
) -> Dict[str, Any]:
    """Compute source-aware multi-dimensional market observatory signals strictly from DB postings."""
    stmt = select(Job).where(Job.is_active == True, Job.is_public == True, Job.tenant_id.is_(None))
    if role and role.strip():
        stmt = stmt.where(Job.title.ilike(f"%{role.strip()}%"))
    if location and location.strip():
        stmt = stmt.where(Job.location.ilike(f"%{location.strip()}%"))
    if country and country.strip():
        stmt = stmt.where(Job.country.ilike(f"%{country.strip()}%"))
    if provenance and provenance.strip():
        stmt = stmt.where(Job.data_provenance == provenance.strip())

    jobs = (await db.execute(stmt.order_by(Job.posted_at.desc().nullslast()).limit(1000))).scalars().all()
    if not jobs:
        return {
            "status": "unavailable",
            "reason": "NO_MATCHING_POSTINGS",
            "sample_size": 0,
            "sources": [],
            "locations": [],
            "employment_types": [],
            "periods": [],
            "emerging_skills": [],
            "data_quality": None,
            "adapters": ADAPTER_METADATA,
            "disclaimer": "Inadequate sourced data produces an unavailable state rather than fabricated trends.",
        }

    job_ids = [j.id for j in jobs]
    reqs = (
        await db.execute(
            select(JobRequirement.job_id, JobRequirement.skill_name, JobRequirement.canonical_id).where(
                JobRequirement.job_id.in_(job_ids)
            )
        )
    ).all()

    skills_by_job: Dict[str, List[str]] = {}
    skill_counts: Counter[str] = Counter()
    for jid, s_name, cid in reqs:
        display = (taxonomy_service.get_skill(cid or "") or {}).get("name") or s_name
        skills_by_job.setdefault(jid, []).append(display)
        skill_counts[display] += 1

    # Source, provenance, location, employment-type & period breakdown
    source_counts = Counter((j.source or j.data_provenance or "unknown") for j in jobs)
    provenance_counts = Counter((j.data_provenance or "unknown") for j in jobs)
    location_counts = Counter((j.country or j.location or "Unspecified") for j in jobs)
    emp_counts = Counter((j.employment_type or "unspecified") for j in jobs)

    period_job_counts: Counter[str] = Counter()
    period_skill_counts: Dict[str, Counter[str]] = {}
    missing_fields = 0
    newest_dt: Optional[datetime] = None
    for j in jobs:
        if not j.location or not j.employment_type or j.years_required is None:
            missing_fields += 1
        dt = j.posted_at or j.created_at
        if dt:
            dt_aware = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
            if newest_dt is None or dt_aware > newest_dt:
                newest_dt = dt_aware
            per = _quarter_label(dt_aware) or "unknown"
        else:
            per = "unknown"
        period_job_counts[per] += 1
        c_map = period_skill_counts.setdefault(per, Counter())
        for sk in set(skills_by_job.get(j.id, [])):
            c_map[sk] += 1

    ordered_periods = sorted(p for p in period_job_counts.keys() if p != "unknown")
    emerging_skills: List[Dict[str, Any]] = []
    emerging_status = "unavailable"
    if len(ordered_periods) >= 2 and len(jobs) >= min_emerging_sample:
        prev_p, curr_p = ordered_periods[-2], ordered_periods[-1]
        prev_total = max(1, period_job_counts[prev_p])
        curr_total = max(1, period_job_counts[curr_p])
        for sk, curr_cnt in period_skill_counts.get(curr_p, Counter()).most_common(40):
            if curr_cnt < min_emerging_sample:
                continue
            prev_cnt = period_skill_counts.get(prev_p, Counter()).get(sk, 0)
            prev_share = round(100.0 * prev_cnt / prev_total, 2)
            curr_share = round(100.0 * curr_cnt / curr_total, 2)
            delta_pp = round(curr_share - prev_share, 2)
            if delta_pp > 0:
                emerging_skills.append({
                    "skill_name": sk,
                    "previous_period": prev_p,
                    "current_period": curr_p,
                    "previous_share_pct": prev_share,
                    "current_share_pct": curr_share,
                    "delta_percentage_points": delta_pp,
                    "observed_postings": curr_cnt,
                    "signal_label": "emerging_in_observed_dataset",
                })
        emerging_skills.sort(key=lambda x: x["delta_percentage_points"], reverse=True)
        emerging_status = "available" if emerging_skills else "insufficient_signal"

    # Transparent Data Quality Indicator (kept completely separate from locked 5-D ScoringEngine)
    n_jobs = len(jobs)
    age_days = (
        max(0, int((datetime.now(timezone.utc) - newest_dt).total_seconds() // 86400))
        if newest_dt
        else 999
    )
    recency_score = 1.0 if age_days <= 30 else (0.7 if age_days <= 90 else 0.4)
    sample_score = round(min(1.0, n_jobs / 100.0), 3)
    diversity_score = round(min(1.0, len(source_counts) / 3.0), 3)
    geo_score = round(min(1.0, len(location_counts) / 5.0), 3)
    missing_rate = round(missing_fields / max(1, n_jobs), 3)
    dq_aggregate = round(
        0.25 * recency_score
        + 0.25 * sample_score
        + 0.20 * diversity_score
        + 0.15 * geo_score
        + 0.15 * (1.0 - missing_rate),
        3,
    )

    return {
        "status": "available",
        "sample_size": n_jobs,
        "filters": {"role": role, "location": location, "country": country, "provenance": provenance},
        "sources": [{"source": k, "count": v} for k, v in source_counts.most_common(10)],
        "provenance_breakdown": [{"provenance": k, "count": v} for k, v in provenance_counts.most_common(10)],
        "locations": [{"location": k, "count": v} for k, v in location_counts.most_common(12)],
        "employment_types": [{"employment_type": k, "count": v} for k, v in emp_counts.most_common(10)],
        "periods": [{"period": p, "count": period_job_counts[p]} for p in ordered_periods],
        "top_skills": [{"skill_name": k, "count": v, "share_pct": round(100.0 * v / n_jobs, 2)} for k, v in skill_counts.most_common(15)],
        "emerging_status": emerging_status,
        "emerging_skills": emerging_skills[:10],
        "data_quality": {
            "overall_score": dq_aggregate,
            "inputs": {
                "recency_score": recency_score,
                "sample_size_score": sample_score,
                "source_diversity_score": diversity_score,
                "geographic_coverage_score": geo_score,
                "missing_field_rate": missing_rate,
                "duplication_rate": 0.0,
            },
            "note": "Dataset quality indicator only; never alters the approved 5-D ScoringEngine.",
        },
        "adapters": ADAPTER_METADATA,
        "disclaimer": (
            "Signals describe the collected job dataset (with source and date provenance) "
            "and do not predict universal labor market demand or hiring probabilities."
        ),
    }


async def compare_market_roles(
    db: AsyncSession,
    roles: List[str],
    location: Optional[str] = None,
    provenance: Optional[str] = None,
) -> Dict[str, Any]:
    """Side-by-side observational comparison across two or more job role titles."""
    clean_roles = [r.strip() for r in roles if r.strip()][:5]
    comparisons: List[Dict[str, Any]] = []
    for role in clean_roles:
        obs = await build_market_observatory(db, role=role, location=location, provenance=provenance)
        comparisons.append({
            "role_query": role,
            "status": obs["status"],
            "sample_size": obs["sample_size"],
            "periods": obs["periods"],
            "locations": obs["locations"][:5],
            "top_skills": obs.get("top_skills", [])[:8],
            "sources": obs["sources"],
            "data_quality_score": (obs.get("data_quality") or {}).get("overall_score"),
        })
    return {
        "roles_compared": clean_roles,
        "comparisons": comparisons,
        "methodology_note": (
            "Counts reflect observed deduplicated postings under selected sources/dates; "
            "raw count differences depend on feed coverage rather than macro labor growth."
        ),
    }


async def create_market_subscription(
    db: AsyncSession,
    user: User,
    watch_type: str,
    watch_value: str,
    location_filter: Optional[str] = None,
) -> Dict[str, Any]:
    await ensure_tenant_rls(db, user.tenant_id)
    sub = MarketAlertSubscription(
        tenant_id=user.tenant_id,
        user_id=user.id,
        watch_type=watch_type,
        watch_value=watch_value.strip(),
        location_filter=(location_filter or "").strip() or None,
        is_active=True,
        last_checked_at=datetime.now(timezone.utc),
    )
    db.add(sub)
    db.add(
        AuditLog(
            tenant_id=user.tenant_id,
            user_id=user.id,
            action="MARKET_SUBSCRIPTION_CREATED",
            resource_type="market_alert_subscription",
            resource_id=sub.id,
        )
    )
    await db.flush()
    created_iso = sub.created_at.isoformat() if sub.created_at else None
    sub_payload = {
        "id": sub.id,
        "watch_type": sub.watch_type,
        "watch_value": sub.watch_value,
        "location_filter": sub.location_filter,
        "is_active": sub.is_active,
        "created_at": created_iso,
    }
    await db.commit()
    return sub_payload


async def check_market_subscriptions_against_new_jobs(
    db: AsyncSession,
    user: User,
) -> Dict[str, Any]:
    """Generate alerts ONLY when real qualifying jobs were ingested after subscription's last_checked_at."""
    await ensure_tenant_rls(db, user.tenant_id)
    subs = (
        await db.execute(
            select(MarketAlertSubscription).where(
                MarketAlertSubscription.tenant_id == user.tenant_id,
                MarketAlertSubscription.user_id == user.id,
                MarketAlertSubscription.is_active == True,
            )
        )
    ).scalars().all()
    new_events: List[Dict[str, Any]] = []
    now = datetime.now(timezone.utc)

    for sub in subs:
        since = sub.last_checked_at or sub.created_at or now
        stmt = select(Job).where(
            Job.is_active == True,
            Job.created_at > since,
        )
        if sub.location_filter:
            stmt = stmt.where(Job.location.ilike(f"%{sub.location_filter}%"))
        if sub.watch_type == "role":
            stmt = stmt.where(Job.title.ilike(f"%{sub.watch_value}%"))
        elif sub.watch_type == "skill":
            stmt = stmt.where(Job.description.ilike(f"%{sub.watch_value}%"))
        matched = (await db.execute(stmt.limit(25))).scalars().all()
        if matched:
            ev = MarketAlertEvent(
                tenant_id=user.tenant_id,
                user_id=user.id,
                subscription_id=sub.id,
                matched_job_count=len(matched),
                sample_job_ids=[m.id for m in matched[:5]],
                summary=f"{len(matched)} new matching posting(s) ingested for {sub.watch_type} '{sub.watch_value}'.",
            )
            db.add(ev)
            await db.flush()
            await create_notification(
                db,
                user_id=user.id,
                tenant_id=user.tenant_id,
                notification_type="market_alert",
                title=f"Market Update: {sub.watch_value}",
                message=ev.summary,
                resource_type="market_alert_event",
                resource_id=ev.id,
                dedup_key=f"market_alert:{sub.id}:{matched[0].id}",
                metadata={"href": "/market"},
            )
            new_events.append({"id": ev.id, "subscription_id": sub.id, "matched_job_count": ev.matched_job_count, "summary": ev.summary})
        sub.last_checked_at = now
    await db.commit()
    return {"checked_subscriptions": len(subs), "new_alerts": new_events}


async def import_user_market_dataset(
    db: AsyncSession,
    user: User,
    records: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Validate and import tenant-scoped job records without altering public benchmarks."""
    if not records:
        raise ValueError("Provide at least one job record to import.")
    await ensure_tenant_rls(db, user.tenant_id)
    now = datetime.now(timezone.utc)
    inserted = 0
    skipped = 0
    inserted_ids: List[str] = []

    for idx, rec in enumerate(records):
        title = str(rec.get("title") or "").strip()
        description = str(rec.get("description") or "").strip()
        if not title or len(description) < 10:
            raise ValueError(f"Record {idx} requires non-empty 'title' and 'description' (min 10 chars).")
        company = str(rec.get("company") or "User Imported").strip()[:200]
        location = str(rec.get("location") or "Remote").strip()[:200]
        country = str(rec.get("country") or "").strip()[:80] or None
        employment_type = str(rec.get("employment_type") or "").strip()[:60] or None
        fp = compute_job_fingerprint(title, company, description)

        existing = (
            await db.execute(
                select(Job.id).where(Job.tenant_id == user.tenant_id, Job.fingerprint == fp)
            )
        ).scalar_one_or_none()
        if existing:
            skipped += 1
            continue

        job = Job(
            tenant_id=user.tenant_id,
            title=title[:200],
            company=company,
            employer_name=company,
            location=location,
            country=country,
            employment_type=employment_type,
            years_required=parse_explicit_years_required(description),
            description=description,
            source="user_import",
            data_provenance="user_imported",
            fingerprint=fp,
            is_public=False,
            is_active=True,
            posted_at=now,
            fetched_at=now,
            last_verified_at=now,
        )
        db.add(job)
        await db.flush()

        for ex in extract_skills_with_evidence(description):
            db.add(
                JobRequirement(
                    job_id=job.id,
                    tenant_id=user.tenant_id,
                    skill_name=ex["skill_name"][:100],
                    canonical_id=ex["canonical_id"][:100],
                    importance="required",
                    expected_level=0.70,
                    evidence_snippet=(ex.get("sentence_text") or "")[:300],
                )
            )

        inserted += 1
        inserted_ids.append(job.id)

    db.add(
        AuditLog(
            tenant_id=user.tenant_id,
            user_id=user.id,
            action="MARKET_DATASET_IMPORTED",
            resource_type="job_batch",
            resource_id=inserted_ids[0] if inserted_ids else None,
        )
    )
    await db.commit()
    return {
        "inserted": inserted,
        "skipped_duplicates": skipped,
        "data_provenance": "user_imported",
        "job_ids": inserted_ids,
    }


async def list_market_subscriptions_and_alerts(
    db: AsyncSession,
    user: User,
) -> Dict[str, Any]:
    """List tenant-scoped market alert subscriptions and emitted events."""
    await ensure_tenant_rls(db, user.tenant_id)
    subs = (
        await db.execute(
            select(MarketAlertSubscription)
            .where(
                MarketAlertSubscription.tenant_id == user.tenant_id,
                MarketAlertSubscription.user_id == user.id,
            )
            .order_by(MarketAlertSubscription.created_at.desc())
        )
    ).scalars().all()
    events = (
        await db.execute(
            select(MarketAlertEvent)
            .where(
                MarketAlertEvent.tenant_id == user.tenant_id,
                MarketAlertEvent.user_id == user.id,
            )
            .order_by(MarketAlertEvent.created_at.desc())
            .limit(50)
        )
    ).scalars().all()
    return {
        "subscriptions": [
            {
                "id": s.id,
                "watch_type": s.watch_type,
                "watch_value": s.watch_value,
                "location_filter": s.location_filter,
                "is_active": s.is_active,
                "last_checked_at": s.last_checked_at.isoformat() if s.last_checked_at else None,
                "created_at": s.created_at.isoformat() if s.created_at else None,
            }
            for s in subs
        ],
        "alerts": [
            {
                "id": e.id,
                "subscription_id": e.subscription_id,
                "matched_job_count": e.matched_job_count,
                "sample_job_ids": e.sample_job_ids or [],
                "summary": e.summary,
                "is_read": e.is_read,
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in events
        ],
    }

