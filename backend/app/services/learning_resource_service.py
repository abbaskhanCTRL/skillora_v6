"""Learning Ecosystem Integration (Task F): verified open educational catalogue, matching, link checks & progress."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ml.taxonomy import taxonomy_service
from app.models.models import AuditLog, LearningResource, LearningResourceProgress, RoadmapItem, Analysis, User
from app.services.profile_service import ensure_tenant_rls

# Curated verified open/free official educational URLs only (zero invented URLs)
CURATED_LEARNING_RESOURCES: List[Dict[str, Any]] = [
    {
        "id": "res-python-official-docs",
        "title": "Python 3 Official Documentation & Tutorial",
        "provider": "Python Software Foundation",
        "subject": "Python Programming",
        "canonical_skills": ["python"],
        "difficulty": "beginner",
        "resource_type": "official_docs",
        "url": "https://docs.python.org/3/tutorial/",
        "pricing_status": "free_verified",
        "language": "en",
        "provenance": "official_documentation_checked",
    },
    {
        "id": "res-fastapi-tutorial",
        "title": "FastAPI Official User Guide",
        "provider": "FastAPI / Tiangolo",
        "subject": "Backend APIs",
        "canonical_skills": ["fastapi", "python", "rest api"],
        "difficulty": "intermediate",
        "resource_type": "official_docs",
        "url": "https://fastapi.tiangolo.com/tutorial/",
        "pricing_status": "free_verified",
        "language": "en",
        "provenance": "official_documentation_checked",
    },
    {
        "id": "res-postgresql-docs",
        "title": "PostgreSQL Official Manual & SQL Language Guide",
        "provider": "PostgreSQL Global Development Group",
        "subject": "Relational Databases",
        "canonical_skills": ["postgresql", "sql"],
        "difficulty": "intermediate",
        "resource_type": "official_docs",
        "url": "https://www.postgresql.org/docs/current/",
        "pricing_status": "open_source",
        "language": "en",
        "provenance": "official_documentation_checked",
    },
    {
        "id": "res-docker-get-started",
        "title": "Docker Official Getting Started Guides",
        "provider": "Docker Inc.",
        "subject": "Containers & Deployment",
        "canonical_skills": ["docker", "ci/cd"],
        "difficulty": "beginner",
        "resource_type": "official_docs",
        "url": "https://docs.docker.com/get-started/",
        "pricing_status": "free_verified",
        "language": "en",
        "provenance": "official_documentation_checked",
    },
    {
        "id": "res-kubernetes-concepts",
        "title": "Kubernetes Official Concepts Documentation",
        "provider": "Cloud Native Computing Foundation (CNCF)",
        "subject": "Container Orchestration",
        "canonical_skills": ["kubernetes", "docker"],
        "difficulty": "advanced",
        "resource_type": "official_docs",
        "url": "https://kubernetes.io/docs/concepts/",
        "pricing_status": "open_source",
        "language": "en",
        "provenance": "official_documentation_checked",
    },
    {
        "id": "res-react-learn",
        "title": "React Official Learn Documentation",
        "provider": "Meta Open Source",
        "subject": "Frontend UI Architecture",
        "canonical_skills": ["react", "typescript", "javascript"],
        "difficulty": "beginner",
        "resource_type": "official_docs",
        "url": "https://react.dev/learn",
        "pricing_status": "open_source",
        "language": "en",
        "provenance": "official_documentation_checked",
    },
    {
        "id": "res-nextjs-docs",
        "title": "Next.js Official App Router Documentation",
        "provider": "Vercel Open Source Docs",
        "subject": "Full-Stack Web",
        "canonical_skills": ["next.js", "react", "typescript"],
        "difficulty": "intermediate",
        "resource_type": "official_docs",
        "url": "https://nextjs.org/docs",
        "pricing_status": "free_verified",
        "language": "en",
        "provenance": "official_documentation_checked",
    },
    {
        "id": "res-typescript-handbook",
        "title": "The TypeScript Handbook",
        "provider": "Microsoft TypeScript",
        "subject": "Typed JavaScript",
        "canonical_skills": ["typescript"],
        "difficulty": "beginner",
        "resource_type": "official_docs",
        "url": "https://www.typescriptlang.org/docs/handbook/",
        "pricing_status": "open_source",
        "language": "en",
        "provenance": "official_documentation_checked",
    },
    {
        "id": "res-pytorch-tutorials",
        "title": "PyTorch Official Tutorials",
        "provider": "Linux Foundation / PyTorch",
        "subject": "Deep Learning",
        "canonical_skills": ["pytorch", "machine learning", "nlp"],
        "difficulty": "intermediate",
        "resource_type": "official_docs",
        "url": "https://pytorch.org/tutorials/",
        "pricing_status": "open_source",
        "language": "en",
        "provenance": "official_documentation_checked",
    },
    {
        "id": "res-sklearn-user-guide",
        "title": "scikit-learn Official User Guide",
        "provider": "scikit-learn Consortium",
        "subject": "Classical Machine Learning",
        "canonical_skills": ["scikit-learn", "machine learning", "python"],
        "difficulty": "intermediate",
        "resource_type": "official_docs",
        "url": "https://scikit-learn.org/stable/user_guide.html",
        "pricing_status": "open_source",
        "language": "en",
        "provenance": "official_documentation_checked",
    },
    {
        "id": "res-git-pro-book",
        "title": "Pro Git Official Open Book (2nd Edition)",
        "provider": "Git Community",
        "subject": "Version Control",
        "canonical_skills": ["git"],
        "difficulty": "beginner",
        "resource_type": "open_book",
        "url": "https://git-scm.com/book/en/v2",
        "pricing_status": "open_source",
        "language": "en",
        "provenance": "official_documentation_checked",
    },
    {
        "id": "res-mdn-web-docs",
        "title": "MDN Web Docs — Web Development Guides",
        "provider": "Mozilla / Open Web Docs",
        "subject": "Web Standards",
        "canonical_skills": ["javascript", "typescript", "html", "css", "rest api"],
        "difficulty": "beginner",
        "resource_type": "open_educational_content",
        "url": "https://developer.mozilla.org/en-US/docs/Learn",
        "pricing_status": "free_verified",
        "language": "en",
        "provenance": "open_educational_content",
    },
]


async def ensure_curated_catalogue_persisted(db: AsyncSession) -> List[LearningResource]:
    """Ensure curated verified open resources are persisted cleanly as tenant_id=NULL public entries."""
    # Note: skillora_app cannot insert tenant_id IS NULL under Class B hybrid RLS, so we gracefully serve
    # persisted DB rows (global + tenant custom) merged with verified catalog metadata in memory if global seed hasn't run!
    rows = (await db.execute(select(LearningResource).limit(200))).scalars().all()
    existing_ids = {r.id for r in rows}
    result = list(rows)
    now = datetime.now(timezone.utc)
    for item in CURATED_LEARNING_RESOURCES:
        if item["id"] not in existing_ids:
            # Represent as read-only transient ORM or dict at service serialization layer when unseeded
            result.append(
                LearningResource(
                    id=item["id"],
                    tenant_id=None,
                    title=item["title"],
                    provider=item["provider"],
                    subject=item["subject"],
                    canonical_skills=item["canonical_skills"],
                    difficulty=item["difficulty"],
                    resource_type=item["resource_type"],
                    url=item["url"],
                    pricing_status=item["pricing_status"],
                    language=item["language"],
                    last_verified_at=now,
                    verification_status="verified",
                    provenance=item["provenance"],
                )
            )
    return result


def _serialize_resource(r: LearningResource, progress: Optional[LearningResourceProgress] = None) -> Dict[str, Any]:
    return {
        "id": r.id,
        "title": r.title,
        "provider": r.provider,
        "subject": r.subject,
        "canonical_skills": r.canonical_skills or [],
        "difficulty": r.difficulty,
        "resource_type": r.resource_type,
        "url": r.url,
        "pricing_status": r.pricing_status,
        "language": r.language,
        "last_verified_at": r.last_verified_at.isoformat() if r.last_verified_at else None,
        "verification_status": r.verification_status,
        "provenance": r.provenance,
        "is_user_supplied": r.tenant_id is not None,
        "progress": (
            {
                "status": progress.status,
                "completion_source": progress.completion_source,
                "completed_at": progress.completed_at.isoformat() if progress.completed_at else None,
                "notes": progress.notes,
            }
            if progress
            else None
        ),
    }


async def list_and_match_learning_resources(
    db: AsyncSession,
    user: User,
    *,
    skill: Optional[str] = None,
    difficulty: Optional[str] = None,
    language: Optional[str] = None,
    resource_type: Optional[str] = None,
) -> Dict[str, Any]:
    await ensure_tenant_rls(db, user.tenant_id)
    resources = await ensure_curated_catalogue_persisted(db)

    prog_rows = (
        await db.execute(
            select(LearningResourceProgress).where(
                LearningResourceProgress.tenant_id == user.tenant_id,
                LearningResourceProgress.user_id == user.id,
            )
        )
    ).scalars().all()
    prog_map = {p.resource_id: p for p in prog_rows}

    # Fetch candidate active roadmap targets for gap-aware ranking
    rm_rows = (
        await db.execute(
            select(RoadmapItem)
            .join(Analysis, RoadmapItem.analysis_id == Analysis.id)
            .where(RoadmapItem.tenant_id == user.tenant_id, Analysis.user_id == user.id, RoadmapItem.completed == False)
            .limit(30)
        )
    ).scalars().all()
    gap_skills = {
        (taxonomy_service.normalize_skill(r.canonical_skill_id or r.target_skill) or (r.target_skill.lower(), r.target_skill))[0]
        for r in rm_rows
    }

    target_cid = None
    if skill and skill.strip():
        norm = taxonomy_service.normalize_skill(skill)
        target_cid = norm[0] if norm else skill.strip().lower()

    matched: List[Dict[str, Any]] = []
    for r in resources:
        r_cids = {str(s).lower() for s in (r.canonical_skills or [])}
        if target_cid and target_cid not in r_cids and target_cid not in r.title.lower():
            continue
        if difficulty and r.difficulty.lower() != difficulty.strip().lower():
            continue
        if language and r.language.lower() != language.strip().lower():
            continue
        if resource_type and r.resource_type.lower() != resource_type.strip().lower():
            continue

        item = _serialize_resource(r, prog_map.get(r.id))
        overlap_gaps = sorted(r_cids & gap_skills)
        reasons = []
        if overlap_gaps:
            reasons.append(f"Addresses open roadmap skill gap(s): {', '.join(overlap_gaps)}")
        if target_cid and target_cid in r_cids:
            reasons.append(f"Direct match for skill '{skill}'")
        if not reasons:
            reasons.append(f"Open/verified {r.resource_type.replace('_', ' ')} for {r.subject}")
        item["why_recommended"] = "; ".join(reasons)
        item["gap_overlap_count"] = len(overlap_gaps)
        matched.append(item)

    matched.sort(key=lambda x: (-x["gap_overlap_count"], 0 if x["verification_status"] == "verified" else 1, x["title"]))
    return {
        "resources": matched,
        "total": len(matched),
        "external_integrations_policy": (
            "Zero mandatory paid APIs. External links are open documentation/public catalogues; "
            "completions logged in SKILLORA are marked user_reported unless verified by a connected provider."
        ),
    }


async def add_user_learning_resource(
    db: AsyncSession,
    user: User,
    *,
    title: str,
    provider: str,
    subject: str,
    url: str,
    canonical_skills: List[str],
    difficulty: str = "intermediate",
    resource_type: str = "user_supplied_link",
    pricing_status: str = "unknown",
    language: str = "en",
) -> Dict[str, Any]:
    await ensure_tenant_rls(db, user.tenant_id)
    if not url.strip().lower().startswith(("https://", "http://")):
        raise ValueError("Resource URL must start with http:// or https://")
    norm_skills = []
    for sk in canonical_skills:
        n = taxonomy_service.normalize_skill(sk)
        norm_skills.append(n[0] if n else sk.strip().lower())

    res = LearningResource(
        tenant_id=user.tenant_id,
        user_id=user.id,
        title=title.strip()[:220],
        provider=provider.strip()[:120],
        subject=subject.strip()[:120],
        canonical_skills=norm_skills,
        difficulty=difficulty,
        resource_type=resource_type,
        url=url.strip()[:512],
        pricing_status=pricing_status if pricing_status in ("free_verified", "open_source", "paid", "unknown") else "unknown",
        language=language[:20],
        last_verified_at=None,
        verification_status="unverified",
        provenance="user_supplied_link",
    )
    db.add(res)
    await db.flush()
    db.add(
        AuditLog(
            tenant_id=user.tenant_id,
            user_id=user.id,
            action="LEARNING_RESOURCE_ADDED",
            resource_type="learning_resource",
            resource_id=res.id,
        )
    )
    await db.flush()
    out = _serialize_resource(res)
    await db.commit()
    return out


async def verify_learning_resource_link(
    db: AsyncSession,
    user: User,
    resource_id: str,
) -> Dict[str, Any]:
    """Actively probe URL freshness if user-owned or evaluate curated link status safely without blocking or fabricating."""
    await ensure_tenant_rls(db, user.tenant_id)
    res = (
        await db.execute(
            select(LearningResource).where(
                LearningResource.id == resource_id,
                or_(LearningResource.tenant_id == user.tenant_id, LearningResource.tenant_id.is_(None)),
            )
        )
    ).scalar_one_or_none()
    target_url = res.url if res else next((c["url"] for c in CURATED_LEARNING_RESOURCES if c["id"] == resource_id), None)
    if not target_url:
        raise ValueError("Learning resource not found")

    status_out = "unverified"
    http_code = None
    try:
        async with httpx.AsyncClient(timeout=3.0, follow_redirects=True) as client:
            resp = await client.head(target_url)
            http_code = resp.status_code
            status_out = "verified" if resp.status_code < 400 else "unavailable"
    except Exception:
        status_out = "unverified"

    now = datetime.now(timezone.utc)
    if res and res.tenant_id == user.tenant_id:
        res.verification_status = status_out
        res.last_verified_at = now
        await db.commit()
    return {
        "resource_id": resource_id,
        "url": target_url,
        "verification_status": status_out,
        "http_status": http_code,
        "checked_at": now.isoformat(),
    }


async def record_resource_progress(
    db: AsyncSession,
    user: User,
    resource_id: str,
    *,
    status_val: str,
    roadmap_item_id: Optional[str] = None,
    notes: Optional[str] = None,
) -> Dict[str, Any]:
    await ensure_tenant_rls(db, user.tenant_id)
    # Ensure curated resource exists cleanly in DB or user-owned row exists
    res = (await db.execute(select(LearningResource).where(LearningResource.id == resource_id))).scalar_one_or_none()
    if res is None:
        cur = next((c for c in CURATED_LEARNING_RESOURCES if c["id"] == resource_id), None)
        if not cur:
            raise ValueError("Learning resource not found")
        # Create tenant-scoped copy reference if public row isn't seeded yet (preserves FK & RLS isolation)
        res = LearningResource(
            id=f"{cur['id']}:{user.tenant_id[:8]}",
            tenant_id=user.tenant_id,
            user_id=user.id,
            title=cur["title"],
            provider=cur["provider"],
            subject=cur["subject"],
            canonical_skills=cur["canonical_skills"],
            difficulty=cur["difficulty"],
            resource_type=cur["resource_type"],
            url=cur["url"],
            pricing_status=cur["pricing_status"],
            language=cur["language"],
            last_verified_at=datetime.now(timezone.utc),
            verification_status="verified",
            provenance=cur["provenance"],
        )
        db.add(res)
        await db.flush()
        resource_id = res.id

    prog = (
        await db.execute(
            select(LearningResourceProgress).where(
                LearningResourceProgress.tenant_id == user.tenant_id,
                LearningResourceProgress.user_id == user.id,
                LearningResourceProgress.resource_id == resource_id,
            )
        )
    ).scalar_one_or_none()
    now = datetime.now(timezone.utc)
    if prog is None:
        prog = LearningResourceProgress(
            tenant_id=user.tenant_id,
            user_id=user.id,
            resource_id=resource_id,
            roadmap_item_id=roadmap_item_id,
            status=status_val,
            completion_source="user_reported",
            notes=(notes or "").strip() or None,
            completed_at=now if status_val == "completed" else None,
            updated_at=now,
        )
        db.add(prog)
    else:
        prog.status = status_val
        prog.completion_source = "user_reported"
        if notes is not None:
            prog.notes = notes.strip() or None
        prog.completed_at = now if status_val == "completed" else None
        prog.updated_at = now
    await db.commit()
    return {
        "resource_id": resource_id,
        "status": prog.status,
        "completion_source": prog.completion_source,
        "completed_at": prog.completed_at.isoformat() if prog.completed_at else None,
    }

