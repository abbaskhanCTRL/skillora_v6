from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from sqlalchemy import Float, bindparam, case, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ml.embeddings import get_text_embedding
from app.ml.retrieval import rank_documents_hybrid
from app.ml.taxonomy import taxonomy_service
from app.models.models import Job, JobRequirement, PgVector384
from app.services.market_service import format_job_salary


def _normalize_cand_cids(cand_skills: Iterable[str]) -> Set[str]:
    out: Set[str] = set()
    for s in cand_skills:
        s_clean = (s or "").strip()
        if not s_clean:
            continue
        norm = taxonomy_service.normalize_skill(s_clean)
        out.add(norm[0] if norm else s_clean.lower())
    return out


async def search_and_rank_jobs(
    db: AsyncSession,
    *,
    cand_skills: Optional[Iterable[str]] = None,
    tenant_id: Optional[str] = None,
    q: Optional[str] = None,
    location: Optional[str] = None,
    country: Optional[str] = None,
    employment_type: Optional[str] = None,
    remote: Optional[bool] = None,
    is_active: bool = True,
    provenance: Optional[str] = None,
    limit: int = 60,
) -> List[Dict[str, Any]]:
    """
    Hybrid dense + lexical/canonical RRF job search and candidate matching over PostgreSQL.
    Uses stored pgvector(384) job embeddings when present, flat requirement projection
    instead of full ORM graph hydration, and offloads RRF scoring off the async event loop.
    """
    cand_list = [s for s in (cand_skills or []) if s and s.strip()]
    cand_cids = _normalize_cand_cids(cand_list)

    query_parts = []
    if q and q.strip():
        query_parts.append(q.strip())
    if cand_list:
        query_parts.append(" ".join(cand_list[:40]))
    query_text = " ".join(query_parts).strip()
    has_ranking = bool(query_text or cand_cids)

    dense_col: Any = literal(None).label("dense_dist")
    if has_ranking and query_text:
        q_vec = await asyncio.to_thread(get_text_embedding, query_text)
        if q_vec and any(abs(float(v)) > 1e-12 for v in q_vec):
            q_param = bindparam("q_vec", value=q_vec, type_=PgVector384())
            dense_col = case(
                (Job.embedding.is_not(None), Job.embedding.op("<=>", return_type=Float)(q_param)),
                else_=None,
            ).label("dense_dist")

    if tenant_id:
        scope_cond = (Job.tenant_id == tenant_id) | (Job.is_public.is_(True) & Job.tenant_id.is_(None))
    else:
        scope_cond = Job.is_public.is_(True) & Job.tenant_id.is_(None)

    stmt = (
        select(
            Job.id,
            Job.tenant_id,
            Job.title,
            Job.company,
            Job.employer_name,
            Job.location,
            Job.country,
            Job.employment_type,
            Job.source,
            Job.data_provenance,
            Job.years_required,
            Job.salary_min,
            Job.salary_max,
            Job.salary_currency,
            Job.salary_period,
            Job.url,
            Job.posted_at,
            Job.fingerprint,
            func.left(Job.description, 600).label("desc_prefix"),
            dense_col,
        )
        .where(scope_cond, Job.is_active.is_(is_active))
    )

    if location and location.strip():
        stmt = stmt.where(Job.location.ilike(f"%{location.strip()}%"))
    if provenance and provenance.strip():
        stmt = stmt.where(func.lower(Job.data_provenance) == provenance.strip().lower())
    if remote is True:
        stmt = stmt.where(Job.location.ilike("%remote%") | Job.employment_type.ilike("%remote%"))

    has_post_filter = bool((q and q.strip()) or country or employment_type or remote is not None)
    fetch_limit = 400 if (has_ranking or has_post_filter) else min(400, max(limit * 4, 80))

    stmt = stmt.order_by(Job.posted_at.desc().nullslast(), Job.created_at.desc()).limit(fetch_limit)
    job_rows = (await db.execute(stmt)).all()
    if not job_rows:
        return []

    job_ids = [r.id for r in job_rows]
    req_rows = (
        await db.execute(
            select(JobRequirement.job_id, JobRequirement.skill_name, JobRequirement.canonical_id).where(
                JobRequirement.job_id.in_(job_ids)
            )
        )
    ).all()

    reqs_by_job: Dict[str, Tuple[List[str], Set[str]]] = defaultdict(lambda: ([], set()))
    for r_job_id, s_name, c_id in req_rows:
        names, cids = reqs_by_job[r_job_id]
        if s_name:
            names.append(s_name)
        cid_norm = (c_id or s_name or "").strip().lower()
        if cid_norm:
            cids.add(cid_norm)

    q_lower = q.strip().lower() if q and q.strip() else None
    loc_lower = location.strip().lower() if location and location.strip() else None
    country_lower = country.strip().lower() if country and country.strip() else None
    emp_lower = employment_type.strip().lower() if employment_type and employment_type.strip() else None
    prov_lower = provenance.strip().lower() if provenance and provenance.strip() else None

    dedup_seen: Set[str] = set()
    docs: List[Dict[str, Any]] = []
    job_by_id: Dict[str, Any] = {}

    for j in job_rows:
        req_names, req_cids = reqs_by_job.get(j.id, ([], set()))
        loc_val = j.location or ""
        emp_val = j.employment_type or ""
        is_remote = "remote" in loc_val.lower() or "remote" in emp_val.lower()

        if q_lower:
            haystack = f"{j.title} {j.company} {j.desc_prefix or ''} {' '.join(req_names)}".lower()
            if q_lower not in haystack:
                continue
        if loc_lower and loc_lower not in loc_val.lower():
            continue
        if country_lower and country_lower not in (j.country or loc_val).lower():
            continue
        if emp_lower and emp_lower not in emp_val.lower():
            continue
        if remote is not None and is_remote != remote:
            continue
        if prov_lower and (j.data_provenance or "").lower() != prov_lower:
            continue

        dedup_key = j.fingerprint or f"{j.title.strip().lower()}|{j.company.strip().lower()}"
        if j.tenant_id is None and dedup_key in dedup_seen:
            continue
        dedup_seen.add(dedup_key)

        job_by_id[j.id] = j
        docs.append({
            "id": j.id,
            "text": f"{j.title} {j.company} {' '.join(req_names)} {(j.desc_prefix or '')[:500]}",
            "canonical_ids": req_cids,
            "req_names": req_names,
            "is_remote": is_remote,
            "dense_score": (1.0 - float(j.dense_dist)) if j.dense_dist is not None else None,
        })

    if not docs:
        return []

    ranked_docs, retrieval_mode = await asyncio.to_thread(
        rank_documents_hybrid,
        query_text=query_text,
        documents=docs,
        candidate_cids=cand_cids,
    )

    prov_order = {"public_feed": 0, "manual": 1, "historical": 2, "synthetic": 3}

    items: List[Dict[str, Any]] = []
    for doc in ranked_docs:
        j = job_by_id[doc["id"]]
        req_cids = doc["canonical_ids"]
        req_names = doc["req_names"]
        overlap = len(cand_cids & req_cids) if cand_cids else 0
        skill_match_pct = round((overlap / len(req_cids)) * 100) if (cand_cids and req_cids) else 0

        items.append({
            "id": j.id,
            "title": j.title,
            "company": j.company or "Unspecified Employer",
            "employer_name": j.employer_name or j.company,
            "location": j.location or "Unspecified",
            "country": j.country,
            "employment_type": j.employment_type,
            "remote": doc["is_remote"],
            "source": j.source or "manual",
            "data_provenance": j.data_provenance,
            "years_required": j.years_required,
            "match": skill_match_pct,
            "skill_match_pct": skill_match_pct,
            "retrieval_score": doc.get("retrieval_score"),
            "rrf_score": doc.get("rrf_score"),
            "retrieval_mode": retrieval_mode,
            "skill_overlap_count": overlap,
            "total_requirements": len(req_cids),
            "salary": format_job_salary(j),
            "salary_min": j.salary_min,
            "salary_max": j.salary_max,
            "salary_currency": j.salary_currency,
            "salary_period": j.salary_period,
            "url": j.url,
            "posted_at": j.posted_at.isoformat() if j.posted_at else None,
            "trend": None,
            "skills": req_names[:8],
            "required_skills": req_names[:8],
            "_prov_rank": prov_order.get((j.data_provenance or "synthetic").lower(), 4),
            "_ret_sort": doc.get("retrieval_score") or 0.0,
        })

    if query_text:
        items.sort(key=lambda x: (x["_ret_sort"], x["skill_match_pct"], -x["_prov_rank"]), reverse=True)
    else:
        items.sort(key=lambda x: x["_prov_rank"])

    for it in items:
        it.pop("_prov_rank", None)
        it.pop("_ret_sort", None)

    return items[:limit]
