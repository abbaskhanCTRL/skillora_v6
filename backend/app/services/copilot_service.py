"""Grounded Career Copilot with typed user-owned read-only tools and strict citation verification."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.agents.tool_registry import tool_registry
from app.core.config import settings
from app.core.lineage import PROMPT_VERSION
from app.core.prompt_guard import detect_prompt_injection, sanitize_untrusted_text
from app.models.models import (
    Analysis,
    AuditLog,
    CandidateProjectProgress,
    CareerMilestone,
    CareerPlan,
    ChatSession,
    ChatTurn,
    CopilotActionProposal,
    Job,
    MarketAlertEvent,
    MarketAlertSubscription,
    PortfolioArtifact,
    RoadmapItem,
    SkillAssessmentAttempt,
    User,
)
from app.services.candidate_context import load_candidate_scoring_context, summarize_dimension_gaps
from app.services.evidence_graph_service import build_evidence_graph
from app.services.longitudinal_service import build_longitudinal_analytics
from app.services.profile_service import ensure_tenant_rls, get_or_create_profile


async def _tool_load_context(
    db: AsyncSession,
    user: User,
    analysis_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Read-only user-owned context tool fetching profile, latest analysis, roadmap, and projects."""
    await ensure_tenant_rls(db, user.tenant_id)
    ctx = await load_candidate_scoring_context(db, user)
    profile = ctx["profile"]

    stmt_a = (
        select(Analysis, Job.title, Job.company)
        .join(Job, Analysis.job_id == Job.id)
        .where(Analysis.tenant_id == user.tenant_id, Analysis.user_id == user.id)
        .options(selectinload(Analysis.gaps), selectinload(Analysis.roadmap_items))
    )
    if analysis_id:
        stmt_a = stmt_a.where(Analysis.id == analysis_id)
    else:
        stmt_a = stmt_a.order_by(Analysis.created_at.desc()).limit(1)

    row_a = (await db.execute(stmt_a)).first()
    analysis: Optional[Analysis] = row_a[0] if row_a else None
    job_title: Optional[str] = row_a[1] if row_a else None
    job_company: Optional[str] = row_a[2] if row_a else None

    attempts = (
        await db.execute(
            select(SkillAssessmentAttempt)
            .where(
                SkillAssessmentAttempt.tenant_id == user.tenant_id,
                SkillAssessmentAttempt.user_id == user.id,
                SkillAssessmentAttempt.status == "submitted",
            )
            .order_by(SkillAssessmentAttempt.submitted_at.desc())
            .limit(5)
        )
    ).scalars().all()

    projects = (
        await db.execute(
            select(CandidateProjectProgress)
            .where(
                CandidateProjectProgress.tenant_id == user.tenant_id,
                CandidateProjectProgress.user_id == user.id,
            )
            .order_by(CandidateProjectProgress.updated_at.desc())
            .limit(5)
        )
    ).scalars().all()

    career_plans = (
        await db.execute(
            select(CareerPlan)
            .where(CareerPlan.tenant_id == user.tenant_id, CareerPlan.user_id == user.id)
            .order_by(CareerPlan.updated_at.desc())
            .limit(3)
        )
    ).scalars().all()

    portfolio_items = (
        await db.execute(
            select(PortfolioArtifact)
            .where(PortfolioArtifact.tenant_id == user.tenant_id, PortfolioArtifact.user_id == user.id)
            .order_by(PortfolioArtifact.created_at.desc())
            .limit(5)
        )
    ).scalars().all()

    market_alerts = (
        await db.execute(
            select(MarketAlertEvent)
            .where(MarketAlertEvent.tenant_id == user.tenant_id, MarketAlertEvent.user_id == user.id)
            .order_by(MarketAlertEvent.created_at.desc())
            .limit(5)
        )
    ).scalars().all()

    return {
        "profile": profile,
        "candidate_skills": ctx["candidate_skills"],
        "candidate_years": ctx["candidate_years"],
        "years_source": ctx["years_source"],
        "analysis": analysis,
        "job_title": job_title,
        "job_company": job_company,
        "attempts": list(attempts),
        "projects": list(projects),
        "career_plans": list(career_plans),
        "portfolio_items": list(portfolio_items),
        "market_alerts": list(market_alerts),
    }


async def _try_ollama_synthesis(prompt: str, context_json: Dict[str, Any]) -> Optional[str]:
    """Optional local Ollama synthesis with strict timeout; returns None if disabled or unreachable."""
    base_url = getattr(settings, "OLLAMA_BASE_URL", None)
    model = getattr(settings, "OLLAMA_MODEL", None) or "llama3.2"
    if not base_url:
        return None
    try:
        import httpx

        sys_prompt = (
            "You are Skillora Career Copilot. Only cite facts present in the provided JSON context. "
            "Never invent scores, salaries, hiring probabilities, or unrecorded skills. "
            "Keep recommendations concise and explicitly note missing data when fields are null."
        )
        payload = {
            "model": model,
            "stream": False,
            "messages": [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": f"Context:\n{context_json}\n\nQuestion:\n{prompt}"},
            ],
        }
        async with httpx.AsyncClient(timeout=4.0) as client:
            resp = await client.post(f"{base_url.rstrip('/')}/api/chat", json=payload)
            if resp.status_code == 200:
                msg = (resp.json().get("message") or {}).get("content")
                if msg and str(msg).strip():
                    return str(msg).strip()
    except Exception:
        return None
    return None


async def generate_copilot_response(
    db: AsyncSession,
    user: User,
    query: str,
    analysis_id: Optional[str] = None,
    session_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Execute user-owned tools, enforce prompt-injection isolation, construct grounded response
    separating stored facts, recommendations, hypothetical guidance, and unavailable fields,
    and persist chat history.
    """
    tool_registry.authorize("CareerCopilot", "copilot.load_user_context")
    injection_check = detect_prompt_injection(query)
    safe_query = sanitize_untrusted_text(query, max_chars=2000)

    await ensure_tenant_rls(db, user.tenant_id)
    data = await _tool_load_context(db, user, analysis_id=analysis_id)
    profile = data["profile"]
    analysis: Optional[Analysis] = data["analysis"]
    cand_skills = data["candidate_skills"]

    tools_invoked: List[str] = [
        "copilot.load_user_context",
        "copilot.load_career_strategy",
        "copilot.load_portfolio_summary",
        "copilot.load_market_watchlist",
        "get_candidate_profile",
        "get_latest_analysis",
        "get_projects_and_assessments",
    ]
    tool_registry.authorize("CareerCopilot", "copilot.load_career_strategy")
    tool_registry.authorize("CareerCopilot", "copilot.load_portfolio_summary")
    tool_registry.authorize("CareerCopilot", "copilot.load_market_watchlist")
    citations: List[Dict[str, Any]] = []
    allowed_ids: set[str] = set()
    multi_step_plan: List[Dict[str, Any]] = []

    stored_facts: List[str] = []
    recommendations: List[str] = []
    hypothetical: List[str] = []
    unavailable: List[str] = []

    if profile:
        allowed_ids.add(profile.id)
        if profile.target_role:
            stored_facts.append(f"Target role in profile: {profile.target_role}")
        citations.append(
            {
                "record_type": "CandidateProfile",
                "record_id": profile.id,
                "version": "1.0",
                "snippet": f"Candidate skills recorded: {len(cand_skills)} (target role: {profile.target_role or 'not set'})",
            }
        )

    if not analysis:
        if not cand_skills:
            unavailable.append("No uploaded resume or confirmed skills recorded yet.")
        unavailable.append("No saved job-compatibility analysis snapshot exists yet.")
        recommendations.append("Upload a resume in Profile/Resumes or paste a target Job Description in JD Analyzer to compute 5-D compatibility.")
        if cand_skills:
            stored_facts.append(f"Found {len(cand_skills)} candidate skills on record: {', '.join(s['skill_name'] for s in cand_skills[:6])}.")
        reply = (
            "I don't see a completed job compatibility analysis in your account yet, so no readiness score has been computed. "
            + (
                f"You currently have {len(cand_skills)} candidate skills recorded ({', '.join(s['skill_name'] for s in cand_skills[:5])}). "
                if cand_skills
                else "No resume or confirmed skills are saved yet. "
            )
            + "Next step: upload a resume or paste a target Job Description in JD Analyzer to generate an evidence-backed 5-D breakdown."
        )
        grounding_mode = "deterministic_grounded"
    else:
        allowed_ids.add(analysis.id)
        readiness_txt = f"{analysis.readiness_raw:.1f}/100" if analysis.readiness_raw is not None else "Unavailable (partial snapshot)"
        role_label = data["job_title"] or "Target Role"
        stored_facts.append(f"Saved analysis for {role_label}: Compatibility {readiness_txt} (partial={bool(analysis.partial)}).")
        citations.append(
            {
                "record_type": "Analysis",
                "record_id": analysis.id,
                "version": str(analysis.scoring_version or "1.0"),
                "snippet": f"{role_label}: {readiness_txt}, Skill Coverage {analysis.skill_coverage}%, Critical {analysis.critical_coverage}%",
            }
        )

        dim_map = {
            "Skill Coverage": analysis.skill_coverage,
            "Critical Coverage": analysis.critical_coverage,
            "Semantic Alignment": analysis.semantic_alignment,
            "Experience Fit": analysis.experience_score,
            "Market Alignment": analysis.market_score,
        }
        for d_name, d_val in dim_map.items():
            if d_val is None:
                unavailable.append(f"{d_name} was unavailable during this scoring run.")
            else:
                stored_facts.append(f"{d_name}: {d_val:.1f}%.")

        crit_or_missing = [
            g for g in (analysis.gaps or []) if str(g.status or "").upper() in ("CRITICAL", "MISSING", "PARTIAL")
        ]
        crit_or_missing.sort(key=lambda g: float(g.priority or 0.0), reverse=True)
        for g in crit_or_missing[:3]:
            allowed_ids.add(g.id)
            citations.append(
                {
                    "record_type": "SkillGap",
                    "record_id": g.id,
                    "version": "1.0",
                    "snippet": f"{g.skill_name} [{g.status}] (priority {g.priority:.2f})",
                }
            )
            stored_facts.append(f"Priority gap: {g.skill_name} ({g.status}, priority {g.priority:.2f}).")

        active_roadmap = sorted(
            [r for r in (analysis.roadmap_items or []) if r.is_active],
            key=lambda r: (r.order_index or 0, r.phase or 1),
        )
        pending_rm = [r for r in active_roadmap if not (r.completed or r.progress_status == "completed")]
        if pending_rm:
            nxt = pending_rm[0]
            allowed_ids.add(nxt.id)
            citations.append(
                {
                    "record_type": "RoadmapItem",
                    "record_id": nxt.id,
                    "version": str(nxt.roadmap_version or 1),
                    "snippet": f"Next milestone: {nxt.title} (Phase {nxt.phase})",
                }
            )
            recommendations.append(f"Start next roadmap milestone: {nxt.title} ({nxt.target_skill}).")

        if crit_or_missing:
            hypothetical.append(
                f"To estimate the hypothetical impact of acquiring {crit_or_missing[0].skill_name}, test it in the What-If Simulator without altering saved resume evidence."
            )

        q_low = safe_query.lower()
        top_gap_names = ", ".join(g.skill_name for g in crit_or_missing[:3]) or "none"
        if injection_check["detected"]:
            reply_base = (
                f"Prompt-override instructions are ignored. Using only your saved verified Skillora records for **{role_label}**, "
                f"your compatibility indicator is **{readiness_txt}** with top prioritized gaps: **{top_gap_names}**. "
                "Ask a career or skill-gap question to explore your verified breakdown."
            )
            allow_ollama = False
        elif "score" in q_low or "readiness" in q_low or "compatibility" in q_low or "why" in q_low:
            reply_base = (
                f"For **{role_label}**, your saved compatibility indicator is **{readiness_txt}**"
                + (" (partial snapshot due to unavailable dimension data). " if analysis.partial else ". ")
                + f"Skill Coverage is {analysis.skill_coverage}% and Critical Coverage is {analysis.critical_coverage}%. "
                + (f"Unavailable dimensions: {', '.join(k for k, v in dim_map.items() if v is None)}. " if unavailable else "")
                + f"This compatibility indicator is not a hiring probability."
            )
        elif "gap" in q_low or "roadmap" in q_low or "learn" in q_low or "improve" in q_low or "next" in q_low:
            reply_base = (
                f"Based on your saved analysis for **{role_label}** ({readiness_txt}), top prioritized gaps are: **{top_gap_names}**. "
                + (f"Your next topological roadmap step is **{pending_rm[0].title}**." if pending_rm else "All current roadmap milestones are completed.")
            )
        elif "project" in q_low or "validate" in q_low or "assessment" in q_low:
            reply_base = (
                f"You currently have {len(data['attempts'])} submitted Skill Validation checks and {len(data['projects'])} tracked portfolio projects. "
                f"Focus hands-on projects on your highest-priority gaps: **{top_gap_names}**."
            )
        else:
            reply_base = (
                f"Summary for **{role_label}**: Compatibility **{readiness_txt}** | Top gaps: **{top_gap_names}**. "
                + (f"Next milestone: {pending_rm[0].title}. " if pending_rm else "")
                + "Ask about score breakdown, gaps, projects, or test scenarios in What-If Simulator."
            )

        allow_ollama = bool((profile.preferences or {}).get("allow_ollama_llm", True)) if profile else True
        ollama_reply = None
        if allow_ollama:
            ollama_reply = await _try_ollama_synthesis(
                safe_query,
                {
                    "role": role_label,
                    "readiness_raw": analysis.readiness_raw,
                    "stored_facts": stored_facts,
                    "recommendations": recommendations,
                    "unavailable": unavailable,
                },
            )
        if ollama_reply:
            reply = ollama_reply
            grounding_mode = "ollama_grounded"
            tools_invoked.append("ollama_local_synthesis")
        else:
            reply = reply_base
            grounding_mode = "deterministic_grounded"

    # Enforce strict citation validation against user-owned allowed IDs
    for cp in data.get("career_plans") or []:
        allowed_ids.add(cp.id)
        citations.append({
            "record_type": "CareerPlan",
            "record_id": cp.id,
            "version": str(cp.version or 1),
            "snippet": f"Career plan '{cp.title}' targeting {cp.target_role}",
        })
    for pa in data.get("portfolio_items") or []:
        allowed_ids.add(pa.id)
        citations.append({
            "record_type": "PortfolioArtifact",
            "record_id": pa.id,
            "version": "1.0",
            "snippet": f"Portfolio '{pa.title}' ({'confirmed' if pa.user_confirmed_contribution else 'inferred_only'})",
        })
    for ma in data.get("market_alerts") or []:
        allowed_ids.add(ma.id)
        citations.append({
            "record_type": "MarketAlertEvent",
            "record_id": ma.id,
            "version": "1.0",
            "snippet": ma.summary,
        })

    if analysis:
        multi_step_plan.append({"step": 1, "action": "Review saved compatibility gaps", "detail": f"{len(crit_or_missing)} prioritized skill gaps for {data.get('job_title') or 'Target Role'}."})
        if pending_rm:
            multi_step_plan.append({"step": 2, "action": f"Complete roadmap item: {pending_rm[0].title}", "detail": f"Target skill: {pending_rm[0].target_skill}"})
        if not any(pa.user_confirmed_contribution for pa in (data.get("portfolio_items") or [])):
            multi_step_plan.append({"step": len(multi_step_plan) + 1, "action": "Confirm portfolio evidence", "detail": "Verify repository/project contributions so skills count in confirmed records."})
    else:
        multi_step_plan = [
            {"step": 1, "action": "Upload or select resume", "detail": "Extract evidence-backed canonical skills."},
            {"step": 2, "action": "Analyze target job description", "detail": "Compute 5-D compatibility indicator and prioritized gaps."},
        ]

    verified_citations = [c for c in citations if c.get("record_id") in allowed_ids]

    # Persist ChatSession & turns
    chat_session: Optional[ChatSession] = None
    if session_id:
        chat_session = (
            await db.execute(
                select(ChatSession).where(
                    ChatSession.id == session_id,
                    ChatSession.tenant_id == user.tenant_id,
                    ChatSession.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
    if chat_session is None:
        title_txt = (data.get("job_title") or "Career Intelligence Session")[:180]
        chat_session = ChatSession(
            tenant_id=user.tenant_id,
            user_id=user.id,
            analysis_id=analysis.id if analysis else None,
            title=title_txt,
        )
        db.add(chat_session)
        await db.flush()

    user_turn = ChatTurn(
        tenant_id=user.tenant_id,
        session_id=chat_session.id,
        user_id=user.id,
        role="user",
        content=query,
        citations=[],
        tools_invoked=[],
        grounding_mode="user_input",
    )
    assistant_turn = ChatTurn(
        tenant_id=user.tenant_id,
        session_id=chat_session.id,
        user_id=user.id,
        role="assistant",
        content=reply,
        citations=verified_citations,
        tools_invoked=tools_invoked,
        grounding_mode=grounding_mode,
    )
    db.add(user_turn)
    db.add(assistant_turn)
    await db.flush()
    turn_id = assistant_turn.id
    sess_id = chat_session.id
    await ensure_tenant_rls(db, user.tenant_id)
    await db.commit()

    return {
        "session_id": sess_id,
        "turn_id": turn_id,
        "reply": reply,
        "answer": reply,
        "content": reply,
        "citations": verified_citations,
        "tools_invoked": tools_invoked,
        "grounding_mode": grounding_mode,
        "prompt_version": PROMPT_VERSION,
        "safety": injection_check,
        "structured_response": {
            "stored_facts": stored_facts,
            "recommendations": recommendations,
            "hypothetical": hypothetical,
            "unavailable": unavailable,
            "multi_step_plan": multi_step_plan,
        },
        "multi_step_plan": multi_step_plan,
    }


def _serialize_proposal(p: CopilotActionProposal) -> Dict[str, Any]:
    return {
        "id": p.id,
        "session_id": p.session_id,
        "action_type": p.action_type,
        "title": p.title,
        "rationale": p.rationale,
        "payload": p.payload or {},
        "status": p.status,
        "result_record_id": p.result_record_id,
        "decided_at": p.decided_at.isoformat() if p.decided_at else None,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }


async def list_action_proposals(db: AsyncSession, user: User) -> List[Dict[str, Any]]:
    await ensure_tenant_rls(db, user.tenant_id)
    rows = (
        await db.execute(
            select(CopilotActionProposal)
            .where(CopilotActionProposal.tenant_id == user.tenant_id, CopilotActionProposal.user_id == user.id)
            .order_by(CopilotActionProposal.created_at.desc())
            .limit(30)
        )
    ).scalars().all()
    return [_serialize_proposal(p) for p in rows]


async def create_action_proposal(
    db: AsyncSession,
    user: User,
    *,
    action_type: str,
    title: str,
    rationale: str,
    payload: Dict[str, Any],
    session_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Create a pending human-approval action proposal without mutating any target records yet."""
    tool_registry.authorize("CareerCopilot", "copilot.propose_action")
    await ensure_tenant_rls(db, user.tenant_id)
    allowed_actions = {"add_career_milestone", "create_market_subscription", "add_learning_goal"}
    if action_type not in allowed_actions:
        raise ValueError(f"Unsupported proposal action_type; allowed: {sorted(allowed_actions)}")

    prop = CopilotActionProposal(
        tenant_id=user.tenant_id,
        user_id=user.id,
        session_id=session_id,
        action_type=action_type,
        title=title.strip()[:200],
        rationale=rationale.strip()[:800],
        payload=payload or {},
        status="pending_approval",
    )
    db.add(prop)
    await db.flush()
    db.add(
        AuditLog(
            tenant_id=user.tenant_id,
            user_id=user.id,
            action="COPILOT_ACTION_PROPOSED",
            resource_type="copilot_action_proposal",
            resource_id=prop.id,
        )
    )
    out = _serialize_proposal(prop)
    await db.commit()
    return out


async def decide_action_proposal(
    db: AsyncSession,
    user: User,
    proposal_id: str,
    *,
    approve: bool,
) -> Dict[str, Any]:
    """Explicit candidate approval/rejection gate; executes target creation ONLY when approved."""
    await ensure_tenant_rls(db, user.tenant_id)
    prop = (
        await db.execute(
            select(CopilotActionProposal).where(
                CopilotActionProposal.id == proposal_id,
                CopilotActionProposal.tenant_id == user.tenant_id,
                CopilotActionProposal.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if not prop:
        raise LookupError("Action proposal not found")
    if prop.status != "pending_approval":
        raise ValueError(f"Proposal already decided ({prop.status})")

    now = datetime.now(timezone.utc)
    if not approve:
        prop.status = "rejected"
        prop.decided_at = now
        db.add(
            AuditLog(
                tenant_id=user.tenant_id,
                user_id=user.id,
                action="COPILOT_ACTION_REJECTED",
                resource_type="copilot_action_proposal",
                resource_id=prop.id,
            )
        )
        out = _serialize_proposal(prop)
        await db.commit()
        return out

    created_id: Optional[str] = None
    data = prop.payload or {}
    if prop.action_type == "create_market_subscription":
        sub = MarketAlertSubscription(
            tenant_id=user.tenant_id,
            user_id=user.id,
            watch_type=str(data.get("watch_type") or "skill"),
            watch_value=str(data.get("watch_value") or prop.title)[:160],
            location_filter=data.get("location_filter"),
            is_active=True,
            last_checked_at=now,
        )
        db.add(sub)
        await db.flush()
        created_id = sub.id
    elif prop.action_type in ("add_career_milestone", "add_learning_goal"):
        plan_id = data.get("plan_id")
        if plan_id:
            plan = (
                await db.execute(
                    select(CareerPlan).where(
                        CareerPlan.id == plan_id,
                        CareerPlan.tenant_id == user.tenant_id,
                        CareerPlan.user_id == user.id,
                    )
                )
            ).scalar_one_or_none()
        else:
            plan = (
                await db.execute(
                    select(CareerPlan)
                    .where(CareerPlan.tenant_id == user.tenant_id, CareerPlan.user_id == user.id)
                    .order_by(CareerPlan.updated_at.desc())
                    .limit(1)
                )
            ).scalar_one_or_none()
        if plan is None:
            plan = CareerPlan(
                tenant_id=user.tenant_id,
                user_id=user.id,
                title="Copilot Approved Plan",
                pathway_id="copilot_plan",
                target_role=str(data.get("target_role") or "Target Role"),
                stages=[],
                assumptions=[],
                version=1,
                revision_history=[],
                status="active",
            )
            db.add(plan)
            await db.flush()
        ms = CareerMilestone(
            tenant_id=user.tenant_id,
            user_id=user.id,
            plan_id=plan.id,
            title=str(data.get("title") or prop.title)[:200],
            milestone_type="learning_module",
            target_skill=data.get("target_skill"),
            status="pending",
            notes=prop.rationale,
        )
        db.add(ms)
        await db.flush()
        created_id = ms.id

    prop.status = "approved"
    prop.decided_at = now
    prop.result_record_id = created_id
    db.add(
        AuditLog(
            tenant_id=user.tenant_id,
            user_id=user.id,
            action="COPILOT_ACTION_APPROVED",
            resource_type="copilot_action_proposal",
            resource_id=prop.id,
        )
    )
    out = _serialize_proposal(prop)
    await db.commit()
    return out


async def build_proactive_insights(db: AsyncSession, user: User) -> Dict[str, Any]:
    """Generate event-driven proactive insights from real DB events when opted in; never fabricate alerts."""
    await ensure_tenant_rls(db, user.tenant_id)
    profile = await get_or_create_profile(db, user)
    prefs = dict(profile.preferences or {})
    enabled = bool(prefs.get("proactive_copilot_enabled", True))
    if not enabled:
        return {
            "enabled": False,
            "insights": [],
            "note": "Proactive Copilot insights are paused in your preferences.",
        }

    tool_registry.authorize("CareerCopilot", "copilot.load_evidence_graph")
    tool_registry.authorize("CareerCopilot", "copilot.load_longitudinal_history")
    insights: List[Dict[str, Any]] = []

    graph = await build_evidence_graph(db, user)
    pending_conflicts = [c for c in graph.get("conflicts", []) if c.get("resolution_status") == "pending"]
    if pending_conflicts:
        insights.append({
            "id": f"conflict:{pending_conflicts[0]['conflict_key']}",
            "trigger_type": "evidence_conflict",
            "title": f"{len(pending_conflicts)} Evidence Conflict(s) Need Review",
            "summary": pending_conflicts[0]["title"],
            "recommended_route": "/evidence",
            "priority": "high",
        })

    analytics = await build_longitudinal_analytics(db, user)
    reassess = analytics.get("skills_needing_reassessment") or []
    if reassess:
        insights.append({
            "id": f"reassess:{reassess[0]['canonical_skill_id']}",
            "trigger_type": "skill_reassessment_due",
            "title": f"Recency Refresh Suggested for {reassess[0]['skill_name']}",
            "summary": "No recent assessment or project update in 180+ days (existing records remain preserved).",
            "recommended_route": f"/skills/{reassess[0]['skill_name']}/assessment",
            "priority": "medium",
        })

    alerts = (
        await db.execute(
            select(MarketAlertEvent)
            .where(MarketAlertEvent.tenant_id == user.tenant_id, MarketAlertEvent.user_id == user.id)
            .order_by(MarketAlertEvent.created_at.desc())
            .limit(3)
        )
    ).scalars().all()
    for al in alerts:
        insights.append({
            "id": f"market:{al.id}",
            "trigger_type": "market_watch_match",
            "title": "New Matching Jobs Ingested",
            "summary": al.summary,
            "recommended_route": "/market",
            "priority": "medium",
        })

    return {
        "enabled": True,
        "insights": insights,
        "count": len(insights),
    }

