"""Evidence Intelligence 2.0: Persistent evidence graph, provenance, conflict detection, and freshness."""
from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.lineage import EXTRACTOR_VERSION, TAXONOMY_VERSION
from app.ml.taxonomy import taxonomy_service
from app.models.models import (
    Analysis,
    AuditLog,
    CandidateProfile,
    CandidateProjectProgress,
    CandidateSkill,
    EvidenceConflictDecision,
    Job,
    PortfolioArtifact,
    Resume,
    RoadmapItem,
    SkillAssessmentAttempt,
    TailoredResume,
    User,
)
from app.services.profile_service import ensure_tenant_rls

_YEAR_RE = re.compile(r"\b(19\d{2}|20\d{2})\b")


def _parse_year_span(entry: Dict[str, Any]) -> Optional[Tuple[int, int]]:
    text_blob = " ".join(
        str(entry.get(k) or "")
        for k in ("start_date", "end_date", "dates", "period", "duration", "year")
    )
    years = [int(y) for y in _YEAR_RE.findall(text_blob)]
    if not years:
        return None
    start_y = years[0]
    end_y = years[-1] if len(years) > 1 else (datetime.now(timezone.utc).year if "present" in text_blob.lower() else years[0])
    return (start_y, end_y)


def compute_freshness_metadata(recorded_at: Optional[datetime], category: Optional[str] = None) -> Dict[str, Any]:
    """
    Compute transparent evidence freshness without silently invalidating historical skills.
    Older evidence remains valid for foundational understanding; only recency context is surfaced.
    """
    if recorded_at is None:
        return {
            "freshness_tier": "unknown",
            "age_days": None,
            "freshness_note": "No creation date recorded; review manually if tool version recency matters.",
            "invalidated": False,
        }
    dt = recorded_at if recorded_at.tzinfo else recorded_at.replace(tzinfo=timezone.utc)
    age_days = max(0, int((datetime.now(timezone.utc) - dt).total_seconds() // 86400))
    cat = (category or "").lower()
    fast_changing = any(k in cat for k in ("ai", "ml", "frontend", "cloud", "devops", "framework"))
    stale_days = 730 if fast_changing else 1095
    if age_days <= 365:
        tier = "fresh"
        note = f"Evidence recorded {age_days} days ago (within active 12-month window)."
    elif age_days <= stale_days:
        tier = "aging"
        note = (
            f"Evidence recorded {age_days} days ago (~{age_days // 30} months). "
            "Demonstrates prior capability; newer project or assessment evidence may strengthen recency."
        )
    else:
        tier = "dated"
        note = (
            f"Evidence recorded {age_days} days ago. Foundational skill record stays preserved, "
            "but recency with current tool versions is unverified."
        )
    return {
        "freshness_tier": tier,
        "age_days": age_days,
        "freshness_note": note,
        "invalidated": False,
    }


def _conflict_key(conflict_type: str, *parts: str) -> str:
    raw = f"{conflict_type}::" + "|".join(p.strip().lower() for p in parts if p)
    return f"{conflict_type}:{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:16]}"


async def build_evidence_graph(
    db: AsyncSession,
    user: User,
    skill_filter: Optional[str] = None,
) -> Dict[str, Any]:
    """Assemble persisted tenant-scoped Evidence Graph connecting skills, documents, projects, assessments, jobs, and roles."""
    await ensure_tenant_rls(db, user.tenant_id)

    profile = (
        await db.execute(
            select(CandidateProfile).where(
                CandidateProfile.tenant_id == user.tenant_id,
                CandidateProfile.user_id == user.id,
            )
        )
    ).scalar_one_or_none()

    resumes = (
        await db.execute(
            select(Resume)
            .where(Resume.tenant_id == user.tenant_id, Resume.user_id == user.id)
            .options(selectinload(Resume.skills))
            .order_by(Resume.created_at.desc())
            .limit(20)
        )
    ).scalars().all()

    projects = (
        await db.execute(
            select(CandidateProjectProgress)
            .where(CandidateProjectProgress.tenant_id == user.tenant_id, CandidateProjectProgress.user_id == user.id)
            .order_by(CandidateProjectProgress.updated_at.desc())
            .limit(50)
        )
    ).scalars().all()

    portfolio_items = (
        await db.execute(
            select(PortfolioArtifact)
            .where(PortfolioArtifact.tenant_id == user.tenant_id, PortfolioArtifact.user_id == user.id)
            .order_by(PortfolioArtifact.updated_at.desc())
            .limit(50)
        )
    ).scalars().all()

    attempts = (
        await db.execute(
            select(SkillAssessmentAttempt)
            .where(
                SkillAssessmentAttempt.tenant_id == user.tenant_id,
                SkillAssessmentAttempt.user_id == user.id,
                SkillAssessmentAttempt.status == "submitted",
            )
            .order_by(SkillAssessmentAttempt.submitted_at.desc())
            .limit(80)
        )
    ).scalars().all()

    analyses = (
        await db.execute(
            select(Analysis)
            .where(Analysis.tenant_id == user.tenant_id, Analysis.user_id == user.id)
            .options(selectinload(Analysis.gaps), selectinload(Analysis.roadmap_items))
            .order_by(Analysis.created_at.desc())
            .limit(10)
        )
    ).scalars().all()

    job_ids = [a.job_id for a in analyses if a.job_id]
    jobs_map: Dict[str, Job] = {}
    if job_ids:
        job_rows = (
            await db.execute(
                select(Job).where(Job.id.in_(job_ids)).options(selectinload(Job.requirements))
            )
        ).scalars().all()
        jobs_map = {j.id: j for j in job_rows}

    tailored_rows = (
        await db.execute(
            select(TailoredResume)
            .where(TailoredResume.tenant_id == user.tenant_id, TailoredResume.user_id == user.id)
            .order_by(TailoredResume.created_at.desc())
            .limit(10)
        )
    ).scalars().all()

    decisions_rows = (
        await db.execute(
            select(EvidenceConflictDecision).where(
                EvidenceConflictDecision.tenant_id == user.tenant_id,
                EvidenceConflictDecision.user_id == user.id,
            )
        )
    ).scalars().all()
    decision_map = {d.conflict_key: d for d in decisions_rows}

    nodes: Dict[str, Dict[str, Any]] = {}
    edges: List[Dict[str, Any]] = []
    seen_edges: set[Tuple[str, str, str]] = set()
    skill_provenance_map: Dict[str, List[Dict[str, Any]]] = {}

    def add_node(node_id: str, node_type: str, label: str, **props: Any) -> str:
        if node_id not in nodes:
            nodes[node_id] = {"id": node_id, "type": node_type, "label": label, **props}
        return node_id

    def add_edge(source_id: str, rel: str, target_id: str, **props: Any) -> None:
        key = (source_id, rel, target_id)
        if key not in seen_edges:
            seen_edges.add(key)
            edges.append({"source": source_id, "relationship": rel, "target": target_id, **props})

    cand_node_id = f"candidate:{user.id}"
    add_node(
        cand_node_id,
        "candidate",
        (profile.display_name if profile and profile.display_name else "Candidate Profile"),
        record_id=user.id,
        target_role=profile.target_role if profile else None,
        taxonomy_version=TAXONOMY_VERSION,
    )

    def ensure_skill_node(raw_skill: str, canonical_hint: Optional[str] = None) -> Tuple[str, str, str]:
        norm = taxonomy_service.normalize_skill(canonical_hint or raw_skill)
        cid = norm[0] if norm else (canonical_hint or raw_skill).strip().lower()
        name = norm[1] if norm else raw_skill.strip()
        meta = taxonomy_service.get_skill(cid) or {}
        node_id = f"skill:{cid}"
        add_node(
            node_id,
            "skill",
            name,
            canonical_skill_id=cid,
            category=meta.get("category", "General"),
            taxonomy_version=TAXONOMY_VERSION,
        )
        return node_id, cid, name

    rejected_cids: set[str] = set()
    evidenced_cids: set[str] = set()
    conflicts: List[Dict[str, Any]] = []

    # Resumes, ResumeSections, CandidateSkill evidence records
    for res in resumes:
        res_node_id = f"resume:{res.id}"
        add_node(
            res_node_id,
            "resume",
            res.filename,
            record_id=res.id,
            created_at=res.created_at.isoformat() if res.created_at else None,
            extraction_quality=res.extraction_quality,
            extractor_version=EXTRACTOR_VERSION,
        )
        add_edge(cand_node_id, "UPLOADED_RESUME", res_node_id)

        sec_map = res.parsed_sections if isinstance(res.parsed_sections, dict) else {}
        for sec_name in sec_map.keys():
            sec_node_id = f"resume_section:{res.id}:{sec_name}"
            add_node(sec_node_id, "resume_section", sec_name.title(), record_id=res.id, section=sec_name)
            add_edge(res_node_id, "INCLUDES_SECTION", sec_node_id)

        for cs in res.skills or []:
            s_node, cid, s_name = ensure_skill_node(cs.skill_name, cs.canonical_id)
            if cs.review_status == "rejected":
                rejected_cids.add(cid)
            else:
                evidenced_cids.add(cid)
            meta = taxonomy_service.get_skill(cid) or {}
            cs_created = getattr(cs, "created_at", None) or res.created_at
            freshness = compute_freshness_metadata(cs_created, meta.get("category"))
            ev_node_id = f"evidence:resume:{cs.id}"
            prov = {
                "source": "resume",
                "source_owner": user.id,
                "record_id": cs.id,
                "evidence_category": "resume_evidence",
                "created_at": cs_created.isoformat() if cs_created else None,
                "extraction_method": cs.extraction_method or "taxonomy_span",
                "review_status": cs.review_status,
                "confidence": cs.confidence,
                "supporting_text": cs.sentence_text,
                "taxonomy_version": TAXONOMY_VERSION,
                "extractor_version": EXTRACTOR_VERSION,
                "freshness": freshness,
            }
            add_node(ev_node_id, "evidence_record", f"{s_name} ({cs.section})", **prov)
            add_edge(cand_node_id, "HAS_SKILL", s_node, review_status=cs.review_status)
            add_edge(s_node, "SUPPORTED_BY_EVIDENCE", ev_node_id)
            add_edge(ev_node_id, "EXTRACTED_FROM_DOCUMENT", res_node_id, section=cs.section)
            skill_provenance_map.setdefault(cid, []).append(prov)
            if freshness["freshness_tier"] == "dated" and cs.review_status != "rejected":
                ck = _conflict_key("outdated_skill_evidence", cid, res.id)
                conflicts.append({
                    "conflict_key": ck,
                    "conflict_type": "outdated_skill_evidence",
                    "severity": "low",
                    "title": f"Aging evidence for {s_name}",
                    "description": freshness["freshness_note"],
                    "affected_records": [{"type": "candidate_skill", "id": cs.id}, {"type": "resume", "id": res.id}],
                })

    # Profile education, experience, and self-reported confirmed skills
    if profile:
        for idx, edu in enumerate(profile.education_entries or []):
            if not isinstance(edu, dict):
                continue
            edu_id = f"education:{idx}"
            label = edu.get("degree") or edu.get("institution") or f"Education #{idx + 1}"
            add_node(edu_id, "education_record", str(label), record_id=profile.id, **edu)
            add_edge(cand_node_id, "HAS_EDUCATION", edu_id)

        exp_entries = [e for e in (profile.experience_entries or []) if isinstance(e, dict)]
        spans: List[Tuple[int, str, Tuple[int, int]]] = []
        for idx, exp in enumerate(exp_entries):
            sp = _parse_year_span(exp)
            role_label = str(exp.get("role") or exp.get("title") or exp.get("company") or f"Experience #{idx + 1}")
            if sp:
                if sp[0] > sp[1]:
                    ck = _conflict_key("conflicting_experience_dates", str(idx), role_label)
                    conflicts.append({
                        "conflict_key": ck,
                        "conflict_type": "conflicting_experience_dates",
                        "severity": "high",
                        "title": f"Invalid year range on {role_label}",
                        "description": f"Start year ({sp[0]}) is later than end year ({sp[1]}).",
                        "affected_records": [{"type": "candidate_profile", "id": profile.id}],
                    })
                spans.append((idx, role_label, sp))
        # Pairwise overlap check on full multi-year conflicts
        for i in range(len(spans)):
            for j in range(i + 1, len(spans)):
                _, lbl_a, (sa, ea) = spans[i]
                _, lbl_b, (sb, eb) = spans[j]
                if max(sa, sb) < min(ea, eb):
                    ck = _conflict_key("conflicting_experience_dates", lbl_a, lbl_b, str(sa), str(sb))
                    conflicts.append({
                        "conflict_key": ck,
                        "conflict_type": "conflicting_experience_dates",
                        "severity": "medium",
                        "title": f"Overlapping experience dates: {lbl_a} & {lbl_b}",
                        "description": f"Years {sa}-{ea} overlap with {sb}-{eb}. Review if concurrent roles were intentional.",
                        "affected_records": [{"type": "candidate_profile", "id": profile.id}],
                    })

        for cs in profile.user_confirmed_skills or []:
            if not isinstance(cs, dict) or not (cs.get("skill_name") or cs.get("canonical_id")):
                continue
            raw_n = str(cs.get("skill_name") or cs.get("canonical_id"))
            s_node, cid, s_name = ensure_skill_node(raw_n, cs.get("canonical_id"))
            if cid in rejected_cids:
                ck = _conflict_key("rejected_evidence_reused", cid, profile.id)
                conflicts.append({
                    "conflict_key": ck,
                    "conflict_type": "rejected_evidence_reused",
                    "severity": "high",
                    "title": f"Rejected skill '{s_name}' re-claimed in profile",
                    "description": f"{s_name} was previously rejected in resume review but remains in self-confirmed skills.",
                    "affected_records": [{"type": "candidate_profile", "id": profile.id}],
                })
            if cid not in evidenced_cids:
                ck = _conflict_key("inconsistent_skill_claim", cid, profile.id)
                conflicts.append({
                    "conflict_key": ck,
                    "conflict_type": "inconsistent_skill_claim",
                    "severity": "medium",
                    "title": f"Self-reported skill '{s_name}' lacks document/project evidence",
                    "description": f"{s_name} is self-reported only; add supporting resume text, project artifact, or assessment.",
                    "affected_records": [{"type": "candidate_profile", "id": profile.id}],
                })
            ev_node_id = f"evidence:self:{cid}"
            prov = {
                "source": "candidate_profile",
                "source_owner": user.id,
                "record_id": profile.id,
                "evidence_category": "self_reported_skill",
                "created_at": profile.updated_at.isoformat() if profile.updated_at else None,
                "extraction_method": "user_confirmed",
                "review_status": "user_claimed",
                "confidence": None,
                "supporting_text": None,
                "taxonomy_version": TAXONOMY_VERSION,
                "freshness": compute_freshness_metadata(profile.updated_at),
            }
            add_node(ev_node_id, "evidence_record", f"{s_name} (self-reported)", **prov)
            add_edge(cand_node_id, "HAS_SKILL", s_node, source="self_reported")
            add_edge(s_node, "SUPPORTED_BY_EVIDENCE", ev_node_id)
            skill_provenance_map.setdefault(cid, []).append(prov)

    # Candidate Projects + Duplicate project conflict detection
    seen_proj_titles: Dict[str, str] = {}
    for proj in projects:
        p_node = f"project:{proj.id}"
        title_str = proj.project_id
        add_node(
            p_node,
            "project",
            title_str,
            record_id=proj.id,
            status=proj.status,
            evidence_category="project_evidence",
            evidence_url=proj.evidence_url,
        )
        add_edge(cand_node_id, "COMPLETED_PROJECT" if proj.status == "completed" else "TRACKED_PROJECT", p_node)
        norm_title = re.sub(r"\W+", "", title_str.lower())
        if norm_title in seen_proj_titles:
            ck = _conflict_key("duplicated_projects", seen_proj_titles[norm_title], proj.id)
            conflicts.append({
                "conflict_key": ck,
                "conflict_type": "duplicated_projects",
                "severity": "medium",
                "title": f"Duplicate project entry '{title_str}'",
                "description": "Two project records map to the same project identifier.",
                "affected_records": [{"type": "project", "id": seen_proj_titles[norm_title]}, {"type": "project", "id": proj.id}],
            })
        seen_proj_titles[norm_title] = proj.id

        for sk in proj.target_skills or []:
            s_node, cid, s_name = ensure_skill_node(str(sk))
            evidenced_cids.add(cid)
            add_edge(p_node, "DEMONSTRATES_SKILL", s_node, status=proj.status)
            skill_provenance_map.setdefault(cid, []).append({
                "source": "candidate_project",
                "source_owner": user.id,
                "record_id": proj.id,
                "evidence_category": "project_evidence",
                "created_at": proj.updated_at.isoformat() if proj.updated_at else None,
                "extraction_method": "user_submitted_project",
                "review_status": proj.status,
                "confidence": 0.75 if proj.evidence_url else 0.5,
                "supporting_text": proj.evidence_text,
                "taxonomy_version": TAXONOMY_VERSION,
                "freshness": compute_freshness_metadata(proj.completed_at or proj.updated_at),
            })

    # Portfolio Artifacts (external/GitHub/project evidence)
    for art in portfolio_items:
        art_node = f"portfolio:{art.id}"
        add_node(
            art_node,
            "certification_claim" if art.source_type == "external_credential" else "project",
            art.title,
            record_id=art.id,
            source_type=art.source_type,
            user_confirmed_contribution=art.user_confirmed_contribution,
            url=art.url,
        )
        add_edge(cand_node_id, "OWNS_PORTFOLIO_ARTIFACT", art_node)
        for sk in (art.confirmed_skills or art.inferred_skills or []):
            s_name = sk.get("skill_name") if isinstance(sk, dict) else str(sk)
            if not s_name:
                continue
            s_node, cid, canon_name = ensure_skill_node(s_name)
            is_conf = bool(art.user_confirmed_contribution and sk in (art.confirmed_skills or []))
            add_edge(art_node, "DEMONSTRATES_SKILL", s_node, origin="confirmed" if is_conf else "inferred")
            skill_provenance_map.setdefault(cid, []).append({
                "source": art.source_type,
                "source_owner": user.id,
                "record_id": art.id,
                "evidence_category": "external_credential" if art.source_type == "external_credential" else "project_evidence",
                "created_at": art.created_at.isoformat() if art.created_at else None,
                "extraction_method": "confirmed_portfolio" if is_conf else "inferred_portfolio",
                "review_status": "confirmed" if is_conf else "inferred",
                "confidence": 0.8 if is_conf else 0.55,
                "supporting_text": art.url,
                "taxonomy_version": TAXONOMY_VERSION,
                "freshness": compute_freshness_metadata(art.synced_at or art.created_at),
            })

    # Skill Assessments
    for att in attempts:
        a_node = f"assessment:{att.id}"
        add_node(
            a_node,
            "assessment",
            f"{att.skill_name} ({round(att.percentage or 0.0, 1)}%)",
            record_id=att.id,
            percentage=att.percentage,
            assessment_version=att.assessment_version,
            is_validated_exam=att.is_validated_exam,
        )
        s_node, cid, s_name = ensure_skill_node(att.skill_name, att.canonical_skill_id)
        add_edge(a_node, "EVALUATES_SKILL", s_node, percentage=att.percentage)
        add_edge(cand_node_id, "COMPLETED_ASSESSMENT", a_node)
        skill_provenance_map.setdefault(cid, []).append({
            "source": "skill_assessment",
            "source_owner": user.id,
            "record_id": att.id,
            "evidence_category": "assessment_evidence",
            "created_at": att.submitted_at.isoformat() if att.submitted_at else None,
            "extraction_method": att.content_origin,
            "review_status": "formative_practice",
            "confidence": round((att.percentage or 0.0) / 100.0, 2),
            "supporting_text": f"Rubric v{att.assessment_version}: {att.score}/{att.max_score}",
            "taxonomy_version": TAXONOMY_VERSION,
            "freshness": compute_freshness_metadata(att.submitted_at),
        })

    # Job Requirements, Roles, Roadmap Items
    for analysis in analyses[:3]:
        job = jobs_map.get(analysis.job_id)
        if job:
            role_node = f"career_role:{job.id}"
            add_node(role_node, "career_role", f"{job.title} ({job.company or 'Employer'})", record_id=job.id)
            add_edge(cand_node_id, "EVALUATED_AGAINST_ROLE", role_node, readiness=analysis.readiness_raw)
            for req in (job.requirements or [])[:25]:
                s_node, _, _ = ensure_skill_node(req.skill_name, req.canonical_id)
                req_node = f"job_requirement:{req.id}"
                add_node(req_node, "job_requirement", f"{req.skill_name} [{req.importance}]", record_id=req.id, importance=req.importance)
                add_edge(s_node, "REQUIRED_BY_ROLE", role_node, importance=req.importance)
                add_edge(req_node, "TARGETS_SKILL", s_node)
        for rm in (analysis.roadmap_items or [])[:25]:
            rm_node = f"roadmap_item:{rm.id}"
            add_node(rm_node, "roadmap_item", rm.title, record_id=rm.id, status=rm.progress_status, phase=rm.phase)
            s_node, _, _ = ensure_skill_node(rm.target_skill, rm.canonical_skill_id)
            add_edge(rm_node, "TARGETS_SKILL", s_node, status=rm.progress_status)

    # Taxonomy prerequisite edges among skills present in graph
    present_cids = {n["canonical_skill_id"] for n in nodes.values() if n["type"] == "skill"}
    for cid in present_cids:
        meta = taxonomy_service.get_skill(cid) or {}
        for prereq in meta.get("prerequisites") or []:
            p_norm = taxonomy_service.normalize_skill(str(prereq))
            p_cid = p_norm[0] if p_norm else str(prereq).lower()
            if p_cid in present_cids:
                add_edge(f"skill:{cid}", "DEPENDS_ON_SKILL", f"skill:{p_cid}")

    # Unsupported claims check in TailoredResumes
    for tr in tailored_rows:
        for hs in tr.highlighted_skills or []:
            norm = taxonomy_service.normalize_skill(str(hs))
            cid = norm[0] if norm else str(hs).strip().lower()
            if cid not in evidenced_cids:
                ck = _conflict_key("unsupported_tailored_claim", tr.id, cid)
                conflicts.append({
                    "conflict_key": ck,
                    "conflict_type": "unsupported_tailored_claim",
                    "severity": "high",
                    "title": f"Tailored resume highlights unverified skill '{hs}'",
                    "description": f"Tailored resume '{tr.target_job_title}' lists '{hs}' without supporting resume or project evidence.",
                    "affected_records": [{"type": "tailored_resume", "id": tr.id}],
                })

    # Attach persisted human conflict decisions without silently removing conflicts
    enriched_conflicts: List[Dict[str, Any]] = []
    seen_ck: set[str] = set()
    for c in conflicts:
        if c["conflict_key"] in seen_ck:
            continue
        seen_ck.add(c["conflict_key"])
        dec = decision_map.get(c["conflict_key"])
        c["resolution_status"] = dec.status if dec else "pending"
        c["resolution_note"] = dec.resolution_note if dec else None
        c["resolved_at"] = dec.resolved_at.isoformat() if (dec and dec.resolved_at) else None
        enriched_conflicts.append(c)

    node_list = list(nodes.values())
    edge_list = edges
    if skill_filter:
        f_norm = taxonomy_service.normalize_skill(skill_filter)
        target_sid = f"skill:{f_norm[0] if f_norm else skill_filter.strip().lower()}"
        edge_list = [e for e in edges if e["source"] == target_sid or e["target"] == target_sid]
        keep_ids = {target_sid} | {e["source"] for e in edge_list} | {e["target"] for e in edge_list}
        node_list = [n for n in node_list if n["id"] in keep_ids]

    return {
        "nodes": node_list,
        "edges": edge_list,
        "skill_provenance": skill_provenance_map,
        "conflicts": enriched_conflicts,
        "summary": {
            "total_nodes": len(node_list),
            "total_edges": len(edge_list),
            "skill_count": sum(1 for n in node_list if n["type"] == "skill"),
            "evidence_count": sum(1 for n in node_list if n["type"] == "evidence_record"),
            "conflict_count": len(enriched_conflicts),
            "pending_conflicts": sum(1 for c in enriched_conflicts if c["resolution_status"] == "pending"),
            "taxonomy_version": TAXONOMY_VERSION,
        },
        "disclaimer": (
            "Graph edges reference persisted SKILLORA records only. "
            "Conflicts require human review and are never resolved silently; aging evidence stays preserved."
        ),
    }


async def resolve_evidence_conflict(
    db: AsyncSession,
    user: User,
    conflict_key: str,
    conflict_type: str,
    status_choice: str,
    resolution_note: Optional[str] = None,
) -> Dict[str, Any]:
    """Persist explicit candidate review choice for a detected conflict without erasing source records."""
    await ensure_tenant_rls(db, user.tenant_id)
    now = datetime.now(timezone.utc)
    existing = (
        await db.execute(
            select(EvidenceConflictDecision).where(
                EvidenceConflictDecision.tenant_id == user.tenant_id,
                EvidenceConflictDecision.user_id == user.id,
                EvidenceConflictDecision.conflict_key == conflict_key,
            )
        )
    ).scalar_one_or_none()

    if existing is None:
        existing = EvidenceConflictDecision(
            tenant_id=user.tenant_id,
            user_id=user.id,
            conflict_key=conflict_key,
            conflict_type=conflict_type,
            status=status_choice,
            resolution_note=(resolution_note or "").strip() or None,
            resolved_at=now,
        )
        db.add(existing)
    else:
        existing.status = status_choice
        existing.resolution_note = (resolution_note or "").strip() or None
        existing.resolved_at = now

    db.add(
        AuditLog(
            tenant_id=user.tenant_id,
            user_id=user.id,
            action="EVIDENCE_CONFLICT_REVIEWED",
            resource_type="evidence_conflict_decision",
            resource_id=conflict_key,
        )
    )
    await db.commit()
    return {
        "conflict_key": existing.conflict_key,
        "conflict_type": existing.conflict_type,
        "resolution_status": existing.status,
        "resolution_note": existing.resolution_note,
        "resolved_at": existing.resolved_at.isoformat() if existing.resolved_at else None,
    }
