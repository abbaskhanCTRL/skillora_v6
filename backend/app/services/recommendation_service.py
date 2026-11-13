"""Career transition intelligence & role recommendations backed by real ScoringEngine & PostgreSQL."""

from typing import Any, Dict, List, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.ml.scoring import scoring_engine
from app.ml.taxonomy import taxonomy_service
from app.models.models import Job, User
from app.services.candidate_context import load_candidate_scoring_context, summarize_dimension_gaps
from app.services.market_service import compute_skill_demand_context, format_job_salary
from app.services.profile_service import ensure_tenant_rls


CURATED_ROLE_TEMPLATES: List[Dict[str, Any]] = [
    {
        "id": "curated-role-backend-python",
        "title": "Backend API & Distributed Services Engineer",
        "track": "Backend Engineering",
        "years_required": 3.0,
        "required_skills": ["Python", "FastAPI", "PostgreSQL", "Docker", "Git", "REST API"],
        "preferred_skills": ["Redis", "Kubernetes", "CI/CD"],
    },
    {
        "id": "curated-role-ml-engineer",
        "title": "Applied Machine Learning Engineer",
        "track": "AI & Machine Learning",
        "years_required": 3.0,
        "required_skills": ["Python", "Machine Learning", "PyTorch", "SQL", "Docker"],
        "preferred_skills": ["FastAPI", "Kubernetes", "NLP", "MLOps"],
    },
    {
        "id": "curated-role-data-engineer",
        "title": "Data Platform & Analytics Engineer",
        "track": "Data Engineering",
        "years_required": 2.5,
        "required_skills": ["Python", "SQL", "PostgreSQL", "ETL", "Docker"],
        "preferred_skills": ["Spark", "Airflow", "AWS", "Kafka"],
    },
    {
        "id": "curated-role-fullstack-ts",
        "title": "Full-Stack TypeScript & Cloud Engineer",
        "track": "Full-Stack Engineering",
        "years_required": 2.5,
        "required_skills": ["TypeScript", "React", "Next.js", "PostgreSQL", "Docker"],
        "preferred_skills": ["GraphQL", "CI/CD", "Playwright"],
    },
    {
        "id": "curated-role-platform-devops",
        "title": "Cloud Platform & DevOps Engineer",
        "track": "Platform & Infrastructure",
        "years_required": 3.0,
        "required_skills": ["Linux", "Docker", "Kubernetes", "Terraform", "AWS", "CI/CD"],
        "preferred_skills": ["Python", "Prometheus", "Security"],
    },
    {
        "id": "curated-role-ai-systems",
        "title": "AI Platform & LLM Systems Architect",
        "track": "AI Infrastructure",
        "years_required": 4.0,
        "required_skills": ["Python", "FastAPI", "Machine Learning", "Docker", "PostgreSQL"],
        "preferred_skills": ["Kubernetes", "Redis", "PyTorch", "System Design"],
    },
]


def _normalize_req_list(names: List[str], importance: str) -> List[Dict[str, Any]]:
    reqs: List[Dict[str, Any]] = []
    for raw in names:
        norm = taxonomy_service.normalize_skill(raw)
        cid = norm[0] if norm else raw.strip().lower()
        display = norm[1] if norm else raw.strip()
        reqs.append(
            {
                "skill_name": display,
                "canonical_id": cid,
                "importance": importance,
                "expected_level": 0.75 if importance == "required" else 0.55,
                "evidence_snippet": f"Role template requirement: {display}",
            }
        )
    return reqs


async def build_role_recommendations(
    db: AsyncSession,
    user: User,
    limit: int = 8,
) -> Dict[str, Any]:
    """
    Evaluate real DB jobs + curated canonical role templates using the deterministic 5-D ScoringEngine.
    Never returns hardcoded scores or fabricated salary/demand numbers.
    """
    await ensure_tenant_rls(db, user.tenant_id)
    ctx = await load_candidate_scoring_context(db, user)
    cand_skills = ctx["candidate_skills"]
    profile = ctx["profile"]
    target_role = profile.target_role if profile else None

    if not cand_skills:
        return {
            "status": "insufficient_evidence",
            "candidate_has_evidence": False,
            "target_role": target_role,
            "message": "Upload a resume or add confirmed skills in your profile to compute real role compatibility and career transition paths.",
            "recommendations": [],
        }

    cand_cids = {s["canonical_id"] for s in cand_skills if s.get("canonical_id")}

    stmt_jobs = (
        select(Job)
        .where((Job.tenant_id == user.tenant_id) | (Job.is_public.is_(True) & Job.tenant_id.is_(None)))
        .options(selectinload(Job.requirements))
        .order_by(Job.created_at.desc())
        .limit(12)
    )
    db_jobs = list((await db.execute(stmt_jobs)).scalars().all())

    candidates_to_eval: List[Dict[str, Any]] = []
    seen_titles: set[str] = set()

    for j in db_jobs:
        t_clean = (j.title or "").strip()
        if not t_clean:
            continue
        t_key = t_clean.lower()
        if t_key in seen_titles:
            continue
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
        if not reqs:
            continue
        seen_titles.add(t_key)
        candidates_to_eval.append(
            {
                "id": j.id,
                "job_id": j.id,
                "title": t_clean,
                "company": j.company or "Job Posting",
                "location": j.location or "Unspecified",
                "remote": "remote" in (j.location or "").lower() or "remote" in (j.employment_type or "").lower(),
                "source": j.source or "ingested_job",
                "data_provenance": j.data_provenance or "ingested_job",
                "years_required": j.years_required,
                "salary": format_job_salary(j),
                "requirements": reqs,
            }
        )

    for tpl in CURATED_ROLE_TEMPLATES:
        t_key = tpl["title"].strip().lower()
        if t_key in seen_titles:
            continue
        seen_titles.add(t_key)
        reqs = _normalize_req_list(tpl["required_skills"], "required") + _normalize_req_list(
            tpl["preferred_skills"], "preferred"
        )
        candidates_to_eval.append(
            {
                "id": tpl["id"],
                "job_id": None,
                "title": tpl["title"],
                "company": tpl["track"],
                "location": "Curated Career Path Template",
                "remote": False,
                "source": "curated_role_template",
                "data_provenance": "curated_role_definition",
                "years_required": tpl["years_required"],
                "salary": None,
                "requirements": reqs,
            }
        )

    market_cache: Dict[str, Dict[str, Any]] = {}
    scored_items: List[Dict[str, Any]] = []

    for cand_role in candidates_to_eval:
        role_key = cand_role["title"].lower()
        if role_key not in market_cache:
            market_cache[role_key] = await compute_skill_demand_context(db, role_query=cand_role["title"])
        market_data = market_cache[role_key]

        score_res = scoring_engine.compute_scores(
            candidate_skills=cand_skills,
            job_requirements=cand_role["requirements"],
            proficiencies=ctx["proficiencies"],
            candidate_years=ctx["candidate_years"],
            job_years_required=cand_role["years_required"],
            market_data=market_data,
            extraction_quality=ctx["extraction_quality"],
        )
        comp = round(score_res["readiness_raw"], 1) if score_res.get("readiness_raw") is not None else None
        if comp is None:
            continue

        matched, partial, missing = summarize_dimension_gaps(score_res)

        prereq_bridge: List[Dict[str, Any]] = []
        for m_skill in missing[:5]:
            prereqs = taxonomy_service.get_prerequisites(m_skill)
            unmet_prereqs = [
                p for p in prereqs
                if (taxonomy_service.normalize_skill(p) or (p.lower(),))[0] not in cand_cids
            ]
            prereq_bridge.append(
                {
                    "target_skill": m_skill,
                    "prerequisites": prereqs,
                    "unmet_prerequisites": unmet_prereqs,
                }
            )

        if comp >= 70.0:
            category = "close_match"
            category_label = "Close Match"
        elif comp >= 45.0:
            category = "adjacent_transition"
            category_label = "Adjacent Transition"
        else:
            category = "stretch_transition"
            category_label = "Stretch Transition"

        matches_target = bool(target_role and target_role.lower() in cand_role["title"].lower())
        transfer_preview = ", ".join(matched[:4]) if matched else "limited direct canonical overlap"
        gap_preview = ", ".join(missing[:3]) if missing else "no critical gaps detected"
        rationale = (
            f"5-D compatibility {comp}/100 ({category_label}). "
            f"Transferable evidence: {transfer_preview}. "
            f"Primary gaps to close: {gap_preview}."
        )

        scored_items.append(
            {
                "id": cand_role["id"],
                "job_id": cand_role["job_id"],
                "title": cand_role["title"],
                "company": cand_role["company"],
                "location": cand_role["location"],
                "remote": cand_role["remote"],
                "source": cand_role["source"],
                "data_provenance": cand_role["data_provenance"],
                "transition_category": category,
                "transition_label": category_label,
                "matches_target_role": matches_target,
                "match": comp,
                "match_score": comp,
                "compatibility": comp,
                "partial": score_res["partial"],
                "dimensions": {
                    "skill_coverage": score_res["skill_coverage"]["value"],
                    "critical_coverage": score_res["critical_coverage"]["value"],
                    "semantic_alignment": score_res["semantic_alignment"]["value"],
                    "experience": score_res["experience"]["value"],
                    "market": score_res["market"]["value"],
                },
                "transferable_skills": matched,
                "partial_skills": partial,
                "missing_skills": missing,
                "prerequisite_bridge": prereq_bridge,
                "rationale": rationale,
                "skills": [r["skill_name"] for r in cand_role["requirements"]],
                "salary": cand_role["salary"],
                "salary_band": cand_role["salary"],
                "trend": None,
                "demand_trend": None,
            }
        )

    scored_items.sort(
        key=lambda x: (1 if x["matches_target_role"] else 0, x["compatibility"] or 0.0),
        reverse=True,
    )

    return {
        "status": "computed",
        "candidate_has_evidence": True,
        "target_role": target_role,
        "recommendations": scored_items[:limit],
    }

