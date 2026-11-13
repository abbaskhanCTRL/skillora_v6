"""Portfolio & Project Intelligence (Task G): public GitHub metadata, explicit contribution verification & inferred skill labelling."""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ml.extractor import extract_skills_with_evidence
from app.ml.taxonomy import taxonomy_service
from app.models.models import AuditLog, PortfolioArtifact, User
from app.services.longitudinal_service import record_skill_history_event
from app.services.profile_service import ensure_tenant_rls

_GH_REPO_RE = re.compile(r"^/([^/]+)/([^/]+?)(?:\.git)?/?$")
_GH_USER_RE = re.compile(r"^/([^/]+)/?$")


def _parse_github_url(url: str) -> Tuple[Optional[str], Optional[str]]:
    parsed = urlparse(url.strip())
    if parsed.netloc.lower() not in ("github.com", "www.github.com"):
        return None, None
    m_repo = _GH_REPO_RE.match(parsed.path)
    if m_repo and m_repo.group(1).lower() not in ("orgs", "topics", "explore", "settings"):
        return m_repo.group(1), m_repo.group(2)
    m_user = _GH_USER_RE.match(parsed.path)
    if m_user:
        return m_user.group(1), None
    return None, None


async def _fetch_public_github_metadata(owner: str, repo: Optional[str]) -> Dict[str, Any]:
    """Read-only official GitHub REST API client for public repositories only. Never scrapes private repos."""
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "SKILLORA-V6-Portfolio-Reader"}
    async with httpx.AsyncClient(timeout=4.0) as client:
        if repo:
            r = await client.get(f"https://api.github.com/repos/{owner}/{repo}", headers=headers)
            if r.status_code != 200:
                return {"fetch_status": f"http_{r.status_code}", "owner": owner, "repo": repo}
            data = r.json()
            langs_resp = await client.get(f"https://api.github.com/repos/{owner}/{repo}/languages", headers=headers)
            langs = list((langs_resp.json() or {}).keys()) if langs_resp.status_code == 200 else ([data.get("language")] if data.get("language") else [])
            return {
                "fetch_status": "ok",
                "owner": owner,
                "repo": data.get("full_name") or f"{owner}/{repo}",
                "description": data.get("description"),
                "languages": [l for l in langs if l],
                "topics": data.get("topics") or [],
                "stars": data.get("stargazers_count"),
                "updated_at": data.get("updated_at"),
                "visibility": "public" if not data.get("private") else "private_excluded",
                "license": (data.get("license") or {}).get("spdx_id"),
            }
        u_resp = await client.get(f"https://api.github.com/users/{owner}/repos?per_page=10&sort=updated", headers=headers)
        if u_resp.status_code != 200:
            return {"fetch_status": f"http_{u_resp.status_code}", "owner": owner}
        repos = u_resp.json() or []
        return {
            "fetch_status": "ok",
            "owner": owner,
            "public_repos": [
                {
                    "name": item.get("name"),
                    "full_name": item.get("full_name"),
                    "language": item.get("language"),
                    "topics": item.get("topics") or [],
                    "description": item.get("description"),
                    "updated_at": item.get("updated_at"),
                }
                for item in repos
                if not item.get("private")
            ],
        }


def _infer_skills_from_text_and_meta(
    text_parts: List[str],
    meta: Dict[str, Any],
) -> List[Dict[str, Any]]:
    combined = "\n".join(p for p in text_parts if p)
    for key in ("languages", "topics"):
        vals = meta.get(key) or []
        if vals:
            combined += "\n" + ", ".join(str(v) for v in vals)
    for r in meta.get("public_repos") or []:
        if isinstance(r, dict):
            combined += "\n" + " ".join(
                str(x) for x in [r.get("language") or "", r.get("description") or "", " ".join(r.get("topics") or [])]
            )
    if not combined.strip():
        return []

    extracted = extract_skills_with_evidence(combined, {"projects": combined})
    seen: set[str] = set()
    inferred: List[Dict[str, Any]] = []
    for item in extracted:
        cid = (item.get("canonical_id") or item["skill_name"]).strip().lower()
        if cid in seen:
            continue
        seen.add(cid)
        inferred.append({
            "canonical_skill_id": cid,
            "skill_name": item["skill_name"],
            "evidence_origin": "inferred_portfolio",
            "confidence": round(min(0.85, float(item.get("confidence") or 0.65)), 2),
            "note": "Inferred from submitted public metadata/text; requires candidate confirmation.",
        })
    return inferred[:25]


def _serialize_artifact(a: PortfolioArtifact) -> Dict[str, Any]:
    return {
        "id": a.id,
        "source_type": a.source_type,
        "title": a.title,
        "url": a.url,
        "external_owner": a.external_owner,
        "repo_name": a.repo_name,
        "contribution_role": a.contribution_role,
        "user_confirmed_contribution": bool(a.user_confirmed_contribution),
        "ownership_status": (
            "user_confirmed_contribution"
            if a.user_confirmed_contribution
            else "submitted_metadata_only"
        ),
        "metadata": a.metadata_json or {},
        "inferred_skills": a.inferred_skills or [],
        "confirmed_skills": a.confirmed_skills or [],
        "documentation_excerpt": a.documentation_excerpt,
        "shared_with_recruiters": bool(a.shared_with_recruiters),
        "synced_at": a.synced_at.isoformat() if a.synced_at else None,
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }


async def add_portfolio_artifact(
    db: AsyncSession,
    user: User,
    *,
    source_type: str,
    title: str,
    url: Optional[str] = None,
    documentation_text: Optional[str] = None,
    contribution_role: Optional[str] = None,
    fetch_github: bool = True,
) -> Dict[str, Any]:
    """Ingest a public portfolio/repo link or documentation artifact without assuming sole authorship or expert mastery."""
    await ensure_tenant_rls(db, user.tenant_id)
    now = datetime.now(timezone.utc)
    meta: Dict[str, Any] = {"source_type": source_type}
    gh_owner, gh_repo = _parse_github_url(url) if url else (None, None)

    if gh_owner and fetch_github:
        try:
            meta = await _fetch_public_github_metadata(gh_owner, gh_repo)
        except Exception as exc:
            meta = {"fetch_status": "network_unavailable", "error": type(exc).__name__, "owner": gh_owner, "repo": gh_repo}

    inferred = _infer_skills_from_text_and_meta(
        [title, str(meta.get("description") or ""), str(documentation_text or "")],
        meta,
    )

    art = PortfolioArtifact(
        tenant_id=user.tenant_id,
        user_id=user.id,
        source_type=source_type,
        title=title.strip()[:200],
        url=url.strip()[:512] if url else None,
        external_owner=gh_owner,
        repo_name=f"{gh_owner}/{gh_repo}" if (gh_owner and gh_repo) else gh_owner,
        contribution_role=(contribution_role or "").strip()[:120] or None,
        user_confirmed_contribution=False,
        metadata_json=meta,
        inferred_skills=inferred,
        confirmed_skills=[],
        documentation_excerpt=(documentation_text or "").strip()[:2000] or None,
        shared_with_recruiters=False,
        synced_at=now if meta.get("fetch_status") == "ok" else None,
    )
    db.add(art)
    await db.flush()

    for inf in inferred[:10]:
        await record_skill_history_event(
            db,
            tenant_id=user.tenant_id,
            user_id=user.id,
            skill_name=inf["skill_name"],
            canonical_skill_id=inf["canonical_skill_id"],
            event_type="portfolio_inferred",
            source_type="portfolio",
            source_id=art.id,
            details={"artifact_title": art.title, "evidence_origin": "inferred_portfolio"},
        )

    db.add(
        AuditLog(
            tenant_id=user.tenant_id,
            user_id=user.id,
            action="PORTFOLIO_ARTIFACT_ADDED",
            resource_type="portfolio_artifact",
            resource_id=art.id,
        )
    )
    await db.flush()
    out = _serialize_artifact(art)
    await db.commit()
    return out


async def list_portfolio_artifacts(db: AsyncSession, user: User) -> List[Dict[str, Any]]:
    await ensure_tenant_rls(db, user.tenant_id)
    rows = (
        await db.execute(
            select(PortfolioArtifact)
            .where(PortfolioArtifact.tenant_id == user.tenant_id, PortfolioArtifact.user_id == user.id)
            .order_by(PortfolioArtifact.created_at.desc())
            .limit(50)
        )
    ).scalars().all()
    return [_serialize_artifact(a) for a in rows]


async def confirm_portfolio_contribution(
    db: AsyncSession,
    user: User,
    artifact_id: str,
    *,
    contribution_role: str,
    confirmed_skills: Optional[List[str]] = None,
    shared_with_recruiters: Optional[bool] = None,
) -> Dict[str, Any]:
    """Allow candidate to explicitly verify their role/skills and set recruiter visibility."""
    await ensure_tenant_rls(db, user.tenant_id)
    art = (
        await db.execute(
            select(PortfolioArtifact).where(
                PortfolioArtifact.id == artifact_id,
                PortfolioArtifact.tenant_id == user.tenant_id,
                PortfolioArtifact.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if not art:
        raise ValueError("Portfolio artifact not found")

    art.contribution_role = contribution_role.strip()[:120]
    art.user_confirmed_contribution = True
    if confirmed_skills is not None:
        canon_confirmed = []
        for sk in confirmed_skills:
            n = taxonomy_service.normalize_skill(sk)
            canon_confirmed.append({
                "canonical_skill_id": n[0] if n else sk.strip().lower(),
                "skill_name": n[1] if n else sk.strip(),
                "evidence_origin": "user_confirmed_contribution",
            })
        art.confirmed_skills = canon_confirmed
        for cs in canon_confirmed:
            await record_skill_history_event(
                db,
                tenant_id=user.tenant_id,
                user_id=user.id,
                skill_name=cs["skill_name"],
                canonical_skill_id=cs["canonical_skill_id"],
                event_type="portfolio_confirmed",
                source_type="portfolio_confirmed",
                source_id=art.id,
                details={"contribution_role": art.contribution_role},
            )
    if shared_with_recruiters is not None:
        art.shared_with_recruiters = bool(shared_with_recruiters)
    art.updated_at = datetime.now(timezone.utc)
    await db.flush()
    out = _serialize_artifact(art)
    await db.commit()
    return out

