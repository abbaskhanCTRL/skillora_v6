"""Curated gap-driven project recommendations and persistent portfolio evidence tracking."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.ml.taxonomy import taxonomy_service
from app.models.models import Analysis, AuditLog, CandidateProjectProgress, User
from app.services.profile_service import ensure_tenant_rls


PROJECT_CATALOGUE: List[Dict[str, Any]] = [
    {
        "project_id": "proj-fastapi-postgres-rbac",
        "title": "Tenant-Isolated Async REST Service with FastAPI & PostgreSQL RLS",
        "difficulty": "Intermediate",
        "estimated_hours": 14,
        "skills": ["Python", "FastAPI", "PostgreSQL", "SQL", "Docker"],
        "prerequisites": ["Python", "SQL"],
        "summary": "Build a multi-tenant REST API enforcing PostgreSQL Row-Level Security, Alembic migrations, and containerized integration tests.",
        "deliverables": [
            "Async FastAPI router + Pydantic v2 schemas",
            "Reversible Alembic migration enabling FORCE ROW LEVEL SECURITY",
            "Pytest suite verifying cross-tenant read/write rejection",
        ],
        "rubric": [
            "Every tenant-owned query sets transaction-local tenant context",
            "Schema migration supports clean upgrade and downgrade",
            "Automated test suite verifies unauthorized isolation",
        ],
    },
    {
        "project_id": "proj-k8s-observability-deploy",
        "title": "Zero-Downtime Containerized Deployment Pipeline on Kubernetes",
        "difficulty": "Advanced",
        "estimated_hours": 16,
        "skills": ["Docker", "Kubernetes", "CI/CD", "Linux", "Terraform"],
        "prerequisites": ["Docker", "Linux"],
        "summary": "Package a multi-service web backend with health probes, non-root containers, GitHub Actions CI, and rolling deployment manifests.",
        "deliverables": [
            "Multi-stage non-root Dockerfile",
            "Kubernetes Deployment, Service, HPA, and liveness/readiness probes",
            "Automated CI workflow building and scanning images",
        ],
        "rubric": [
            "Container runs as non-root user with pinned base digest/tag",
            "Readiness probes prevent traffic during startup warmup",
            "Infrastructure configs are reproducible without hardcoded secrets",
        ],
    },
    {
        "project_id": "proj-hybrid-rag-eval",
        "title": "Deterministic Hybrid Search & Evaluation Benchmark",
        "difficulty": "Intermediate",
        "estimated_hours": 12,
        "skills": ["Python", "Machine Learning", "PyTorch", "NLP", "PostgreSQL"],
        "prerequisites": ["Python"],
        "summary": "Implement BM25 + dense vector Reciprocal Rank Fusion over domain documents and evaluate Recall@K on labelled queries.",
        "deliverables": [
            "Hybrid RRF ranker combining lexical and MiniLM cosine signals",
            "Golden evaluation benchmark script reporting MRR and Recall@5",
            "Reproducible error analysis notebook/report",
        ],
        "rubric": [
            "Evaluation harness separates train/curated fixtures from live traffic",
            "Hybrid ranking demonstrably beats single-signal baselines on benchmark",
            "Latency and model provenance metrics are logged clearly",
        ],
    },
    {
        "project_id": "proj-nextjs-playwright-a11y",
        "title": "Accessible Full-Stack Analytics Dashboard with TypeScript & Playwright",
        "difficulty": "Intermediate",
        "estimated_hours": 14,
        "skills": ["TypeScript", "React", "Next.js", "Playwright", "GraphQL"],
        "prerequisites": ["TypeScript", "React"],
        "summary": "Develop a typed App Router dashboard featuring optimistic updates, keyboard navigation, and end-to-end Playwright regression specs.",
        "deliverables": [
            "Strict TypeScript component library with zero `any` suppressions",
            "Server-integrated state mutations with error recovery banners",
            "End-to-end Playwright suite covering authenticated journeys",
        ],
        "rubric": [
            "All interactive forms provide loading, empty, and error states",
            "Playwright suite runs deterministically in headless CI",
            "Production Next.js build succeeds cleanly",
        ],
    },
    {
        "project_id": "proj-data-etl-airflow",
        "title": "Incremental Warehouse ETL Pipeline with Data Quality Gates",
        "difficulty": "Intermediate",
        "estimated_hours": 15,
        "skills": ["Python", "SQL", "PostgreSQL", "ETL", "Airflow", "Docker"],
        "prerequisites": ["Python", "SQL"],
        "summary": "Design idempotent batch ingestion DAGs with schema contract validation, dead-letter quarantine, and lineage logging.",
        "deliverables": [
            "Idempotent Airflow DAG with parameterized backfill dates",
            "SQL data quality assertions (nullability, uniqueness, freshness)",
            "Quarantine table for malformed upstream records",
        ],
        "rubric": [
            "Re-running any date partition produces identical target counts",
            "Failed quality gates halt downstream warehouse publication",
            "Transformations avoid full-table scans where incremental keys exist",
        ],
    },
    {
        "project_id": "proj-redis-rate-limiter",
        "title": "Distributed Token-Bucket Rate Limiter & Cache Coherency Layer",
        "difficulty": "Intermediate",
        "estimated_hours": 10,
        "skills": ["Python", "Redis", "FastAPI", "System Design", "Docker"],
        "prerequisites": ["Python"],
        "summary": "Implement atomic Lua/Redis token-bucket rate limiting middleware and cache invalidation strategies under concurrency load.",
        "deliverables": [
            "Atomic Redis rate-limiting middleware with Retry-After headers",
            "Load test script verifying quota enforcement under concurrency",
            "Graceful fallback when Redis is temporarily unreachable",
        ],
        "rubric": [
            "No race conditions under parallel burst requests",
            "Middleware exposes structured rate headers cleanly",
            "Failure mode behavior is explicitly tested and documented",
        ],
    },
]

VALID_PROJECT_STATUSES = {"saved", "in_progress", "completed"}
EVIDENCE_DISCLAIMER = (
    "Project submissions record portfolio evidence (project_evidence) only; they are NOT "
    "verified skill proficiency scores or external certifications."
)


def _canon_project_skills(skill_names: List[str]) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    for raw in skill_names:
        norm = taxonomy_service.normalize_skill(raw)
        out.append(
            {
                "skill_name": norm[1] if norm else raw,
                "canonical_skill_id": norm[0] if norm else raw.strip().lower(),
            }
        )
    return out


def get_catalogue_map() -> Dict[str, Dict[str, Any]]:
    return {p["project_id"]: p for p in PROJECT_CATALOGUE}


async def get_project_recommendations(
    db: AsyncSession,
    user: User,
    analysis_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Recommend gap-aligned portfolio projects merged with candidate's persisted progress."""
    await ensure_tenant_rls(db, user.tenant_id)

    stmt_a = (
        select(Analysis)
        .where(Analysis.user_id == user.id, Analysis.tenant_id == user.tenant_id)
        .options(selectinload(Analysis.gaps))
    )
    if analysis_id:
        stmt_a = stmt_a.where(Analysis.id == analysis_id)
    else:
        stmt_a = stmt_a.order_by(Analysis.created_at.desc()).limit(1)
    analysis = (await db.execute(stmt_a)).scalars().first()

    gap_cids: set[str] = set()
    gap_prio_by_cid: Dict[str, float] = {}
    if analysis:
        for g in analysis.gaps or []:
            if str(g.status or "").upper() in ("CRITICAL", "MISSING", "PARTIAL"):
                norm = taxonomy_service.normalize_skill(g.skill_name)
                cid = norm[0] if norm else g.skill_name.strip().lower()
                gap_cids.add(cid)
                gap_prio_by_cid[cid] = max(gap_prio_by_cid.get(cid, 0.0), float(g.priority or 0.5))

    stmt_prog = select(CandidateProjectProgress).where(
        CandidateProjectProgress.tenant_id == user.tenant_id,
        CandidateProjectProgress.user_id == user.id,
    )
    prog_rows = {row.project_id: row for row in (await db.execute(stmt_prog)).scalars().all()}

    items: List[Dict[str, Any]] = []
    for proj in PROJECT_CATALOGUE:
        canon_skills = _canon_project_skills(proj["skills"])
        proj_cids = {s["canonical_skill_id"] for s in canon_skills}
        addressed = [s["skill_name"] for s in canon_skills if s["canonical_skill_id"] in gap_cids]
        relevance = sum(gap_prio_by_cid.get(s["canonical_skill_id"], 0.0) for s in canon_skills if s["canonical_skill_id"] in gap_cids)
        if gap_cids:
            relevance_pct = round(min(100.0, (len(addressed) / max(1, min(len(proj_cids), len(gap_cids)))) * 100.0), 1)
        else:
            relevance_pct = None

        prog = prog_rows.get(proj["project_id"])
        items.append(
            {
                "project_id": proj["project_id"],
                "title": proj["title"],
                "difficulty": proj["difficulty"],
                "estimated_hours": proj["estimated_hours"],
                "summary": proj["summary"],
                "skills": [s["skill_name"] for s in canon_skills],
                "canonical_skills": canon_skills,
                "prerequisites": proj["prerequisites"],
                "deliverables": proj["deliverables"],
                "rubric": proj["rubric"],
                "gap_skills_addressed": addressed,
                "gap_relevance_score": relevance_pct,
                "priority_rank": round(relevance, 3),
                "progress_status": prog.status if prog else "not_started",
                "evidence_text": prog.evidence_text if prog else None,
                "evidence_url": prog.evidence_url if prog else None,
                "notes": prog.notes if prog else None,
                "started_at": prog.started_at.isoformat() if (prog and prog.started_at) else None,
                "completed_at": prog.completed_at.isoformat() if (prog and prog.completed_at) else None,
                "evidence_category": "project_evidence",
                "evidence_disclaimer": EVIDENCE_DISCLAIMER,
            }
        )

    items.sort(
        key=lambda x: (
            1 if x["progress_status"] == "in_progress" else 0,
            len(x["gap_skills_addressed"]),
            x["priority_rank"],
        ),
        reverse=True,
    )

    return {
        "analysis_id": analysis.id if analysis else None,
        "has_gap_context": bool(gap_cids),
        "evidence_disclaimer": EVIDENCE_DISCLAIMER,
        "projects": items,
    }


async def upsert_project_progress(
    db: AsyncSession,
    user: User,
    project_id: str,
    status_val: str,
    analysis_id: Optional[str] = None,
    evidence_text: Optional[str] = None,
    evidence_url: Optional[str] = None,
    notes: Optional[str] = None,
) -> Dict[str, Any]:
    catalogue = get_catalogue_map()
    if project_id not in catalogue:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found in catalogue")

    st_clean = status_val.strip().lower()
    if st_clean not in VALID_PROJECT_STATUSES:
        raise HTTPException(status_code=422, detail=f"Invalid project status '{status_val}'")

    await ensure_tenant_rls(db, user.tenant_id)
    stmt = select(CandidateProjectProgress).where(
        CandidateProjectProgress.tenant_id == user.tenant_id,
        CandidateProjectProgress.user_id == user.id,
        CandidateProjectProgress.project_id == project_id,
    )
    row = (await db.execute(stmt)).scalar_one_or_none()
    now = datetime.now(timezone.utc)
    proj = catalogue[project_id]
    canon_skills = _canon_project_skills(proj["skills"])

    if row is None:
        row = CandidateProjectProgress(
            tenant_id=user.tenant_id,
            user_id=user.id,
            project_id=project_id,
            analysis_id=analysis_id,
            status=st_clean,
            target_skills=[s["canonical_skill_id"] for s in canon_skills],
            evidence_text=evidence_text.strip() if evidence_text else None,
            evidence_url=evidence_url.strip() if evidence_url else None,
            notes=notes.strip() if notes else None,
            started_at=now if st_clean in ("in_progress", "completed") else None,
            completed_at=now if st_clean == "completed" else None,
        )
        db.add(row)
    else:
        row.status = st_clean
        if analysis_id:
            row.analysis_id = analysis_id
        if evidence_text is not None:
            row.evidence_text = evidence_text.strip() or None
        if evidence_url is not None:
            row.evidence_url = evidence_url.strip() or None
        if notes is not None:
            row.notes = notes.strip() or None
        if st_clean in ("in_progress", "completed") and row.started_at is None:
            row.started_at = now
        if st_clean == "completed":
            row.completed_at = now
        elif st_clean != "completed":
            row.completed_at = None
        row.updated_at = now

    await db.flush()
    db.add(
        AuditLog(
            tenant_id=user.tenant_id,
            user_id=user.id,
            action=f"PROJECT_{st_clean.upper()}",
            resource_type="candidate_project",
            resource_id=row.id,
        )
    )
    await ensure_tenant_rls(db, user.tenant_id)
    if st_clean == "completed":
        from app.services.longitudinal_service import record_skill_history_event
        from app.services.notification_service import create_notification

        for sk in canon_skills:
            await record_skill_history_event(
                db,
                tenant_id=user.tenant_id,
                user_id=user.id,
                skill_name=sk["skill_name"],
                canonical_skill_id=sk["canonical_skill_id"],
                event_type="project_demonstrated",
                source_type="project",
                source_id=row.id,
                details={"project_id": project_id, "evidence_url": row.evidence_url},
            )

        await create_notification(
            db,
            user_id=user.id,
            tenant_id=user.tenant_id,
            notification_type="project_milestone",
            title="Portfolio Project Completed",
            message=f"Marked '{proj['title']}' as completed.",
            resource_type="candidate_project",
            resource_id=row.id,
            dedup_key=f"project:{row.id}:completed",
            metadata={"href": "/projects"},
        )
    await db.commit()

    return {
        "id": row.id,
        "project_id": row.project_id,
        "title": proj["title"],
        "progress_status": row.status,
        "target_skills": row.target_skills,
        "evidence_text": row.evidence_text,
        "evidence_url": row.evidence_url,
        "notes": row.notes,
        "started_at": row.started_at.isoformat() if row.started_at else None,
        "completed_at": row.completed_at.isoformat() if row.completed_at else None,
        "evidence_category": "project_evidence",
        "evidence_disclaimer": EVIDENCE_DISCLAIMER,
    }

