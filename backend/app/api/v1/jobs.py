import asyncio
import uuid
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import delete, select, text, func
from sqlalchemy.orm import selectinload
from app.core.database import get_db
from app.core.dependencies import get_current_user, get_optional_current_user
from app.core.lineage import get_model_lineage_snapshot
from app.core.rbac import require_permission
from app.ml.embeddings import get_text_embedding
from app.ml.scoring import scoring_engine
from app.models.models import Analysis, AuditLog, User, Job, JobRequirement, CandidateSkill, SkillGap
from app.ml.taxonomy import taxonomy_service
from app.schemas.schemas import (
    ResponseEnvelope,
    JobCreateRequest,
    JobResponse,
    JobRequirementSchema,
    ManualJobRequest,
)
from app.services.candidate_context import load_candidate_scoring_context, summarize_dimension_gaps
from app.services.profile_service import ensure_tenant_rls

router = APIRouter(prefix="/jobs", tags=["Jobs"])

@router.post("/paste", response_model=ResponseEnvelope[JobResponse])
async def paste_job(
    req: JobCreateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if req.is_public and user.role not in ("recruiter", "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only recruiters or administrators may publish public job postings.",
        )

    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, true)"),
        {"tid": str(user.tenant_id)},
    )

    # Create private or public job
    job = Job(
        id=str(uuid.uuid4()),
        tenant_id=user.tenant_id if not req.is_public else None,
        title=req.title,
        company=req.company,
        location=req.location,
        seniority=req.seniority,
        years_required=req.years_required,
        description=req.description,
        source="manual_paste",
        is_public=req.is_public,
    )
    db.add(job)
    await db.flush()

    # Decompose requirements using shared canonical taxonomy extractor (never invent fallback defaults)
    req_schemas = []
    extracted_reqs = taxonomy_service.extract_job_requirements(req.description)
    emb_text = f"{job.title} {job.company or ''} {' '.join(i['skill_name'] for i in extracted_reqs)} {(job.description or '')[:500]}"
    job.embedding = await asyncio.to_thread(get_text_embedding, emb_text)
    for item in extracted_reqs:
        j_req = JobRequirement(
            job_id=job.id,
            tenant_id=job.tenant_id,
            skill_name=item["skill_name"],
            canonical_id=item["canonical_id"],
            importance=item["importance"],
            expected_level=item["expected_level"],
            evidence_snippet=item["evidence_snippet"],
        )
        db.add(j_req)
        req_schemas.append(
            JobRequirementSchema(
                skill_name=item["skill_name"],
                canonical_id=item["canonical_id"],
                importance=item["importance"],
                expected_level=item["expected_level"],
                evidence_snippet=item["evidence_snippet"],
            )
        )

    await db.commit()

    resp_data = JobResponse(
        id=job.id,
        title=job.title,
        company=job.company,
        location=job.location,
        seniority=job.seniority,
        years_required=job.years_required,
        description=job.description,
        source=job.source,
        is_public=job.is_public,
        requirements=req_schemas,
    )
    return ResponseEnvelope(data=resp_data)


@router.delete("/{job_id}", response_model=ResponseEnvelope[dict])
async def delete_job(
    job_id: str,
    user: User = Depends(require_permission("jobs", "delete")),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(Job).where(Job.id == job_id, Job.tenant_id == user.tenant_id)
    res = await db.execute(stmt)
    job = res.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    await db.delete(job)
    await db.commit()
    return ResponseEnvelope(data={"message": f"Job {job_id} deleted successfully"})


@router.post("/manual")
async def analyze_manual_job(
    req: ManualJobRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    from app.services.market_service import compute_skill_demand_context

    desc = (req.description or "").strip()
    if len(desc) < 30:
        raise HTTPException(
            status_code=422,
            detail="Job description text must be at least 30 characters so requirements can be extracted reliably.",
        )

    await ensure_tenant_rls(db, user.tenant_id)
    title_clean = (req.title or "").strip() or "Analyzed Role Description"
    company_clean = (req.company or "").strip() or None

    details = taxonomy_service.extract_structured_jd_details(desc, title=title_clean)
    extracted = details["requirements"]
    req_items = details["required_skills"]
    opt_items = details["preferred_skills"]

    emb_text = f"{title_clean} {company_clean or ''} {' '.join(i['skill_name'] for i in extracted)} {desc[:500]}"
    job_embedding = await asyncio.to_thread(get_text_embedding, emb_text)

    job = Job(
        id=str(uuid.uuid4()),
        tenant_id=user.tenant_id,
        title=title_clean,
        company=company_clean or "Manual JD Paste",
        seniority=details.get("seniority"),
        years_required=details.get("years_required"),
        description=desc,
        source="manual_paste",
        data_provenance="manual",
        is_public=False,
        embedding=job_embedding,
    )
    db.add(job)
    await db.flush()

    for item in extracted:
        db.add(
            JobRequirement(
                job_id=job.id,
                tenant_id=user.tenant_id,
                skill_name=item["skill_name"],
                canonical_id=item["canonical_id"],
                importance=item["importance"],
                expected_level=item["expected_level"],
                evidence_snippet=item["evidence_snippet"],
            )
        )

    ctx = await load_candidate_scoring_context(db, user)
    cand_skills = ctx["candidate_skills"]
    analysis_id: Optional[str] = None
    score_res: Optional[Dict[str, Any]] = None
    matched_skills: List[str] = []
    partial_skills: List[str] = []
    missing_skills: List[str] = []

    if cand_skills and extracted:
        market_data = await compute_skill_demand_context(db, role_query=title_clean)
        score_res = scoring_engine.compute_scores(
            candidate_skills=cand_skills,
            job_requirements=extracted,
            proficiencies=ctx["proficiencies"],
            candidate_years=ctx["candidate_years"],
            job_years_required=details.get("years_required"),
            market_data=market_data,
            extraction_quality=ctx["extraction_quality"],
        )
        matched_skills, partial_skills, missing_skills = summarize_dimension_gaps(score_res)

        if ctx["resume"] is not None:
            lineage = get_model_lineage_snapshot()
            analysis = Analysis(
                id=str(uuid.uuid4()),
                tenant_id=user.tenant_id,
                user_id=user.id,
                resume_id=ctx["resume"].id,
                job_id=job.id,
                scoring_version=score_res.get("scoring_version", lineage["scoring_version"]),
                embedding_model=lineage["embedding_model"],
                taxonomy_version=lineage["taxonomy_version"],
                extractor_version=lineage["extractor_version"],
                prompt_version=lineage["prompt_version"],
                config_hash=lineage["config_hash"],
                status="complete",
                readiness_raw=score_res["readiness_raw"],
                partial=score_res["partial"],
                skill_coverage=score_res["skill_coverage"]["value"],
                critical_coverage=score_res["critical_coverage"]["value"],
                semantic_alignment=score_res["semantic_alignment"]["value"],
                experience_score=score_res["experience"]["value"],
                market_score=score_res["market"]["value"],
                weights=score_res.get("weights", {}),
                effective_weights=score_res.get("effective_weights", {}),
                evidence_quality=score_res["evidence_quality"]["score"],
                disclaimer=score_res.get("disclaimer", ""),
            )
            db.add(analysis)
            await db.flush()
            for g in score_res.get("gaps") or []:
                db.add(
                    SkillGap(
                        tenant_id=user.tenant_id,
                        analysis_id=analysis.id,
                        skill_name=g["skill_name"],
                        importance=g.get("importance", "required"),
                        required_level=g.get("required_level", 0.70),
                        user_proficiency=g.get("user_proficiency", 0.0),
                        gap_size=g.get("gap_size", 0.0),
                        status=g.get("status", "MISSING"),
                        is_critical=bool(g.get("is_critical", False)),
                        priority=g.get("priority", 0.0),
                        reason_code=g.get("reason_code", "GAP_EVALUATED"),
                        evidence_snippet=g.get("evidence_snippet"),
                    )
                )
            analysis_id = analysis.id

    db.add(
        AuditLog(
            tenant_id=user.tenant_id,
            user_id=user.id,
            action="MANUAL_JD_ANALYZED",
            resource_type="job",
            resource_id=job.id,
        )
    )
    await ensure_tenant_rls(db, user.tenant_id)
    await db.commit()

    readiness = round(score_res["readiness_raw"], 1) if (score_res and score_res.get("readiness_raw") is not None) else None
    status_val = "computed" if (score_res and readiness is not None) else (
        "no_requirements_extracted" if not extracted else "insufficient_candidate_evidence"
    )

    return {
        "id": job.id,
        "job_id": job.id,
        "analysis_id": analysis_id,
        "title": job.title,
        "company": job.company,
        "source": job.source,
        "data_provenance": job.data_provenance,
        "seniority": details.get("seniority"),
        "years_required": details.get("years_required"),
        "requirements": extracted,
        "required_skills": [item["skill_name"] for item in req_items],
        "optional_skills": [item["skill_name"] for item in opt_items],
        "tools_technologies": details.get("tools_technologies", []),
        "responsibilities": details.get("responsibilities", []),
        "education_requirements": details.get("education_requirements", []),
        "certification_requirements": details.get("certification_requirements", []),
        "extraction_confidence": details.get("extraction_confidence"),
        "confidence_warning": details.get("confidence_warning"),
        "compatibility": readiness,
        "match_score": readiness,
        "partial": score_res["partial"] if score_res else True,
        "dimensions": {
            "skill_coverage": score_res["skill_coverage"] if score_res else None,
            "critical_coverage": score_res["critical_coverage"] if score_res else None,
            "semantic_alignment": score_res["semantic_alignment"] if score_res else None,
            "experience": score_res["experience"] if score_res else None,
            "market": score_res["market"] if score_res else None,
        } if score_res else None,
        "matched_skills": matched_skills,
        "partial_skills": partial_skills,
        "missing_skills": missing_skills,
        "status": status_val,
    }


@router.patch("/{job_id}/requirements")
async def update_manual_job_requirements(
    job_id: str,
    payload: Dict[str, Any],
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Allow candidate review/correction of extracted requirements on a tenant-owned manual job."""
    await ensure_tenant_rls(db, user.tenant_id)
    stmt = (
        select(Job)
        .where(Job.id == job_id, Job.tenant_id == user.tenant_id)
        .options(selectinload(Job.requirements))
    )
    job = (await db.execute(stmt)).scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Manual job record not found")

    raw_reqs = payload.get("requirements")
    if not isinstance(raw_reqs, list):
        raise HTTPException(status_code=422, detail="'requirements' list is required")

    await db.execute(delete(JobRequirement).where(JobRequirement.job_id == job.id))
    saved_reqs: List[Dict[str, Any]] = []
    seen_cids: set[str] = set()
    for item in raw_reqs:
        if not isinstance(item, dict):
            continue
        name_raw = str(item.get("skill_name") or "").strip()
        if not name_raw:
            continue
        norm = taxonomy_service.normalize_skill(name_raw)
        cid = norm[0] if norm else name_raw.lower()
        display = norm[1] if norm else name_raw
        if cid in seen_cids:
            continue
        seen_cids.add(cid)
        imp = "preferred" if str(item.get("importance") or "required").lower() == "preferred" else "required"
        exp_lvl = float(item.get("expected_level") or 0.70)
        exp_lvl = round(max(0.2, min(1.0, exp_lvl)), 2)
        snippet = str(item.get("evidence_snippet") or f"User-reviewed requirement: {display}")[:240]
        db.add(
            JobRequirement(
                job_id=job.id,
                tenant_id=user.tenant_id,
                skill_name=display,
                canonical_id=cid,
                importance=imp,
                expected_level=exp_lvl,
                evidence_snippet=snippet,
            )
        )
        saved_reqs.append(
            {
                "skill_name": display,
                "canonical_id": cid,
                "importance": imp,
                "expected_level": exp_lvl,
                "evidence_snippet": snippet,
            }
        )

    await ensure_tenant_rls(db, user.tenant_id)
    await db.commit()
    return {
        "job_id": job.id,
        "requirements": saved_reqs,
        "required_skills": [r["skill_name"] for r in saved_reqs if r["importance"] != "preferred"],
        "optional_skills": [r["skill_name"] for r in saved_reqs if r["importance"] == "preferred"],
    }


@router.post("/compare")
async def compare_jobs(
    payload: Optional[Dict[str, Any]] = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> List[Dict[str, Any]]:
    from app.ml.retrieval import rank_documents_hybrid
    from app.services.job_matching import _normalize_cand_cids
    from app.services.market_service import compute_skill_demand_context, format_job_salary

    await ensure_tenant_rls(db, user.tenant_id)
    ctx = await load_candidate_scoring_context(db, user)
    cand_skills = ctx["candidate_skills"]
    cand_names = [s["skill_name"] for s in cand_skills]
    cand_cids = _normalize_cand_cids(cand_names)

    requested_ids = list((payload or {}).get("job_ids") or [])
    stmt = (
        select(Job)
        .where((Job.tenant_id == user.tenant_id) | (Job.is_public.is_(True) & Job.tenant_id.is_(None)))
        .options(selectinload(Job.requirements))
    )
    if requested_ids:
        stmt = stmt.where(Job.id.in_(requested_ids))
    else:
        stmt = stmt.order_by(Job.created_at.desc()).limit(4)

    jobs = (await db.execute(stmt)).scalars().all()
    await ensure_tenant_rls(db, user.tenant_id)
    if not jobs:
        return []

    job_reqs_map: Dict[str, List[Dict[str, Any]]] = {}
    docs: List[Dict[str, Any]] = []
    for j in jobs:
        reqs = [
            {
                "skill_name": r.skill_name,
                "canonical_id": r.canonical_id,
                "importance": r.importance or "required",
                "expected_level": r.expected_level or 0.70,
                "evidence_snippet": r.evidence_snippet,
            }
            for r in j.requirements
        ]
        if not reqs and j.description:
            reqs = taxonomy_service.extract_job_requirements(j.description)
        job_reqs_map[j.id] = reqs
        req_cids = {(r.get("canonical_id") or r["skill_name"]).strip().lower() for r in reqs}
        docs.append(
            {
                "id": j.id,
                "text": f"{j.title} {j.company or ''} {' '.join(r['skill_name'] for r in reqs)} {(j.description or '')[:400]}",
                "canonical_ids": req_cids,
                "embedding": j.embedding,
            }
        )

    rrf_scores: Dict[str, float] = {}
    if docs and cand_names:
        ranked, _ = await asyncio.to_thread(
            rank_documents_hybrid,
            query_text=" ".join(cand_names[:40]),
            documents=docs,
            candidate_cids=cand_cids,
        )
        for doc in ranked:
            rrf_scores[doc["id"]] = float(doc.get("rrf_score", 0.0))

    market_cache: Dict[str, Dict[str, Any]] = {}
    out: List[Dict[str, Any]] = []
    for j in jobs:
        reqs = job_reqs_map[j.id]
        req_names = [r["skill_name"] for r in reqs]
        role_key = (j.title or "").strip().lower()
        if role_key not in market_cache:
            market_cache[role_key] = await compute_skill_demand_context(db, role_query=j.title or "")
        market_data = market_cache[role_key]

        score_res = scoring_engine.compute_scores(
            candidate_skills=cand_skills,
            job_requirements=reqs,
            proficiencies=ctx["proficiencies"],
            candidate_years=ctx["candidate_years"],
            job_years_required=j.years_required,
            market_data=market_data,
            extraction_quality=ctx["extraction_quality"],
        ) if (cand_skills and reqs) else None

        matched_skills, partial_skills, missing_skills = (
            summarize_dimension_gaps(score_res) if score_res else ([], [], req_names)
        )
        comp_score = round(score_res["readiness_raw"], 1) if (score_res and score_res.get("readiness_raw") is not None) else None

        unavailable_dims: List[str] = []
        dims_out: Dict[str, Any] = {}
        if score_res:
            for dk in ("skill_coverage", "critical_coverage", "semantic_alignment", "experience", "market"):
                dval = score_res.get(dk, {})
                dims_out[dk] = dval
                if dval.get("status") != "available":
                    unavailable_dims.append(dk)

        limitations: List[str] = []
        if not cand_skills:
            limitations.append("No candidate resume or confirmed skills available yet.")
        if not reqs:
            limitations.append("No structured skill requirements extracted for this posting.")
        if unavailable_dims:
            limitations.append(f"Partial scoring: {', '.join(unavailable_dims)} unavailable.")

        req_cids = {(r.get("canonical_id") or r["skill_name"]).strip().lower() for r in reqs}
        overlap = len(cand_cids & req_cids) if (cand_cids and req_cids) else 0
        raw_overlap_pct = round((overlap / len(req_cids)) * 100) if (cand_cids and req_cids) else 0

        out.append({
            "id": j.id,
            "title": j.title,
            "company": j.company or "Unspecified Employer",
            "location": j.location or "Unspecified",
            "remote": "remote" in (j.location or "").lower() or "remote" in (j.employment_type or "").lower(),
            "source": j.source,
            "data_provenance": j.data_provenance,
            "seniority": j.seniority,
            "compatibility_score": comp_score,
            "match": comp_score if comp_score is not None else raw_overlap_pct,
            "skill_match_pct": raw_overlap_pct,
            "retrieval_score": round(rrf_scores.get(j.id, 0.0), 6),
            "partial": score_res["partial"] if score_res else True,
            "unavailable_dimensions": unavailable_dims,
            "dimensions": dims_out,
            "effective_weights": score_res["effective_weights"] if score_res else None,
            "evidence_quality": score_res["evidence_quality"] if score_res else None,
            "matched_skills": matched_skills,
            "partial_skills": partial_skills,
            "missing_skills": missing_skills,
            "skills": req_names,
            "experience_evidence": {
                "candidate_years": ctx["candidate_years"],
                "candidate_years_source": ctx["years_source"],
                "job_years_required": j.years_required,
            },
            "salary": format_job_salary(j),
            "trend": None,
            "limitations": limitations,
        })

    out.sort(key=lambda item: (item["compatibility_score"] is not None, item["compatibility_score"] or -1.0), reverse=True)
    return out


@router.get("/roles")
async def list_career_roles(
    q: Optional[str] = None,
    limit: int = 50,
    user: Optional[User] = Depends(get_optional_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """
    Returns curated and active career target roles with database counts,
    representative active job postings, and categories.
    """
    curated_templates = [
        {"title": "Data Engineer", "category": "Data & Analytics"},
        {"title": "Senior Data Engineer", "category": "Data & Analytics"},
        {"title": "Machine Learning Engineer", "category": "AI & ML"},
        {"title": "Senior ML Engineer", "category": "AI & ML"},
        {"title": "Full Stack Engineer", "category": "Engineering"},
        {"title": "Senior React Full-stack Developer", "category": "Frontend & Full Stack"},
        {"title": "Backend Engineer", "category": "Engineering"},
        {"title": "Senior Backend Engineer", "category": "Engineering"},
        {"title": "DevOps & Cloud Engineer", "category": "DevOps & Infrastructure"},
        {"title": "Cloud Solutions Architect", "category": "Cloud Architecture"},
        {"title": "AI Trainer - Video Annotation", "category": "AI Operations"},
        {"title": "Data Scientist", "category": "Data Science"},
        {"title": "Python Developer", "category": "Software Engineering"},
    ]

    roles_map: Dict[str, Dict[str, Any]] = {}
    for tmpl in curated_templates:
        roles_map[tmpl["title"]] = {
            "title": tmpl["title"],
            "category": tmpl["category"],
            "job_count": 0,
            "representative_job_id": None,
            "company": "Skillora Curated",
        }

    stmt = select(Job.title, Job.company, Job.id).where(Job.is_public == True)
    if q and q.strip():
        stmt = stmt.where(Job.title.ilike(f"%{q.strip()}%"))
    stmt = stmt.limit(150)
    rows = (await db.execute(stmt)).all()

    for row in rows:
        title = row[0]
        comp = row[1]
        jid = str(row[2])
        if title not in roles_map:
            roles_map[title] = {
                "title": title,
                "category": "Market Role",
                "job_count": 1,
                "representative_job_id": jid,
                "company": comp,
            }
        else:
            roles_map[title]["job_count"] += 1
            if not roles_map[title]["representative_job_id"]:
                roles_map[title]["representative_job_id"] = jid
                roles_map[title]["company"] = comp

    roles_list = list(roles_map.values())
    if q and q.strip():
        q_lower = q.strip().lower()
        roles_list = [r for r in roles_list if q_lower in r["title"].lower() or q_lower in r["category"].lower()]

    roles_list.sort(key=lambda r: (-r["job_count"], r["title"]))
    return {
        "count": len(roles_list),
        "roles": roles_list[:limit],
    }


@router.get("")
@router.get("/")
async def list_jobs(
    q: Optional[str] = None,
    location: Optional[str] = None,
    country: Optional[str] = None,
    employment_type: Optional[str] = None,
    remote: Optional[bool] = None,
    is_active: bool = True,
    provenance: Optional[str] = None,
    limit: int = 60,
    user: Optional[User] = Depends(get_optional_current_user),
    db: AsyncSession = Depends(get_db)
) -> List[Dict[str, Any]]:
    from app.services.job_matching import search_and_rank_jobs

    cand_skills: List[str] = []
    if user:
        stmt_cand = select(CandidateSkill.skill_name).where(
            CandidateSkill.user_id == user.id,
            CandidateSkill.tenant_id == user.tenant_id,
            CandidateSkill.review_status != "rejected",
        )
        cand_skills = [row[0] for row in (await db.execute(stmt_cand)).fetchall() if row[0]]

    return await search_and_rank_jobs(
        db,
        cand_skills=cand_skills,
        tenant_id=user.tenant_id if user else None,
        q=q,
        location=location,
        country=country,
        employment_type=employment_type,
        remote=remote,
        is_active=is_active,
        provenance=provenance,
        limit=max(1, min(100, limit)),
    )

@router.get("/{job_id}", response_model=ResponseEnvelope[JobResponse])
async def get_job(
    job_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    stmt = (
        select(Job)
        .where(Job.id == job_id, (Job.tenant_id == user.tenant_id) | (Job.is_public == True))
        .options(selectinload(Job.requirements))
    )
    res = await db.execute(stmt)
    j = res.scalar_one_or_none()
    if not j:
        raise HTTPException(status_code=404, detail="Job not found")

    resp_data = JobResponse(
        id=j.id,
        title=j.title,
        company=j.company,
        location=j.location,
        seniority=j.seniority,
        years_required=j.years_required,
        description=j.description,
        source=j.source,
        is_public=j.is_public,
        requirements=[
            JobRequirementSchema(
                skill_name=r.skill_name,
                canonical_id=r.canonical_id,
                importance=r.importance,
                expected_level=r.expected_level,
                evidence_snippet=r.evidence_snippet,
            )
            for r in j.requirements
        ],
    )
    return ResponseEnvelope(data=resp_data)


