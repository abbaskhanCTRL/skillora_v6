import asyncio
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
import jwt
import structlog
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text
from sqlalchemy.orm import selectinload
from app.core.config import settings
from app.core.database import AsyncSessionLocal, get_db
from app.core.dependencies import get_current_user
from app.core.security import decode_token
from app.agents.orchestrator import orchestrator
from app.agents.state import AgentEvent, AnalysisState
from app.agents.tool_registry import tool_registry
from app.core.lineage import ORCHESTRATOR_VERSION
from app.models.models import User, AgentRun, AgentRunEvent, Analysis, Resume, Job, utc_now
from app.schemas.schemas import ResponseEnvelope

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/agents", tags=["Agents"])

# Single-use expiring WebSocket ticket store (TTL 30s)
_WS_TICKET_TTL_SECONDS = 30
_ws_tickets: Dict[str, Dict[str, Any]] = {}
_background_tasks: Dict[str, asyncio.Task[Any]] = {}

# Derived directly from the canonical orchestrator 10-agent registry
AGENT_PIPELINE = orchestrator.get_agent_definitions()
AGENT_INDEX_BY_NAME: Dict[str, int] = {
    meta["name"]: idx for idx, meta in enumerate(AGENT_PIPELINE)
}


class AgentRunReq(BaseModel):
    resume_id: Optional[str] = None
    job_id: Optional[str] = None
    source: Optional[str] = None


def _normalize_agent_status(raw_status: Optional[str]) -> str:
    s = (raw_status or "pending").lower()
    if s in ("complete", "completed", "succeeded", "done"):
        return "completed"
    if s in ("failed", "error"):
        return "failed"
    if s == "partial":
        return "partial"
    if s in ("cancelled", "canceled"):
        return "cancelled"
    if s == "running":
        return "running"
    return "pending"


async def verify_run_ownership(
    run_id: str,
    user_id: str,
    tenant_id: str,
    db: AsyncSession,
) -> bool:
    """Verifies that `run_id` belongs strictly to the requesting user and tenant."""
    in_mem_owner = orchestrator.get_run_owner(run_id)
    if in_mem_owner is not None:
        return (
            in_mem_owner.get("user_id") == user_id
            and in_mem_owner.get("tenant_id") == tenant_id
        )

    res_run = await db.execute(
        select(AgentRun.user_id, AgentRun.tenant_id).where(AgentRun.id == run_id)
    )
    run_row = res_run.fetchone()
    if run_row is not None:
        return run_row[0] == user_id and run_row[1] == tenant_id

    res_analysis = await db.execute(
        select(Analysis.user_id, Analysis.tenant_id).where(Analysis.id == run_id)
    )
    analysis_row = res_analysis.fetchone()
    if analysis_row is not None:
        return analysis_row[0] == user_id and analysis_row[1] == tenant_id

    return False


def consume_ws_ticket(ticket: Optional[str], run_id: str) -> Optional[Dict[str, str]]:
    """Validates a signed short-lived WebSocket ticket and consumes it (single-use)."""
    if not ticket:
        return None
    now_ts = time.time()
    expired = [k for k, v in _ws_tickets.items() if now_ts > v.get("exp", 0)]
    for k in expired:
        _ws_tickets.pop(k, None)

    payload = decode_token(ticket.strip())
    if not payload or payload.get("token_type") != "ws_ticket":
        return None
    jti = payload.get("jti")
    sub = payload.get("sub")
    tenant_id = payload.get("tenant_id")
    token_run_id = payload.get("run_id")
    if not jti or not sub or not tenant_id or token_run_id != run_id:
        return None

    stored = _ws_tickets.pop(jti, None)
    if not stored or now_ts > stored.get("exp", 0):
        return None
    if (
        stored.get("run_id") != run_id
        or stored.get("user_id") != sub
        or stored.get("tenant_id") != tenant_id
    ):
        return None

    return {"user_id": sub, "tenant_id": tenant_id, "run_id": run_id}


async def _record_run_failure(
    db: AsyncSession,
    run_row: AgentRun,
    agent_name: str,
    error_message: str,
    seq: int = 1,
) -> None:
    """Persists a terminal failure state on AgentRun, writes an event row, and notifies WS clients."""
    agent_states = dict(run_row.agent_states or {})
    agent_states[agent_name] = {
        "status": "failed",
        "progress": 0,
        "duration_ms": 0,
        "message": error_message,
    }
    run_row.status = "failed"
    run_row.current_agent = agent_name
    run_row.error_message = error_message
    run_row.agent_states = agent_states
    run_row.completed_at = utc_now()

    fail_ev = AgentRunEvent(
        tenant_id=run_row.tenant_id,
        job_id=run_row.id,
        sequence_number=seq,
        agent_name=agent_name,
        status="failed",
        duration_ms=0,
        progress_pct=run_row.progress_pct or 0,
        details={"message": error_message},
    )
    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, true)"),
        {"tid": str(run_row.tenant_id)},
    )
    db.add(fail_ev)
    await db.commit()

    await orchestrator.emit_control_frame(
        run_row.id,
        {
            "type": "error",
            "status": "failed",
            "run_id": run_row.id,
            "current_agent": agent_name,
            "agent_index": AGENT_INDEX_BY_NAME.get(agent_name, 0),
            "progress": run_row.progress_pct or 0,
            "error": error_message,
            "message": error_message,
        },
    )


async def _execute_agent_run_background(
    run_id: str,
    user_id: str,
    tenant_id: str,
    resume_id: Optional[str],
    job_id: Optional[str],
) -> None:
    """Runs the 10-agent pipeline asynchronously and persists each event + final Analysis in PostgreSQL."""
    from app.ml.extractor import estimate_candidate_years
    from app.services.market_service import compute_skill_demand_context
    from app.services.pipeline_service import (
        find_best_matching_job_id,
        persist_analysis_from_state,
    )

    try:
        async with AsyncSessionLocal() as db:
            async def commit_and_rearm():
                await db.commit()
                await db.execute(
                    text("SELECT set_config('app.current_tenant', :tid, false)"),
                    {"tid": str(tenant_id)},
                )

            await db.execute(
                text("SELECT set_config('app.current_tenant', :tid, false)"),
                {"tid": str(tenant_id)},
            )
            res_run = await db.execute(select(AgentRun).where(AgentRun.id == run_id))
            run_row = res_run.scalar_one_or_none()
            if run_row is None:
                return

            run_row.status = "running"
            run_row.current_agent = AGENT_PIPELINE[0]["name"]
            await commit_and_rearm()

            # 1. Load Resume
            if not resume_id:
                await _record_run_failure(
                    db,
                    run_row,
                    "ResumeAgent",
                    "No uploaded resume found. Upload a resume before running the multi-agent pipeline.",
                )
                return

            res_resume = await db.execute(
                select(Resume)
                .where(Resume.id == resume_id, Resume.user_id == user_id)
                .options(selectinload(Resume.skills))
            )
            resume = res_resume.scalar_one_or_none()
            if resume is None:
                await _record_run_failure(db, run_row, "ResumeAgent", "Resume not found for candidate.")
                return

            # 2. Load or select target Job
            cand_skills = [s.skill_name for s in resume.skills if s.review_status != "rejected"]
            resolved_job_id = job_id
            if not resolved_job_id:
                resolved_job_id = await find_best_matching_job_id(
                    cand_skills, db, tenant_id=tenant_id
                )

            if not resolved_job_id:
                await _record_run_failure(
                    db,
                    run_row,
                    "JobAgent",
                    "No target job found in PostgreSQL for analysis.",
                )
                return

            res_job = await db.execute(
                select(Job)
                .where(Job.id == resolved_job_id)
                .options(selectinload(Job.requirements))
            )
            job = res_job.scalar_one_or_none()
            if job is None:
                await _record_run_failure(db, run_row, "JobAgent", "Target job not found.")
                return

            run_row.job_id = job.id
            await commit_and_rearm()

            # 3. Assemble real state
            extracted_skills_data = [
                {
                    "skill_name": s.skill_name,
                    "canonical_id": s.canonical_id,
                    "section": s.section,
                    "sentence_text": s.sentence_text,
                    "span_start": s.span_start,
                    "span_end": s.span_end,
                    "extraction_method": s.extraction_method,
                    "confidence": s.confidence,
                    "explicit": s.explicit,
                    "review_status": s.review_status,
                    "self_proficiency": s.self_proficiency,
                }
                for s in resume.skills
                if s.review_status != "rejected"
            ]
            proficiencies_data = {s.skill_name: s.self_proficiency for s in resume.skills}
            job_requirements_data = [
                {
                    "skill_name": r.skill_name,
                    "canonical_id": r.canonical_id,
                    "importance": r.importance,
                    "expected_level": r.expected_level,
                    "evidence_snippet": r.evidence_snippet or f"Required by {job.title}",
                }
                for r in job.requirements
            ]
            market_ctx = await compute_skill_demand_context(db, role_query=job.title)
            cand_years = estimate_candidate_years(resume.raw_text, resume.parsed_sections or {})

            state = AnalysisState(
                run_id=run_id,
                tenant_id=tenant_id,
                user_id=user_id,
                resume_id=resume.id,
                job_id=job.id,
                raw_resume_text=resume.raw_text,
                resume_sections=resume.parsed_sections or {},
                candidate_years=cand_years,
                extraction_quality=resume.extraction_quality or 1.0,
                extracted_skills=extracted_skills_data,
                proficiencies=proficiencies_data,
                target_job_title=job.title,
                target_company=job.company,
                job_description=job.description,
                job_years_required=job.years_required,
                job_requirements=job_requirements_data,
                market_insights=market_ctx,
            )

            async def _persist_event(ev: AgentEvent) -> None:
                await db.execute(
                    text("SELECT set_config('app.current_tenant', :tid, true)"),
                    {"tid": str(tenant_id)},
                )
                db_ev = AgentRunEvent(
                    tenant_id=tenant_id,
                    job_id=run_id,
                    sequence_number=ev.sequence_number,
                    agent_name=ev.agent_name,
                    status=ev.status,
                    duration_ms=ev.duration_ms,
                    progress_pct=ev.progress_pct,
                    details=ev.details or {"message": ev.message},
                )
                db.add(db_ev)

                agent_states = dict(run_row.agent_states or {})
                agent_states[ev.agent_name] = {
                    "status": _normalize_agent_status(ev.status),
                    "progress": ev.progress_pct,
                    "duration_ms": ev.duration_ms,
                    "message": ev.message,
                }
                run_row.agent_states = agent_states
                run_row.current_agent = ev.agent_name
                run_row.progress_pct = max(int(run_row.progress_pct or 0), int(ev.progress_pct or 0))
                await commit_and_rearm()

            # 4. Execute the 10-agent orchestrator asynchronously
            final_state = await orchestrator.run_pipeline(state, on_event=_persist_event)

            await db.execute(
                text("SELECT set_config('app.current_tenant', :tid, true)"),
                {"tid": str(tenant_id)},
            )
            if final_state.terminal_status == "cancelled":
                run_row.status = "cancelled"
                run_row.cancelled = True
                run_row.warnings = list(final_state.warnings or [])
                run_row.execution_trace = {"stages": list(final_state.execution_trace), "skipped_stages": list(final_state.skipped_stages)}
                run_row.completed_at = utc_now()
                await db.commit()
                await orchestrator.emit_control_frame(
                    run_id,
                    {
                        "type": "error",
                        "status": "cancelled",
                        "run_id": run_id,
                        "current_agent": final_state.current_agent,
                        "progress": run_row.progress_pct,
                        "error": "Agent run cancelled by user.",
                        "message": "Agent run cancelled by user.",
                    },
                )
                return

            if final_state.terminal_status == "failed":
                err_msg = (
                    final_state.warnings[-1]
                    if final_state.warnings
                    else f"{final_state.current_agent or 'Pipeline'} failed."
                )
                run_row.status = "failed"
                run_row.error_message = err_msg
                run_row.warnings = list(final_state.warnings or [])
                run_row.execution_trace = {"stages": list(final_state.execution_trace), "skipped_stages": list(final_state.skipped_stages)}
                run_row.completed_at = utc_now()
                from app.services.notification_service import create_notification

                await create_notification(
                    db,
                    user_id=user_id,
                    tenant_id=tenant_id,
                    notification_type="agent_run_failed",
                    title="Agent Pipeline Failed",
                    message=f"Multi-agent run stopped at {final_state.current_agent or 'pipeline'}: {err_msg}",
                    resource_type="agent_run",
                    resource_id=run_id,
                    dedup_key=f"agent_run:{run_id}:failed",
                    metadata={"href": "/agents", "status": "failed"},
                )
                await db.commit()
                await orchestrator.emit_control_frame(
                    run_id,
                    {
                        "type": "error",
                        "status": "failed",
                        "run_id": run_id,
                        "current_agent": final_state.current_agent,
                        "agent_index": AGENT_INDEX_BY_NAME.get(final_state.current_agent or "", 0),
                        "progress": run_row.progress_pct,
                        "error": err_msg,
                        "message": err_msg,
                    },
                )
                return

            analysis = persist_analysis_from_state(
                db=db,
                final_state=final_state,
                tenant_id=tenant_id,
                user_id=user_id,
                resume_id=resume.id,
                job_id=job.id,
            )
            run_row.analysis_id = analysis.id
            run_row.status = "partial" if final_state.terminal_status == "partial" else "completed"
            run_row.progress_pct = 100
            run_row.warnings = list(final_state.warnings or [])
            run_row.config_version = final_state.config_version or ORCHESTRATOR_VERSION
            run_row.execution_trace = {"stages": list(final_state.execution_trace), "skipped_stages": list(final_state.skipped_stages)}
            run_row.collaboration_plan = dict(final_state.collaboration_plan or {})
            run_row.verification_summary = dict(final_state.verification_summary or {})
            run_row.approval_status = "pending_review" if not final_state.validation_passed else "auto_verified"
            run_row.completed_at = utc_now()
            from app.services.notification_service import create_notification

            await create_notification(
                db,
                user_id=user_id,
                tenant_id=tenant_id,
                notification_type="agent_run_completed",
                title="10-Agent Compatibility Analysis Ready",
                message=f"Readiness indicator computed at {round(analysis.readiness_raw or 0.0)}% for '{job.title}'.",
                resource_type="analysis",
                resource_id=analysis.id,
                dedup_key=f"agent_run:{run_id}:{run_row.status}",
                metadata={"href": "/compatibility", "analysis_id": analysis.id},
            )
            await db.commit()

            await orchestrator.emit_control_frame(
                run_id,
                {
                    "type": "done",
                    "status": run_row.status,
                    "run_id": run_id,
                    "analysis_id": analysis.id,
                    "current_agent": "ValidationAgent",
                    "agent_index": len(AGENT_PIPELINE) - 1,
                    "progress": 100,
                    "warnings": run_row.warnings,
                    "message": "All 10 Agents Completed",
                },
            )
    except Exception as exc:
        logger.exception("background_agent_run_crashed", run_id=run_id, error=str(exc))
        try:
            async with AsyncSessionLocal() as db_err:
                await db_err.execute(
                    text("SELECT set_config('app.current_tenant', :tid, false)"),
                    {"tid": str(tenant_id)},
                )
                res_err = await db_err.execute(select(AgentRun).where(AgentRun.id == run_id))
                run_err = res_err.scalar_one_or_none()
                if run_err and run_err.status not in ("completed", "partial", "failed"):
                    await _record_run_failure(
                        db_err,
                        run_err,
                        run_err.current_agent or "ResumeAgent",
                        str(exc),
                    )
        except Exception:
            logger.exception("background_agent_run_error_recovery_failed", run_id=run_id)


@router.post("/run")
async def start_agent_run(
    payload: Optional[AgentRunReq] = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    resolved_resume_id: Optional[str] = None
    if payload and payload.resume_id:
        res_r = await db.execute(
            select(Resume.id).where(
                Resume.id == payload.resume_id,
                Resume.user_id == user.id,
                Resume.tenant_id == user.tenant_id,
            )
        )
        resolved_resume_id = res_r.scalar_one_or_none()
        if not resolved_resume_id:
            raise HTTPException(status_code=404, detail="Resume not found")
    else:
        res_latest = await db.execute(
            select(Resume.id)
            .where(Resume.user_id == user.id, Resume.tenant_id == user.tenant_id)
            .order_by(Resume.created_at.desc())
            .limit(1)
        )
        resolved_resume_id = res_latest.scalar_one_or_none()

    resolved_job_id: Optional[str] = None
    if payload and payload.job_id:
        res_j = await db.execute(
            select(Job.id).where(
                Job.id == payload.job_id,
                (Job.tenant_id == user.tenant_id) | (Job.is_public == True),
            )
        )
        resolved_job_id = res_j.scalar_one_or_none()
        if not resolved_job_id:
            raise HTTPException(status_code=404, detail="Job not found")

    run_id = f"run-{uuid.uuid4().hex[:8]}"
    initial_agent_states = {
        meta["name"]: {"status": "pending", "progress": 0, "duration_ms": 0}
        for meta in AGENT_PIPELINE
    }
    agent_run = AgentRun(
        id=run_id,
        tenant_id=user.tenant_id,
        user_id=user.id,
        resume_id=resolved_resume_id,
        job_id=resolved_job_id,
        status="pending",
        current_agent=None,
        progress_pct=0,
        warnings=[],
        agent_states=initial_agent_states,
    )
    db.add(agent_run)
    await db.commit()

    orchestrator.register_run(run_id, user.id, user.tenant_id)
    task = asyncio.create_task(
        _execute_agent_run_background(
            run_id=run_id,
            user_id=user.id,
            tenant_id=user.tenant_id,
            resume_id=resolved_resume_id,
            job_id=resolved_job_id,
        )
    )
    _background_tasks[run_id] = task
    task.add_done_callback(lambda _t, rid=run_id: _background_tasks.pop(rid, None))

    return {
        "job_id": run_id,
        "run_id": run_id,
        "status": "pending",
        "resume_id": resolved_resume_id,
        "target_job_id": resolved_job_id,
    }


@router.get("/status/{run_id}")
async def get_agent_status(
    run_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    if not await verify_run_ownership(run_id, user.id, user.tenant_id, db):
        raise HTTPException(status_code=404, detail="Agent run not found")

    res_run = await db.execute(
        select(AgentRun).where(
            AgentRun.id == run_id,
            AgentRun.user_id == user.id,
            AgentRun.tenant_id == user.tenant_id,
        )
    )
    run_row = res_run.scalar_one_or_none()

    stmt = (
        select(AgentRunEvent)
        .where(
            AgentRunEvent.job_id == run_id,
            AgentRunEvent.tenant_id == user.tenant_id,
        )
        .order_by(AgentRunEvent.sequence_number.asc())
    )
    res = await db.execute(stmt)
    events = res.scalars().all()

    latest_event_by_agent: Dict[str, AgentRunEvent] = {}
    for ev in events:
        latest_event_by_agent[ev.agent_name] = ev

    stored_states = (run_row.agent_states if run_row and run_row.agent_states else {}) or {}

    agents_list: List[Dict[str, Any]] = []
    for meta in AGENT_PIPELINE:
        name = meta["name"]
        matching_event = latest_event_by_agent.get(name)
        stored = stored_states.get(name, {}) if isinstance(stored_states.get(name), dict) else {}

        if matching_event is not None:
            a_status = _normalize_agent_status(matching_event.status)
            a_progress = int(matching_event.progress_pct or 0)
            a_dur = int(matching_event.duration_ms or 0)
        elif stored:
            a_status = _normalize_agent_status(stored.get("status"))
            a_progress = int(stored.get("progress") or 0)
            a_dur = int(stored.get("duration_ms") or 0)
        else:
            a_status = "pending"
            a_progress = 0
            a_dur = 0

        agents_list.append({
            "name": name,
            "description": meta["description"],
            "status": a_status,
            "progress": a_progress,
            "duration_ms": a_dur,
        })

    if run_row is not None:
        overall_status = run_row.status
        overall_progress = int(run_row.progress_pct or 0)
        current_agent = run_row.current_agent
        error_msg = run_row.error_message
        warnings = list(run_row.warnings or [])
        analysis_id = run_row.analysis_id
    else:
        # Fallback for legacy analysis IDs recorded only in AgentRunEvent
        completed_count = sum(1 for a in agents_list if a["status"] == "completed")
        has_failure = any(a["status"] == "failed" for a in agents_list)
        if has_failure:
            overall_status = "failed"
        elif events and completed_count == len(agents_list):
            overall_status = "completed"
        elif events:
            overall_status = "running"
        else:
            overall_status = "pending"
        overall_progress = (
            100
            if overall_status == "completed"
            else (events[-1].progress_pct if events else 0)
        )
        current_agent = events[-1].agent_name if events else None
        error_msg = None
        warnings = []
        analysis_id = run_id if overall_status == "completed" else None

    if current_agent and current_agent in AGENT_INDEX_BY_NAME:
        agent_index = AGENT_INDEX_BY_NAME[current_agent]
    else:
        completed_or_running = [
            idx for idx, a in enumerate(agents_list) if a["status"] != "pending"
        ]
        agent_index = max(completed_or_running) if completed_or_running else 0

    return {
        "job_id": run_id,
        "run_id": run_id,
        "status": overall_status,
        "progress": overall_progress,
        "agent_index": agent_index,
        "current_agent": current_agent,
        "agent": current_agent,
        "error": error_msg,
        "warnings": warnings,
        "analysis_id": analysis_id,
        "config_version": getattr(run_row, "config_version", ORCHESTRATOR_VERSION) if run_row else ORCHESTRATOR_VERSION,
        "execution_trace": getattr(run_row, "execution_trace", None) if run_row else None,
        "agents": agents_list,
        "data": agents_list,
    }


@router.post("/cancel/{run_id}")
async def cancel_agent_run(
    run_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    if not await verify_run_ownership(run_id, user.id, user.tenant_id, db):
        raise HTTPException(status_code=404, detail="Agent run not found")

    res = await db.execute(
        select(AgentRun).where(
            AgentRun.id == run_id,
            AgentRun.user_id == user.id,
            AgentRun.tenant_id == user.tenant_id,
        )
    )
    run_row = res.scalar_one_or_none()
    if run_row is None:
        raise HTTPException(status_code=404, detail="Agent run not found")

    orchestrator.cancel_run(run_id)
    if run_row.status in ("pending", "running"):
        run_row.cancelled = True
        run_row.status = "cancelled"
        run_row.completed_at = utc_now()
        await db.commit()

    return {
        "run_id": run_id,
        "status": run_row.status,
        "cancelled": bool(run_row.cancelled or orchestrator.is_cancelled(run_id)),
    }


@router.get("/tools")
async def list_registered_tools(user: User = Depends(get_current_user)) -> Dict[str, Any]:
    """Read-only view of centralized ToolRegistry policies governing agent & Copilot tools."""
    return {"config_version": ORCHESTRATOR_VERSION, "tools": tool_registry.list_tools()}


class AgentInterventionRequest(BaseModel):
    action: str  # approve, reject, request_clarification, correct
    note: Optional[str] = None
    corrections: Optional[Dict[str, Any]] = None


@router.get("/runs/{run_id}/collaboration")
async def get_run_collaboration_trace(
    run_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Return structured 10-agent collaboration plan, verification gate results, and human review state."""
    await db.execute(text("SELECT set_config('app.current_tenant', :tid, true)"), {"tid": str(user.tenant_id)})
    run_row = (
        await db.execute(
            select(AgentRun).where(
                AgentRun.id == run_id,
                AgentRun.tenant_id == user.tenant_id,
                AgentRun.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if not run_row:
        raise HTTPException(status_code=404, detail="Agent run not found")
    return {
        "run_id": run_row.id,
        "status": run_row.status,
        "approval_status": run_row.approval_status or "not_required",
        "collaboration_plan": run_row.collaboration_plan or {
            "orchestration_mode": "controlled_state_graph_v6",
            "total_agents": len(AGENT_PIPELINE),
            "stages": AGENT_PIPELINE,
        },
        "verification_summary": run_row.verification_summary or {},
        "execution_trace": run_row.execution_trace or {},
        "warnings": run_row.warnings or [],
    }


@router.post("/runs/{run_id}/intervene")
async def intervene_agent_run(
    run_id: str,
    req: AgentInterventionRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Human-in-the-loop approval, rejection, clarification request, or correction on an agent run."""
    allowed = {"approve", "reject", "request_clarification", "correct"}
    act = req.action.strip().lower()
    if act not in allowed:
        raise HTTPException(status_code=422, detail=f"Action must be one of: {', '.join(sorted(allowed))}")

    await db.execute(text("SELECT set_config('app.current_tenant', :tid, true)"), {"tid": str(user.tenant_id)})
    run_row = (
        await db.execute(
            select(AgentRun).where(
                AgentRun.id == run_id,
                AgentRun.tenant_id == user.tenant_id,
                AgentRun.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if not run_row:
        raise HTTPException(status_code=404, detail="Agent run not found")

    status_map = {
        "approve": "approved",
        "reject": "rejected",
        "request_clarification": "clarification_requested",
        "correct": "corrected",
    }
    run_row.approval_status = status_map[act]
    summary = dict(run_row.verification_summary or {})
    interventions = list(summary.get("human_interventions") or [])
    interventions.append({
        "action": act,
        "note": (req.note or "").strip() or None,
        "corrections": req.corrections or {},
        "recorded_at": datetime.now(timezone.utc).isoformat(),
    })
    summary["human_interventions"] = interventions
    run_row.verification_summary = summary

    from app.models.models import AuditLog

    db.add(
        AuditLog(
            tenant_id=user.tenant_id,
            user_id=user.id,
            action=f"AGENT_RUN_{status_map[act].upper()}",
            resource_type="agent_run",
            resource_id=run_row.id,
        )
    )
    out = {
        "run_id": run_row.id,
        "approval_status": run_row.approval_status,
        "verification_summary": run_row.verification_summary,
    }
    await db.commit()
    return out

@router.post("/{run_id}/ws-ticket", response_model=ResponseEnvelope[Dict[str, Any]])
async def create_ws_ticket(
    run_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not await verify_run_ownership(run_id, user.id, user.tenant_id, db):
        raise HTTPException(status_code=404, detail="Agent run not found")

    now_dt = datetime.now(timezone.utc)
    now_ts = now_dt.timestamp()
    expired = [k for k, v in _ws_tickets.items() if now_ts > v.get("exp", 0)]
    for k in expired:
        _ws_tickets.pop(k, None)

    jti = secrets.token_urlsafe(16)
    exp_dt = now_dt + timedelta(seconds=_WS_TICKET_TTL_SECONDS)
    _ws_tickets[jti] = {
        "run_id": run_id,
        "user_id": user.id,
        "tenant_id": user.tenant_id,
        "exp": exp_dt.timestamp(),
    }
    ticket = jwt.encode(
        {
            "token_type": "ws_ticket",
            "sub": user.id,
            "tenant_id": user.tenant_id,
            "run_id": run_id,
            "jti": jti,
            "iat": int(now_ts),
            "exp": int(exp_dt.timestamp()),
        },
        settings.JWT_SECRET,
        algorithm=settings.JWT_ALGORITHM,
    )
    return ResponseEnvelope(
        data={
            "ticket": ticket,
            "expires_in": _WS_TICKET_TTL_SECONDS,
            "ws_url": f"/ws/agents/{run_id}?ticket={ticket}",
        }
    )

