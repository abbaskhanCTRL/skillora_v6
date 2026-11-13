"""Personalized Career Strategy Engine (Task C): multi-stage career pathways, comparison, persistence & milestones."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.ml.scoring import scoring_engine
from app.ml.taxonomy import taxonomy_service
from app.models.models import (
    AuditLog,
    CareerMilestone,
    CareerPlan,
    Job,
    User,
)
from app.services.candidate_context import load_candidate_scoring_context
from app.services.market_service import compute_skill_demand_context
from app.services.profile_service import ensure_tenant_rls
from app.services.recommendation_service import CURATED_ROLE_TEMPLATES, _normalize_req_list


_PATHWAY_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "pathway_id": "backend_systems_architect",
        "title": "Backend API -> Distributed Systems -> Principal Backend Architect",
        "stages": [
            {"stage": 1, "role_title": "Backend API & Distributed Services Engineer", "focus": "Core Python/SQL & API reliability"},
            {"stage": 2, "role_title": "Cloud Platform & DevOps Engineer", "focus": "Containers, CI/CD, & observability"},
            {"stage": 3, "role_title": "AI Platform & LLM Systems Architect", "focus": "High-scale inference & distributed state"},
        ],
        "target_template_id": "curated-role-ai-systems",
        "adjacent_template_id": "curated-role-backend-python",
        "keywords": ("backend", "api", "python", "sql", "postgresql", "fastapi", "distributed"),
    },
    {
        "pathway_id": "applied_ml_engineer",
        "title": "Python Data Builder -> Applied ML Engineer -> AI Systems Lead",
        "stages": [
            {"stage": 1, "role_title": "Data Platform & Analytics Engineer", "focus": "Data pipelines, SQL & reproducibility"},
            {"stage": 2, "role_title": "Applied Machine Learning Engineer", "focus": "Training, evaluation & deployment"},
            {"stage": 3, "role_title": "AI Platform & LLM Systems Architect", "focus": "Production ML systems & safety"},
        ],
        "target_template_id": "curated-role-ml-engineer",
        "adjacent_template_id": "curated-role-data-engineer",
        "keywords": ("machine learning", "ml", "ai", "pytorch", "nlp", "data", "scikit-learn"),
    },
    {
        "pathway_id": "fullstack_cloud_builder",
        "title": "Frontend TypeScript -> Full-Stack Cloud -> Product Platform Lead",
        "stages": [
            {"stage": 1, "role_title": "Full-Stack TypeScript & Cloud Engineer", "focus": "React/Next.js + Postgres APIs"},
            {"stage": 2, "role_title": "Backend API & Distributed Services Engineer", "focus": "Service reliability & storage"},
            {"stage": 3, "role_title": "Cloud Platform & DevOps Engineer", "focus": "IaC, Kubernetes & delivery"},
        ],
        "target_template_id": "curated-role-fullstack-ts",
        "adjacent_template_id": "curated-role-backend-python",
        "keywords": ("react", "typescript", "next.js", "frontend", "fullstack", "ui"),
    },
    {
        "pathway_id": "cloud_platform_sre",
        "title": "Containerized App Developer -> Cloud Platform & DevOps Engineer",
        "stages": [
            {"stage": 1, "role_title": "Backend API & Distributed Services Engineer", "focus": "Linux, Git & Docker basics"},
            {"stage": 2, "role_title": "Cloud Platform & DevOps Engineer", "focus": "Kubernetes, Terraform & cloud ops"},
        ],
        "target_template_id": "curated-role-platform-devops",
        "adjacent_template_id": "curated-role-backend-python",
        "keywords": ("docker", "kubernetes", "terraform", "aws", "linux", "devops", "cloud"),
    },
]

_TEMPLATE_BY_ID = {t["id"]: t for t in CURATED_ROLE_TEMPLATES}


async def generate_career_pathways(
    db: AsyncSession,
    user: User,
) -> Dict[str, Any]:
    """Generate personalized multi-stage career pathways grounded in candidate evidence and DB job records."""
    await ensure_tenant_rls(db, user.tenant_id)
    ctx = await load_candidate_scoring_context(db, user)
    profile = ctx["profile"]
    cand_skills = ctx["candidate_skills"]
    cand_cids: Set[str] = {str(cs.get("canonical_id") or "").lower() for cs in cand_skills if cs.get("canonical_id")}

    if not cand_skills:
        return {
            "status": "insufficient_profile_data",
            "pathways": [],
            "comparison_matrix": [],
            "message": "Add a resume or confirm at least one skill before generating personalized career pathways.",
            "disclaimer": "Career pathways require candidate evidence and do not predict or guarantee employment.",
        }

    interests = [str(i).lower() for i in ((profile.career_interests if profile else None) or [])]
    target_role_pref = str((profile.target_role if profile else None) or "").lower()
    cand_years = ctx["candidate_years"]

    public_jobs = (
        await db.execute(
            select(Job)
            .where(Job.is_active == True, Job.is_public == True, Job.tenant_id.is_(None))
            .order_by(Job.posted_at.desc().nullslast())
            .limit(80)
        )
    ).scalars().all()

    pathways: List[Dict[str, Any]] = []
    for pdef in _PATHWAY_DEFINITIONS:
        tmpl = _TEMPLATE_BY_ID.get(pdef["target_template_id"]) or CURATED_ROLE_TEMPLATES[0]
        reqs = _normalize_req_list(tmpl["required_skills"], "required") + _normalize_req_list(
            tmpl["preferred_skills"], "preferred"
        )
        market_ctx = await compute_skill_demand_context(db, role_query=tmpl["title"])
        scores = scoring_engine.compute_scores(
            candidate_skills=cand_skills,
            job_requirements=reqs,
            proficiencies=ctx["proficiencies"],
            candidate_years=cand_years,
            job_years_required=tmpl["years_required"],
            market_data=market_ctx,
            extraction_quality=ctx.get("extraction_quality", 0.85),
        )
        transferable: List[str] = []
        additional: List[str] = []
        prereqs: List[str] = []
        seen_prereq: Set[str] = set()
        for g in scores.get("gaps", []):
            if float(g.get("c_i") or 0.0) >= 0.85:
                transferable.append(g["skill_name"])
            else:
                additional.append(g["skill_name"])
                meta = taxonomy_service.get_skill(str(g.get("canonical_id") or g["skill_name"]).lower()) or {}
                for pr in meta.get("prerequisites") or []:
                    pr_str = str(pr)
                    if pr_str.lower() not in cand_cids and pr_str not in seen_prereq:
                        seen_prereq.add(pr_str)
                        prereqs.append(pr_str)

        # Match actual DB job examples using title tokens
        kw_tokens = set(pdef["keywords"])
        job_examples = [
            {
                "job_id": j.id,
                "title": j.title,
                "company": j.company,
                "location": j.location,
                "provenance": j.data_provenance,
            }
            for j in public_jobs
            if any(tok in (j.title or "").lower() for tok in kw_tokens)
        ][:4]

        pref_hits = sum(1 for kw in kw_tokens if (target_role_pref and kw in target_role_pref) or any(kw in it for it in interests))
        overlap_pct = round(100.0 * len(transferable) / max(1, len(reqs)), 1)
        readiness = scores.get("readiness_raw")
        effort_hours = len(additional) * 12 + len(prereqs) * 8

        pathways.append({
            "pathway_id": pdef["pathway_id"],
            "title": pdef["title"],
            "target_role": tmpl["title"],
            "stages": pdef["stages"],
            "transferable_skills": transferable,
            "required_additional_skills": additional,
            "prerequisites": prereqs,
            "suggested_assessments": [
                {
                    "skill_name": sk,
                    "canonical_id": (taxonomy_service.normalize_skill(sk) or (sk.lower(), sk))[0],
                }
                for sk in additional[:3]
            ],
            "actual_job_examples": job_examples,
            "data_coverage": {
                "matching_job_count": len(job_examples),
                "market_status": market_ctx.get("data_status", "unavailable"),
                "scoring_version": scores.get("scoring_version", "1.0"),
            },
            "uncertainty": (
                "Generated from canonical taxonomy prerequisites and observed job records; "
                "salary growth and hiring outcomes are excluded as unsupported."
            ),
            "comparison_metrics": {
                "skill_overlap_pct": overlap_pct,
                "remaining_skill_gaps": len(additional),
                "prerequisite_complexity": len(prereqs),
                "matching_job_count": len(job_examples),
                "estimated_guided_hours": effort_hours,
                "advisory_compatibility": readiness,
                "preference_match_score": pref_hits,
            },
            "explanation": (
                f"Selected from {len(transferable)} transferable skills ({overlap_pct}% template overlap)"
                + (f" aligned with your stated preference signal ({pref_hits} keyword match(es))." if pref_hits else ".")
            ),
            "_sort_key": (pref_hits, overlap_pct, readiness or 0.0),
        })

    pathways.sort(key=lambda x: x["_sort_key"], reverse=True)
    for p in pathways:
        p.pop("_sort_key", None)

    comparison_matrix = [
        {
            "pathway_id": p["pathway_id"],
            "target_role": p["target_role"],
            **p["comparison_metrics"],
        }
        for p in pathways
    ]

    return {
        "status": "ready",
        "pathways": pathways,
        "comparison_matrix": comparison_matrix,
        "disclaimer": (
            "Pathways are structured career development suggestions derived from your evidence, "
            "the skill taxonomy, and available job data. They do not guarantee hiring or salary outcomes."
        ),
    }


def _serialize_milestone(m: CareerMilestone) -> Dict[str, Any]:
    return {
        "id": m.id,
        "plan_id": m.plan_id,
        "title": m.title,
        "milestone_type": m.milestone_type,
        "target_skill": m.target_skill,
        "linked_record_type": m.linked_record_type,
        "linked_record_id": m.linked_record_id,
        "status": m.status,
        "due_date": m.due_date,
        "completed_at": m.completed_at.isoformat() if m.completed_at else None,
        "notes": m.notes,
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }


def _serialize_plan(p: CareerPlan) -> Dict[str, Any]:
    return {
        "id": p.id,
        "title": p.title,
        "pathway_id": p.pathway_id,
        "target_role": p.target_role,
        "stages": p.stages or [],
        "assumptions": p.assumptions or [],
        "version": p.version,
        "revision_history": p.revision_history or [],
        "status": p.status,
        "milestones": [_serialize_milestone(m) for m in (p.milestones or [])],
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }


async def save_career_plan(
    db: AsyncSession,
    user: User,
    *,
    title: str,
    pathway_id: str,
    target_role: str,
    stages: List[Dict[str, Any]],
    assumptions: Optional[List[str]] = None,
    initial_milestones: Optional[List[Dict[str, Any]]] = None,
    existing_plan_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Create a new versioned career plan or append a revision snapshot without overwriting history."""
    await ensure_tenant_rls(db, user.tenant_id)
    now = datetime.now(timezone.utc)
    if existing_plan_id:
        plan = (
            await db.execute(
                select(CareerPlan)
                .where(
                    CareerPlan.id == existing_plan_id,
                    CareerPlan.tenant_id == user.tenant_id,
                    CareerPlan.user_id == user.id,
                )
                .options(selectinload(CareerPlan.milestones))
            )
        ).scalar_one_or_none()
        if not plan:
            raise ValueError("Career plan not found")
        hist = list(plan.revision_history or [])
        hist.append({
            "version": plan.version,
            "pathway_id": plan.pathway_id,
            "target_role": plan.target_role,
            "stages": plan.stages,
            "archived_at": now.isoformat(),
        })
        plan.version = int(plan.version or 1) + 1
        plan.revision_history = hist[-15:]
        plan.title = title.strip() or plan.title
        plan.pathway_id = pathway_id
        plan.target_role = target_role
        plan.stages = stages
        plan.assumptions = assumptions or plan.assumptions
        plan.updated_at = now
    else:
        plan = CareerPlan(
            tenant_id=user.tenant_id,
            user_id=user.id,
            title=title.strip() or target_role,
            pathway_id=pathway_id,
            target_role=target_role,
            stages=stages,
            assumptions=assumptions or [],
            version=1,
            revision_history=[],
            status="active",
        )
        db.add(plan)
        await db.flush()
        for ms in (initial_milestones or [])[:20]:
            db.add(
                CareerMilestone(
                    tenant_id=user.tenant_id,
                    user_id=user.id,
                    plan_id=plan.id,
                    title=str(ms.get("title") or "Career Milestone"),
                    milestone_type=str(ms.get("milestone_type") or "learning_module"),
                    target_skill=ms.get("target_skill"),
                    linked_record_type=ms.get("linked_record_type"),
                    linked_record_id=ms.get("linked_record_id"),
                    status="pending",
                    due_date=ms.get("due_date"),
                    notes=ms.get("notes"),
                )
            )

    db.add(
        AuditLog(
            tenant_id=user.tenant_id,
            user_id=user.id,
            action="CAREER_PLAN_SAVED",
            resource_type="career_plan",
            resource_id=plan.id,
        )
    )
    await db.commit()
    await ensure_tenant_rls(db, user.tenant_id)
    reloaded = (
        await db.execute(
            select(CareerPlan).where(CareerPlan.id == plan.id).options(selectinload(CareerPlan.milestones))
        )
    ).scalar_one()
    return _serialize_plan(reloaded)


async def list_career_plans(db: AsyncSession, user: User) -> List[Dict[str, Any]]:
    await ensure_tenant_rls(db, user.tenant_id)
    rows = (
        await db.execute(
            select(CareerPlan)
            .where(CareerPlan.tenant_id == user.tenant_id, CareerPlan.user_id == user.id)
            .options(selectinload(CareerPlan.milestones))
            .order_by(CareerPlan.updated_at.desc())
            .limit(20)
        )
    ).scalars().all()
    return [_serialize_plan(p) for p in rows]


async def create_or_update_milestone(
    db: AsyncSession,
    user: User,
    *,
    plan_id: Optional[str] = None,
    milestone_id: Optional[str] = None,
    title: Optional[str] = None,
    milestone_type: str = "learning_module",
    target_skill: Optional[str] = None,
    linked_record_type: Optional[str] = None,
    linked_record_id: Optional[str] = None,
    status_val: Optional[str] = None,
    due_date: Optional[str] = None,
    notes: Optional[str] = None,
) -> Dict[str, Any]:
    await ensure_tenant_rls(db, user.tenant_id)
    now = datetime.now(timezone.utc)
    if milestone_id:
        ms = (
            await db.execute(
                select(CareerMilestone).where(
                    CareerMilestone.id == milestone_id,
                    CareerMilestone.tenant_id == user.tenant_id,
                    CareerMilestone.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
        if not ms:
            raise ValueError("Career milestone not found")
        if title:
            ms.title = title.strip()
        if status_val:
            ms.status = status_val
            if status_val == "completed" and ms.completed_at is None:
                ms.completed_at = now
        if due_date is not None:
            ms.due_date = due_date
        if notes is not None:
            ms.notes = notes
        ms.updated_at = now
    else:
        if not plan_id:
            raise ValueError("plan_id required to create milestone")
        plan = (
            await db.execute(
                select(CareerPlan).where(
                    CareerPlan.id == plan_id,
                    CareerPlan.tenant_id == user.tenant_id,
                    CareerPlan.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
        if not plan:
            raise ValueError("Career plan not found")
        ms = CareerMilestone(
            tenant_id=user.tenant_id,
            user_id=user.id,
            plan_id=plan.id,
            title=(title or "Career Milestone").strip(),
            milestone_type=milestone_type,
            target_skill=target_skill,
            linked_record_type=linked_record_type,
            linked_record_id=linked_record_id,
            status=status_val or "pending",
            due_date=due_date,
            notes=notes,
        )
        db.add(ms)
    await db.flush()
    out = _serialize_milestone(ms)
    await db.commit()
    return out

