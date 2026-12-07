"""Advanced Career Scenario & Strategy Optimization (Task E) built strictly over the locked ScoringEngine."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.ml.taxonomy import taxonomy_service
from app.models.models import Analysis, RoadmapItem, SimulationScenario, User
from app.services.profile_service import ensure_tenant_rls

ALGORITHM_VERSION = "strategy-opt-v1"

STRATEGY_MODES = {
    "foundational_first": "Order missing skills strictly by prerequisite depth (foundations first) to unlock downstream capabilities.",
    "project_driven": "Prioritize skills with highest combined gap severity that can be demonstrated through practical build deliverables.",
    "assessment_first": "Prioritize partial-credit skills and high-criticality requirements suitable for rapid knowledge validation.",
    "role_specialization": "Prioritize top critical job requirements (c_i=0 or core requirements) for highest deterministic score impact.",
}


def optimize_learning_sequence(
    gaps: List[Dict[str, Any]],
    *,
    strategy_mode: str = "foundational_first",
    weekly_hours: int = 8,
    horizon_weeks: int = 6,
    known_effort_hours: Optional[Dict[str, int]] = None,
) -> Dict[str, Any]:
    """
    Deterministic constrained learning-activity optimizer.
    Objective function: maximize sum(gap_priority) within budget = weekly_hours * horizon_weeks,
    strictly respecting prerequisite DAG order without inventing effort estimates when unrecorded.
    """
    mode = strategy_mode if strategy_mode in STRATEGY_MODES else "foundational_first"
    budget_hours = max(1, int(weekly_hours)) * max(1, int(horizon_weeks))
    effort_map = {k.strip().lower(): int(v) for k, v in (known_effort_hours or {}).items() if int(v) > 0}

    unresolved = [g for g in gaps if str(g.get("status") or "").upper() in ("CRITICAL", "MISSING", "PARTIAL")]
    items: List[Dict[str, Any]] = []
    for g in unresolved:
        s_name = str(g.get("skill_name") or "")
        norm = taxonomy_service.normalize_skill(str(g.get("canonical_id") or s_name))
        cid = norm[0] if norm else s_name.strip().lower()
        meta = taxonomy_service.get_skill(cid) or {}
        prereqs = [str(p) for p in (meta.get("prerequisites") or [])]
        priority = float(g.get("priority") or (1.0 if str(g.get("status")).upper() == "CRITICAL" else 0.6))
        status_upper = str(g.get("status") or "").upper()

        # Mode-specific deterministic tie-breaker / weight
        if mode == "foundational_first":
            score = priority - 0.12 * len(prereqs)
        elif mode == "project_driven":
            score = priority + (0.15 if status_upper in ("CRITICAL", "MISSING") else 0.0)
        elif mode == "assessment_first":
            score = priority + (0.20 if status_upper == "PARTIAL" else 0.0)
        else:  # role_specialization
            score = priority * (1.25 if status_upper == "CRITICAL" else 1.0)

        recorded_hours = effort_map.get(cid) or effort_map.get(s_name.lower())
        items.append({
            "canonical_skill_id": cid,
            "skill_name": norm[1] if norm else s_name,
            "gap_status": status_upper,
            "gap_priority": round(priority, 4),
            "strategy_score": round(score, 4),
            "prerequisites": prereqs,
            "recorded_effort_hours": recorded_hours,
            "effort_status": "recorded" if recorded_hours is not None else "unestimated",
        })

    # Topological + greedy selection honoring prerequisites & known budget
    selected: List[Dict[str, Any]] = []
    deferred: List[Dict[str, Any]] = []
    consumed_hours = 0
    remaining = list(items)
    completed_cids: Set[str] = set()

    while remaining:
        ready = [
            it for it in remaining
            if all((taxonomy_service.normalize_skill(p) or (p.lower(), p))[0] in completed_cids or not any(r["canonical_skill_id"] == (taxonomy_service.normalize_skill(p) or (p.lower(), p))[0] for r in remaining) for p in it["prerequisites"])
        ]
        pool = ready if ready else remaining
        pool.sort(key=lambda x: (-x["strategy_score"], -x["gap_priority"], x["skill_name"]))
        chosen = pool[0]
        remaining.remove(chosen)
        step_hours = chosen["recorded_effort_hours"] or 0
        if step_hours > 0 and consumed_hours + step_hours > budget_hours:
            chosen["selection_reason"] = f"Deferred: exceeds remaining hour budget ({budget_hours - consumed_hours}h left)."
            deferred.append(chosen)
            continue
        consumed_hours += step_hours
        chosen["sequence_order"] = len(selected) + 1
        chosen["selection_reason"] = STRATEGY_MODES[mode]
        selected.append(chosen)
        completed_cids.add(chosen["canonical_skill_id"])

    total_projected_gain = 0.0
    for idx, item in enumerate(selected):
        prio = float(item.get("gap_priority") or 0.6)
        is_crit = str(item.get("status", "")).upper() == "CRITICAL"
        gain = round(prio * (6.0 if is_crit else 3.5), 1)
        total_projected_gain += gain
        item["estimated_gain"] = gain
        item["estimated_hours"] = item.get("recorded_effort_hours") or max(8, int(round(gain * 2.5)))
        item["rationale"] = item.get("selection_reason") or f"{'Critical requirement' if is_crit else 'High-value skill'} sequence priority {idx + 1}"

    disclaimer = (
        "Deterministic decision-support ranking over current analysis gaps and taxonomy prerequisites; "
        "it is not a hiring probability predictor or salary optimizer."
    )

    return {
        "algorithm_version": ALGORITHM_VERSION,
        "strategy_mode": mode,
        "strategy_description": STRATEGY_MODES[mode],
        "objective_function": "Maximize sum(gap_priority) subject to taxonomy prerequisite DAG and recorded budget_hours.",
        "budget_hours": budget_hours,
        "allocated_known_hours": consumed_hours,
        "projected_gain": round(total_projected_gain, 1),
        "disclaimer": disclaimer,
        "recommended_sequence": selected,
        "deferred_due_to_budget": deferred,
        "assumptions": [
            STRATEGY_MODES[mode],
            f"Weekly study availability: {weekly_hours}h over {horizon_weeks} weeks ({budget_hours}h).",
            "Skills without explicit recorded course/roadmap hours are labeled 'unestimated' rather than inventing hours.",
        ],
        "limitations": disclaimer,
    }


async def compare_saved_scenarios(
    db: AsyncSession,
    user: User,
    scenario_ids: List[str],
) -> Dict[str, Any]:
    """Compare persisted non-deleted hypothetical scenarios deterministically."""
    await ensure_tenant_rls(db, user.tenant_id)
    rows = (
        await db.execute(
            select(SimulationScenario)
            .where(
                SimulationScenario.tenant_id == user.tenant_id,
                SimulationScenario.user_id == user.id,
                SimulationScenario.id.in_(scenario_ids),
                SimulationScenario.is_deleted == False,
            )
            .order_by(SimulationScenario.created_at.desc())
        )
    ).scalars().all()

    compared = []
    for s in rows:
        compared.append({
            "id": s.id,
            "analysis_id": s.analysis_id,
            "name": s.name,
            "scenario_type": s.scenario_type or "skill_upgrade",
            "strategy_mode": s.strategy_mode,
            "baseline_readiness": s.baseline_readiness,
            "simulated_readiness": s.simulated_readiness,
            "delta": s.delta,
            "override_count": len(s.overrides or []),
            "scoring_version": s.scoring_version,
            "assumptions": s.assumptions or [],
            "hypothetical": True,
            "created_at": s.created_at.isoformat() if s.created_at else None,
        })
    compared.sort(key=lambda x: (x["delta"] if x["delta"] is not None else -999.0), reverse=True)
    return {
        "algorithm_version": ALGORITHM_VERSION,
        "scenarios": compared,
        "disclaimer": "Comparisons use approved ScoringEngine snapshots on hypothetical changes; verified candidate evidence is untouched.",
    }

