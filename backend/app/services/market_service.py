from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml
import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ml.forecasting import _period_sort_key, holt_forecast_with_status
from app.ml.taxonomy import taxonomy_service
from app.models.models import Job, JobRequirement, MarketTrend

logger = structlog.get_logger(__name__)
_MARKET_CONTEXT_CACHE: Dict[Tuple[str, int, str, str], Dict[str, Any]] = {}

_DECISIONS_PATH = Path(__file__).resolve().parents[2] / "spec" / "decisions.yaml"
_CONSTANTS_PATH = Path(__file__).resolve().parents[2] / "spec" / "constants.yaml"

_CHART_PALETTE = ["#2E5BFF", "#00DFC1", "#D0BCFF", "#F5B544", "#49FCDD", "#FF6B8A"]


def _load_market_config() -> Tuple[int, int, int]:
    min_sample = 30
    max_stale_days = 90
    top_k = 20
    if _DECISIONS_PATH.exists():
        try:
            raw = yaml.safe_load(_DECISIONS_PATH.read_text(encoding="utf-8")) or {}
            mkt = raw.get("market") or {}
            min_sample = int(mkt.get("min_sample_size", min_sample))
            max_stale_days = int(mkt.get("max_stale_days", max_stale_days))
        except (OSError, ValueError, TypeError) as exc:
            logger.warning("market_decisions_load_failed", error=str(exc))
    if _CONSTANTS_PATH.exists():
        try:
            raw_c = yaml.safe_load(_CONSTANTS_PATH.read_text(encoding="utf-8")) or {}
            sc = raw_c.get("scoring") or {}
            top_k = int(sc.get("MARKET_TOP_K_SKILLS", top_k))
        except (OSError, ValueError, TypeError) as exc:
            logger.warning("market_constants_load_failed", error=str(exc))
    return min_sample, max_stale_days, top_k


def format_job_salary(job: Job) -> Optional[str]:
    if job.salary_min is None and job.salary_max is None:
        return None
    cur = (job.salary_currency or "USD").upper()
    sym = {"$": "$", "USD": "$", "EUR": "€", "GBP": "£"}.get(cur, f"{cur} ")
    per = {"year": "/yr", "month": "/mo", "hour": "/hr"}.get((job.salary_period or "year").lower(), "")
    if job.salary_min is not None and job.salary_max is not None:
        if sym in ("$", "€", "£"):
            return f"{sym}{job.salary_min:,.0f} - {sym}{job.salary_max:,.0f}{per}"
        return f"{sym}{job.salary_min:,.0f} - {job.salary_max:,.0f}{per}"
    val = job.salary_min if job.salary_min is not None else job.salary_max
    return f"{sym}{val:,.0f}{per}"


def _quarter_label(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    q = ((dt.month - 1) // 3) + 1
    return f"{dt.year}-Q{q}"


def _pretty_quarter(period: str) -> str:
    if len(period) == 7 and "-Q" in period:
        yr, q = period.split("-Q", 1)
        return f"Q{q} ’{yr[-2:]}"
    return period


async def compute_skill_demand_context(
    db: AsyncSession,
    role_query: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Computes persisted DB skill demand frequencies and top-K skills without fake constants.
    Uses SQL GROUP BY aggregation and deterministic corpus-stamp caching for sub-millisecond reuse.
    """
    min_sample, max_stale_days, top_k = _load_market_config()

    stamp_row = (
        await db.execute(
            select(
                func.count(Job.id),
                func.max(Job.created_at),
                func.max(Job.last_verified_at),
            ).where(Job.tenant_id.is_(None), Job.is_active.is_(True))
        )
    ).first()
    cnt_all = int(stamp_row[0] or 0) if stamp_row else 0
    max_created = stamp_row[1].isoformat() if (stamp_row and stamp_row[1]) else ""
    max_verified = stamp_row[2].isoformat() if (stamp_row and stamp_row[2]) else ""
    cache_key = ((role_query or "").strip().lower(), cnt_all, max_created, max_verified)
    cached = _MARKET_CONTEXT_CACHE.get(cache_key)
    if cached is not None:
        return dict(cached)

    if cnt_all == 0:
        return {
            "data_status": "unavailable",
            "data_provenance": "none",
            "total_postings": 0,
            "min_sample_size": min_sample,
            "min_sample_size_met": False,
            "freshness_days": None,
            "latest_fetched_at": None,
            "market_demand_map": {},
            "skill_counts": {},
            "top_k_skills": [],
            "centrality_map": {},
        }

    job_rows = (
        await db.execute(
            select(
                Job.id,
                Job.title,
                Job.data_provenance,
                Job.fetched_at,
                Job.posted_at,
                Job.created_at,
            ).where(Job.tenant_id.is_(None), Job.is_active.is_(True))
        )
    ).all()

    # Filter out synthetic records first if real historical/public_feed records exist
    real_jobs = [j for j in job_rows if (j.data_provenance or "manual") in ("public_feed", "historical")]
    pool = real_jobs if real_jobs else job_rows

    if role_query and role_query.strip():
        rq = role_query.strip().lower()
        tokens = [t for t in rq.split() if len(t) > 2]
        matched = [j for j in pool if rq in (j.title or "").lower() or any(t in (j.title or "").lower() for t in tokens)]
        if matched:
            pool = matched

    job_ids = [j.id for j in pool]
    cid_expr = func.coalesce(
        func.nullif(func.lower(func.trim(JobRequirement.canonical_id)), ""),
        func.lower(func.trim(JobRequirement.skill_name)),
    )
    agg_rows = (
        await db.execute(
            select(cid_expr.label("cid"), func.count(func.distinct(JobRequirement.job_id)).label("cnt"))
            .where(JobRequirement.job_id.in_(job_ids))
            .group_by(cid_expr)
        )
    ).all()

    skill_counts: Counter[str] = Counter()
    for cid_val, cnt_val in agg_rows:
        if cid_val:
            skill_counts[str(cid_val)] = int(cnt_val)

    total_postings = len(pool)
    provenances = sorted({j.data_provenance or "unknown" for j in pool})
    prov_label = provenances[0] if len(provenances) == 1 else "mixed"

    timestamps = [j.fetched_at or j.posted_at or j.created_at for j in pool if (j.fetched_at or j.posted_at or j.created_at)]
    latest_ts = max(timestamps) if timestamps else None
    freshness_days: Optional[int] = None
    if latest_ts is not None:
        ts_utc = latest_ts if latest_ts.tzinfo else latest_ts.replace(tzinfo=timezone.utc)
        freshness_days = max(0, (datetime.now(timezone.utc) - ts_utc).days)

    is_stale = freshness_days is not None and freshness_days > max_stale_days
    min_met = total_postings >= min_sample

    if total_postings == 0 or not skill_counts:
        status = "unavailable"
    elif is_stale:
        status = "stale"
    elif not min_met:
        status = "limited_sample"
    elif prov_label == "synthetic":
        status = "synthetic"
    else:
        status = "available"

    # Laplace smoothing per spec/decisions.yaml
    market_demand_map: Dict[str, float] = {
        cid: round((cnt + 1.0) / (total_postings + 2.0), 4)
        for cid, cnt in skill_counts.items()
    }
    top_k_skills = [cid for cid, _ in skill_counts.most_common(top_k)]
    centrality_map = taxonomy_service.compute_centrality_scores(list(skill_counts.keys()))

    result = {
        "data_status": status,
        "data_provenance": prov_label,
        "total_postings": total_postings,
        "min_sample_size": min_sample,
        "min_sample_size_met": min_met,
        "freshness_days": freshness_days,
        "latest_fetched_at": latest_ts.isoformat() if latest_ts else None,
        "market_demand_map": market_demand_map,
        "skill_counts": dict(skill_counts),
        "top_k_skills": top_k_skills,
        "centrality_map": centrality_map,
    }
    if len(_MARKET_CONTEXT_CACHE) >= 128:
        _MARKET_CONTEXT_CACHE.clear()
    _MARKET_CONTEXT_CACHE[cache_key] = result
    return dict(result)


async def build_market_snapshot(
    db: AsyncSession,
    skill: Optional[str] = None,
    role: Optional[str] = None,
) -> Dict[str, Any]:
    ctx = await compute_skill_demand_context(db, role_query=role)
    total_postings = ctx["total_postings"]

    jobs_res = await db.execute(select(Job).where(Job.tenant_id.is_(None), Job.is_active.is_(True)))
    public_jobs = jobs_res.scalars().all()
    real_jobs = [j for j in public_jobs if (j.data_provenance or "manual") in ("public_feed", "historical")]
    analysis_jobs = real_jobs if real_jobs else public_jobs
    analysis_job_map = {j.id: j for j in analysis_jobs}

    req_rows = []
    if analysis_job_map:
        req_res = await db.execute(
            select(JobRequirement).where(JobRequirement.job_id.in_(list(analysis_job_map.keys())))
        )
        req_rows = req_res.scalars().all()

    # 1. Salary bands grouped cleanly without cross-currency or period mixing
    salary_buckets: Dict[Tuple[str, str, str], List[Tuple[float, float]]] = defaultdict(list)
    for j in analysis_jobs:
        if j.salary_min is not None and j.salary_max is not None and j.salary_currency:
            key = (j.title[:60], j.salary_currency.upper(), (j.salary_period or "year").lower())
            salary_buckets[key].append((float(j.salary_min), float(j.salary_max)))

    salary_bands: List[Dict[str, Any]] = []
    for (title, cur, per), vals in sorted(salary_buckets.items(), key=lambda kv: -len(kv[1]))[:8]:
        avg_min = sum(v[0] for v in vals) / len(vals)
        avg_max = sum(v[1] for v in vals) / len(vals)
        sym = {"USD": "$", "EUR": "€", "GBP": "£"}.get(cur, f"{cur} ")
        unit = {"year": "/yr", "month": "/mo", "hour": "/hr"}.get(per, "")
        salary_bands.append({
            "title": title,
            "band": f"{sym}{avg_min:,.0f} - {sym}{avg_max:,.0f}{unit}",
            "min": round(avg_min, 2),
            "max": round(avg_max, 2),
            "currency": cur,
            "period": per,
            "sample_size": len(vals),
        })

    # 2. Skill co-occurrence from real JobRequirement groups
    skills_per_job: Dict[str, List[str]] = defaultdict(list)
    for r in req_rows:
        if r.skill_name not in skills_per_job[r.job_id]:
            skills_per_job[r.job_id].append(r.skill_name)

    pair_counts: Counter[Tuple[str, str]] = Counter()
    for _jid, slist in skills_per_job.items():
        uniq = sorted(set(slist))[:25]
        for a, b in combinations(uniq, 2):
            pair_counts[(a, b)] += 1

    skill_cooccurrence = [
        {"skill_a": a, "skill_b": b, "count": cnt}
        for (a, b), cnt in pair_counts.most_common(8)
    ]

    # 3. Demand share from real skill counts
    counts_by_cid = Counter(ctx.get("skill_counts") or {})
    denom = max(1, total_postings)
    demand_share = []
    for idx, (cid, cnt) in enumerate(counts_by_cid.most_common(5)):
        item = taxonomy_service.get_skill(cid)
        label = item["name"] if item else cid.title()
        pct = round((cnt / denom) * 100.0, 1)
        demand_share.append({
            "label": label,
            "value": pct,
            "maxValue": 100,
            "weight": cnt,
            "color": _CHART_PALETTE[idx % len(_CHART_PALETTE)],
        })

    # 4. Chronological trend series + Holt forecast (ONLY if >= 4 distinct time periods)
    target_skill_norm = taxonomy_service.normalize_skill(skill) if skill else None
    target_cid = target_skill_norm[0] if target_skill_norm else (ctx["top_k_skills"][0] if ctx["top_k_skills"] else None)
    target_skill_name = (
        (taxonomy_service.get_skill(target_cid) or {}).get("name", target_cid)
        if target_cid
        else "All Skills"
    )

    trend_stmt = select(MarketTrend)
    if target_cid:
        trend_stmt = trend_stmt.where(MarketTrend.skill_name.ilike(target_skill_name))
    trend_rows = (await db.execute(trend_stmt)).scalars().all()

    period_totals: Counter[str] = Counter()
    period_skill_hits: Counter[str] = Counter()
    for j in analysis_jobs:
        p = _quarter_label(j.posted_at or j.fetched_at or j.created_at)
        if p:
            period_totals[p] += 1

    job_period_lookup = {
        j.id: _quarter_label(j.posted_at or j.fetched_at or j.created_at)
        for j in analysis_jobs
    }
    if target_cid:
        matched_jobs_per_period: Dict[str, set[str]] = defaultdict(set)
        for r in req_rows:
            if (r.canonical_id or "").lower() == target_cid:
                per = job_period_lookup.get(r.job_id)
                if per:
                    matched_jobs_per_period[per].add(r.job_id)
        for per, jset in matched_jobs_per_period.items():
            period_skill_hits[per] = len(jset)

    # Merge explicit MarketTrend observations if present and valid chronological snapshot_ids
    period_values: Dict[str, float] = {}
    for tr in trend_rows:
        if tr.snapshot_id and "-Q" in tr.snapshot_id:
            period_values[tr.snapshot_id] = round(float(tr.posting_frequency) * 100.0, 2)

    for per, tot in period_totals.items():
        if per not in period_values and tot > 0:
            hits = period_skill_hits.get(per, 0) if target_cid else tot
            period_values[per] = round((hits / tot) * 100.0, 2)

    ordered_periods = sorted(period_values.items(), key=lambda kv: _period_sort_key(kv[0]))
    holt_out = holt_forecast_with_status(ordered_periods, alpha=0.3, beta=0.2, h=4)

    series: List[Dict[str, Any]] = [
        {
            "quarter": _pretty_quarter(per),
            "period": per,
            "skill": target_skill_name,
            "demand": val,
            "forecast": None,
        }
        for per, val in ordered_periods
    ]
    if holt_out["status"] == "available" and series:
        series[-1]["forecast"] = series[-1]["demand"]
        for fc in holt_out["forecasts"]:
            series.append({
                "quarter": _pretty_quarter(fc["quarter"]),
                "period": fc["quarter"],
                "skill": target_skill_name,
                "demand": None,
                "forecast": fc["forecast"],
                "confidence_lower": fc["confidence_lower"],
                "confidence_upper": fc["confidence_upper"],
            })

    historical = [p for p in series if p["demand"] is not None]
    forecast_points = [p for p in series if p["forecast"] is not None]

    # Top growing skills only when >= 2 periods exist; otherwise top demanded skills with growth=None
    top_growing_skills: List[Dict[str, Any]] = []
    for cid, cnt in counts_by_cid.most_common(5):
        item = taxonomy_service.get_skill(cid)
        label = item["name"] if item else cid.title()
        share_pct = round((cnt / denom) * 100.0, 1)
        top_growing_skills.append({
            "name": label,
            "canonical_id": cid,
            "growth": None if len(ordered_periods) < 2 else share_pct,
            "posting_share_pct": share_pct,
            "posting_count": cnt,
        })

    return {
        "data_status": ctx["data_status"],
        "data_provenance": ctx["data_provenance"],
        "sample_size": total_postings,
        "min_sample_size": ctx["min_sample_size"],
        "min_sample_size_met": ctx["min_sample_size_met"],
        "freshness_days": ctx["freshness_days"],
        "latest_fetched_at": ctx["latest_fetched_at"],
        "target_skill": target_skill_name,
        "forecast_status": holt_out["status"],
        "forecast_reason": holt_out["reason"],
        "series": series,
        "historical": historical,
        "forecast": forecast_points,
        "salary_bands": salary_bands,
        "salary_status": "available" if salary_bands else "unavailable",
        "skill_cooccurrence": skill_cooccurrence,
        "top_growing_skills": top_growing_skills,
        "demand_share": demand_share,
    }


async def build_agent_market_insights(
    db: Optional[AsyncSession],
    target_role: str = "",
) -> Dict[str, Any]:
    if db is None:
        return {
            "data_status": "unavailable",
            "data_provenance": "none",
            "sample_size": 0,
            "role_demand_index": None,
            "demand_velocity": None,
            "salary_band": None,
            "quarterly_forecast": [],
            "forecast_status": "unavailable",
            "top_demanded_skills": [],
            "market_demand_map": {},
            "top_k_skills": [],
        }

    snapshot = await build_market_snapshot(db, role=target_role or None)
    ctx = await compute_skill_demand_context(db, role_query=target_role or None)

    top_skills_names = [
        (taxonomy_service.get_skill(cid) or {}).get("name", cid)
        for cid in ctx["top_k_skills"][:8]
    ]
    top_band = snapshot["salary_bands"][0] if snapshot["salary_bands"] else None

    return {
        "data_status": ctx["data_status"],
        "data_provenance": ctx["data_provenance"],
        "sample_size": ctx["total_postings"],
        "min_sample_size_met": ctx["min_sample_size_met"],
        "freshness_days": ctx["freshness_days"],
        "role_demand_index": round((ctx["total_postings"] / max(1, ctx["min_sample_size"])) * 100.0, 1)
        if ctx["total_postings"] > 0 and ctx["data_status"] != "unavailable"
        else None,
        "demand_velocity": None if snapshot["forecast_status"] != "available" else "Computed from chronological series",
        "salary_band": top_band,
        "quarterly_forecast": snapshot["forecast"],
        "forecast_status": snapshot["forecast_status"],
        "forecast_reason": snapshot["forecast_reason"],
        "top_demanded_skills": top_skills_names,
        "market_demand_map": ctx["market_demand_map"],
        "top_k_skills": ctx["top_k_skills"],
    }
