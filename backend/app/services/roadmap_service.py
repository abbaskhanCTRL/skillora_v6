"""Adaptive learning roadmap generation using Kahn's topological sort with cycle detection."""

from collections import deque
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.ml.taxonomy import taxonomy_service
from app.models.models import Analysis, AuditLog, RoadmapItem, SkillGap, User
from app.services.profile_service import ensure_tenant_rls


VERIFIED_OFFICIAL_RESOURCES: Dict[str, List[Dict[str, str]]] = {
    "python": [{"title": "Official Python 3 Documentation", "type": "Official Docs", "url": "https://docs.python.org/3/"}],
    "fastapi": [{"title": "FastAPI Official User Guide", "type": "Official Docs", "url": "https://fastapi.tiangolo.com/tutorial/"}],
    "postgresql": [{"title": "PostgreSQL Official Documentation", "type": "Official Docs", "url": "https://www.postgresql.org/docs/"}],
    "sql": [{"title": "PostgreSQL SQL Language Reference", "type": "Official Docs", "url": "https://www.postgresql.org/docs/current/sql.html"}],
    "docker": [{"title": "Docker Official Guides", "type": "Official Docs", "url": "https://docs.docker.com/get-started/"}],
    "kubernetes": [{"title": "Kubernetes Official Concepts", "type": "Official Docs", "url": "https://kubernetes.io/docs/concepts/"}],
    "react": [{"title": "React Official Learn Guide", "type": "Official Docs", "url": "https://react.dev/learn"}],
    "next.js": [{"title": "Next.js Official Documentation", "type": "Official Docs", "url": "https://nextjs.org/docs"}],
    "typescript": [{"title": "TypeScript Handbook", "type": "Official Docs", "url": "https://www.typescriptlang.org/docs/handbook/"}],
    "pytorch": [{"title": "PyTorch Official Tutorials", "type": "Official Docs", "url": "https://pytorch.org/tutorials/"}],
    "scikit-learn": [{"title": "scikit-learn User Guide", "type": "Official Docs", "url": "https://scikit-learn.org/stable/user_guide.html"}],
    "terraform": [{"title": "HashiCorp Terraform Documentation", "type": "Official Docs", "url": "https://developer.hashicorp.com/terraform/docs"}],
    "redis": [{"title": "Redis Official Documentation", "type": "Official Docs", "url": "https://redis.io/docs/"}],
    "git": [{"title": "Pro Git Official Book", "type": "Official Docs", "url": "https://git-scm.com/book/en/v2"}],
    "playwright": [{"title": "Playwright Official Documentation", "type": "Official Docs", "url": "https://playwright.dev/docs/intro"}],
}


def _curated_resources_for_skill(skill_name: str, cid: str) -> List[Dict[str, str]]:
    key = (skill_name or "").strip().lower()
    cid_key = (cid or "").strip().lower()
    verified = VERIFIED_OFFICIAL_RESOURCES.get(key) or VERIFIED_OFFICIAL_RESOURCES.get(cid_key)
    items: List[Dict[str, str]] = []
    if verified:
        items.extend(verified)
    items.append(
        {
            "title": f"Guided Hands-On Practice: Implement a verifiable {skill_name} artifact",
            "type": "Curated Study Task",
            "url": "",
        }
    )
    return items


def _canon_key_and_name(raw_name: str) -> Tuple[str, str]:
    norm = taxonomy_service.normalize_skill(raw_name)
    if norm:
        return norm[0].lower(), norm[1]
    clean = raw_name.strip()
    return clean.lower(), clean


def build_topological_roadmap(
    gaps: List[Dict[str, Any]],
    candidate_skills: Optional[List[Dict[str, Any]]] = None,
    weekly_hours: int = 8,
) -> Dict[str, Any]:
    """
    Build dependency-ordered 3-phase learning roadmap via Kahn's topological sort.
    Detects and cleanly records cycles without dropping nodes.
    """
    cand_cids: Set[str] = set()
    for cs in candidate_skills or []:
        if cs.get("canonical_id"):
            cand_cids.add(str(cs["canonical_id"]).lower())
        elif cs.get("skill_name"):
            cand_cids.add(_canon_key_and_name(str(cs["skill_name"]))[0])

    # Collect target gaps that need development
    nodes: Dict[str, Dict[str, Any]] = {}
    for g in gaps:
        st = str(g.get("status") or "").upper()
        if st not in ("CRITICAL", "MISSING", "PARTIAL"):
            continue
        raw_name = str(g.get("skill_name") or "").strip()
        if not raw_name:
            continue
        cid, display_name = _canon_key_and_name(raw_name)
        existing = nodes.get(cid)
        prio = float(g.get("priority") or 0.5)
        if existing is None or prio > existing["priority"]:
            nodes[cid] = {
                "cid": cid,
                "skill_name": display_name,
                "priority": prio,
                "status": st,
                "gap_size": float(g.get("gap_size") or 0.5),
                "is_prereq_expansion": False,
                "reason_code": g.get("reason_code") or "GAP_TARGET",
            }

    # If all gaps were matched, expand up to 3 adjacent differentiators
    if not nodes and candidate_skills:
        for cs in candidate_skills[:5]:
            s_name = cs.get("skill_name") or ""
            for rel in taxonomy_service.get_related(s_name):
                rcid, rname = _canon_key_and_name(rel)
                if rcid not in cand_cids and rcid not in nodes:
                    nodes[rcid] = {
                        "cid": rcid,
                        "skill_name": rname,
                        "priority": 0.5,
                        "status": "ADJACENT",
                        "gap_size": 0.5,
                        "is_prereq_expansion": False,
                        "reason_code": "TAXONOMY_ADJACENT",
                    }
                    if len(nodes) >= 3:
                        break
            if len(nodes) >= 3:
                break

    if not nodes:
        return {"items": [], "cycle_detected": False, "cycle_nodes": [], "kahn_order": []}

    # Expand 1-hop unmet taxonomy prerequisites into subgraph so learners get foundations first
    initial_cids = list(nodes.keys())
    for cid in initial_cids:
        skill_name = nodes[cid]["skill_name"]
        for pre_raw in taxonomy_service.get_prerequisites(skill_name):
            pcid, pname = _canon_key_and_name(pre_raw)
            if pcid == cid or pcid in cand_cids:
                continue
            if pcid not in nodes:
                nodes[pcid] = {
                    "cid": pcid,
                    "skill_name": pname,
                    "priority": round(nodes[cid]["priority"] + 0.25, 3),
                    "status": "PREREQUISITE",
                    "gap_size": 0.6,
                    "is_prereq_expansion": True,
                    "reason_code": f"PREREQUISITE_FOR_{skill_name.upper().replace(' ', '_')}",
                }

    # Build adjacency graph: prereq -> dependent
    adj: Dict[str, List[str]] = {cid: [] for cid in nodes}
    in_deg: Dict[str, int] = {cid: 0 for cid in nodes}
    prereq_names_by_cid: Dict[str, List[str]] = {}

    for cid, meta in nodes.items():
        all_prereqs = taxonomy_service.get_prerequisites(meta["skill_name"])
        prereq_names_by_cid[cid] = all_prereqs
        for pre_raw in all_prereqs:
            pcid, _ = _canon_key_and_name(pre_raw)
            if pcid in nodes and pcid != cid and cid not in adj[pcid]:
                adj[pcid].append(cid)
                in_deg[cid] += 1

    # Kahn's Topological Sort (deterministic priority order among ready zero-indegree skills)
    ready = sorted([c for c, deg in in_deg.items() if deg == 0], key=lambda c: (-nodes[c]["priority"], c))
    queue: deque[str] = deque(ready)
    topo_order: List[str] = []
    depth_map: Dict[str, int] = {c: 0 for c in nodes}

    while queue:
        curr = queue.popleft()
        topo_order.append(curr)
        next_ready: List[str] = []
        for dep in adj[curr]:
            depth_map[dep] = max(depth_map[dep], depth_map[curr] + 1)
            in_deg[dep] -= 1
            if in_deg[dep] == 0:
                next_ready.append(dep)
        if next_ready:
            combined = list(queue) + next_ready
            combined.sort(key=lambda c: (-nodes[c]["priority"], c))
            queue = deque(combined)

    remaining_cycle_nodes = [c for c in nodes if c not in topo_order]
    cycle_detected = len(remaining_cycle_nodes) > 0
    if remaining_cycle_nodes:
        remaining_cycle_nodes.sort(key=lambda c: (-nodes[c]["priority"], c))
        topo_order.extend(remaining_cycle_nodes)

    total = len(topo_order)
    items: List[Dict[str, Any]] = []
    for idx, cid in enumerate(topo_order):
        meta = nodes[cid]
        depth = depth_map.get(cid, 0)
        if depth == 0 and (idx < max(1, total // 3) or meta["is_prereq_expansion"] or meta["status"] == "CRITICAL"):
            phase = 1
            phase_name = "Phase 1: Core Foundations & Critical Prerequisites"
        elif depth <= 1 and idx < max(2, (2 * total) // 3):
            phase = 2
            phase_name = "Phase 2: Core Role Stack"
        else:
            phase = 3
            phase_name = "Phase 3: Integration & Specialization"

        s_name = meta["skill_name"]
        est_hours = max(4, min(24, round(8 + meta["gap_size"] * 12)))
        if meta["is_prereq_expansion"]:
            rationale = f"Prerequisite foundation required before dependent role gaps ({meta['reason_code']})."
        else:
            rationale = (
                f"Addresses {meta['status']} gap for target role (gap {round(meta['gap_size'] * 100)}%, "
                f"topological step {idx + 1} of {total})."
            )

        items.append(
            {
                "phase": phase,
                "phase_name": phase_name,
                "title": f"Build Applied Capability in {s_name}",
                "target_skill": s_name,
                "canonical_skill_id": cid,
                "order_index": idx,
                "progress_status": "not_started",
                "rationale": rationale,
                "prerequisites": prereq_names_by_cid.get(cid, []),
                "resources": _curated_resources_for_skill(s_name, cid),
                "practical_activity": f"Implement a focused module or service feature demonstrating {s_name} best practices.",
                "expected_deliverable": f"Working code artifact, automated tests, and brief architecture notes using {s_name}.",
                "verification_task": f"Complete a Skill Validation Studio check or submit project evidence for {s_name}.",
                "estimated_hours": est_hours,
                "estimated_weeks": max(1, round(est_hours / max(1, weekly_hours), 1)),
                "priority": meta["priority"],
                "completed": False,
            }
        )

    return {
        "items": items,
        "cycle_detected": cycle_detected,
        "cycle_nodes": [nodes[c]["skill_name"] for c in remaining_cycle_nodes],
        "kahn_order": [nodes[c]["skill_name"] for c in topo_order],
    }


def serialize_roadmap_item(r: RoadmapItem) -> Dict[str, Any]:
    return {
        "id": r.id,
        "analysis_id": r.analysis_id,
        "phase": r.phase,
        "phase_name": r.phase_name,
        "title": r.title,
        "target_skill": r.target_skill,
        "canonical_skill_id": r.canonical_skill_id,
        "roadmap_version": r.roadmap_version,
        "order_index": r.order_index,
        "progress_status": r.progress_status or ("completed" if r.completed else "not_started"),
        "rationale": r.rationale,
        "prerequisites": r.prerequisites or [],
        "resources": r.resources or [],
        "practical_activity": r.practical_activity,
        "expected_deliverable": r.expected_deliverable,
        "verification_task": r.verification_task,
        "estimated_hours": r.estimated_hours,
        "user_notes": r.user_notes,
        "priority": r.priority,
        "is_active": r.is_active,
        "completed": bool(r.completed or r.progress_status == "completed"),
        "completed_at": r.completed_at.isoformat() if r.completed_at else None,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


async def regenerate_roadmap_for_analysis(
    db: AsyncSession,
    user: User,
    analysis_id: Optional[str] = None,
    weekly_hours: int = 8,
) -> Dict[str, Any]:
    """Generate a new topological roadmap version for the target analysis without deleting older versions."""
    await ensure_tenant_rls(db, user.tenant_id)
    stmt = (
        select(Analysis)
        .where(Analysis.tenant_id == user.tenant_id, Analysis.user_id == user.id)
        .options(selectinload(Analysis.gaps), selectinload(Analysis.roadmap_items))
    )
    if analysis_id:
        stmt = stmt.where(Analysis.id == analysis_id)
    else:
        stmt = stmt.order_by(Analysis.created_at.desc()).limit(1)

    analysis = (await db.execute(stmt)).scalars().first()
    if not analysis:
        return {"status": "no_analysis", "items": [], "version": 0, "cycle_detected": False}

    existing_items = list(analysis.roadmap_items or [])
    next_version = max([r.roadmap_version or 1 for r in existing_items], default=0) + 1
    for old_item in existing_items:
        old_item.is_active = False

    gaps_dicts = [
        {
            "skill_name": g.skill_name,
            "importance": g.importance,
            "required_level": g.required_level,
            "user_proficiency": g.user_proficiency,
            "gap_size": g.gap_size,
            "status": g.status,
            "is_critical": g.is_critical,
            "priority": g.priority,
            "reason_code": g.reason_code,
        }
        for g in (analysis.gaps or [])
    ]

    topo = build_topological_roadmap(gaps_dicts, weekly_hours=weekly_hours)
    created_rows: List[RoadmapItem] = []
    for item in topo["items"]:
        row = RoadmapItem(
            tenant_id=user.tenant_id,
            analysis_id=analysis.id,
            phase=item["phase"],
            phase_name=item["phase_name"],
            title=item["title"],
            target_skill=item["target_skill"],
            canonical_skill_id=item["canonical_skill_id"],
            roadmap_version=next_version,
            order_index=item["order_index"],
            progress_status="not_started",
            rationale=item["rationale"],
            prerequisites=item["prerequisites"],
            resources=item["resources"],
            practical_activity=item["practical_activity"],
            expected_deliverable=item["expected_deliverable"],
            verification_task=item["verification_task"],
            estimated_hours=item["estimated_hours"],
            priority=item["priority"],
            is_active=True,
            completed=False,
        )
        db.add(row)
        created_rows.append(row)

    await db.flush()
    db.add(
        AuditLog(
            tenant_id=user.tenant_id,
            user_id=user.id,
            action="ROADMAP_REGENERATED",
            resource_type="analysis",
            resource_id=analysis.id,
        )
    )
    await ensure_tenant_rls(db, user.tenant_id)
    from app.services.notification_service import create_notification

    await create_notification(
        db,
        user_id=user.id,
        tenant_id=user.tenant_id,
        notification_type="roadmap_generated",
        title="Adaptive Learning Roadmap Updated",
        message=f"Generated {len(created_rows)} sequenced milestones (v{next_version}).",
        resource_type="roadmap",
        resource_id=analysis.id,
        dedup_key=f"roadmap:{analysis.id}:v{next_version}",
        metadata={"href": "/roadmap", "version": next_version},
    )
    await db.commit()

    return {
        "status": "generated",
        "analysis_id": analysis.id,
        "version": next_version,
        "cycle_detected": topo["cycle_detected"],
        "cycle_nodes": topo["cycle_nodes"],
        "kahn_order": topo["kahn_order"],
        "items": [serialize_roadmap_item(r) for r in created_rows],
    }
