import sys
import asyncio

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

import json
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from app.core.config import settings
from app.core.database import Base, sync_engine, check_database_readiness
from app.core.observability import RequestTelemetryMiddleware, register_exception_handlers
from app.core.seed import seed_demo_accounts
from app.agents.orchestrator import orchestrator
from app.api.v1.auth import router as auth_router
from app.api.v1.resumes import router as resumes_router
from app.api.v1.jobs import router as jobs_router
from app.api.v1.analyses import router as analyses_router, scenarios_router
from app.api.v1.agents import router as agents_router, consume_ws_ticket
from app.api.v1.chat import router as chat_router
from app.api.v1.reports import router as reports_router
from app.api.v1.outcomes import router as outcomes_router
from app.api.v1.health import router as health_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.gaps import router as gaps_router
from app.api.v1.market import router as market_router
from app.api.v1.recommendations import router as recommendations_router
from app.api.v1.roadmaps import router as roadmaps_router
from app.api.v1.settings import router as settings_router
from app.api.v1.admin import router as admin_router
from app.api.v1.skills import router as skills_router
from app.api.v1.profile import router as profile_router
from app.api.v1.projects import router as projects_router
from app.api.v1.passport import router as passport_router
from app.api.v1.notifications import router as notifications_router
from app.api.v1.recruiter import shares_router, recruiter_router
from app.api.v1.feedback import router as feedback_router
from app.api.v1.evidence import router as evidence_router
from app.api.v1.strategy import router as strategy_router
from app.api.v1.resources import router as resources_router
from app.api.v1.portfolio import router as portfolio_router
from app.api.v1.integrations import router as integrations_router
from app.api.v1.analytics import router as analytics_router
from app.api.v1.institutions import router as institutions_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    db_ok, db_status = await check_database_readiness(timeout_seconds=settings.DB_CONNECT_TIMEOUT)
    app.state.db_ready = db_ok
    app.state.db_error = None if db_ok else db_status

    if db_ok:
        if settings.AUTO_CREATE_TABLES:
            await asyncio.wait_for(
                asyncio.to_thread(Base.metadata.create_all, bind=sync_engine),
                timeout=float(settings.DB_CONNECT_TIMEOUT + 5),
            )
            print(f"[{settings.APP_NAME}] Database schema verified.")
        if settings.SEED_DEMO_DATA:
            await asyncio.wait_for(
                asyncio.to_thread(seed_demo_accounts),
                timeout=float(settings.DB_CONNECT_TIMEOUT + 5),
            )
        print(f"[{settings.APP_NAME}] PostgreSQL connected; startup completed.")
    else:
        print(
            f"[{settings.APP_NAME}] WARNING: PostgreSQL unavailable on startup ({db_status}). "
            f"/health/ready will report 503 until PostgreSQL is reachable and credentials succeed."
        )
    yield
    print(f"[{settings.APP_NAME}] Shutdown completed.")

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="Explainable Multi-Agent AI System for Skill-Gap Detection and Workforce Intelligence",
    lifespan=lifespan,
)

register_exception_handlers(app)
app.add_middleware(RequestTelemetryMiddleware)

# CORS setup
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3001",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount API V1 routers
api_prefix = settings.API_V1_STR
app.include_router(health_router)
app.include_router(health_router, prefix=api_prefix)
app.include_router(auth_router, prefix=api_prefix)
app.include_router(resumes_router, prefix=api_prefix)
app.include_router(jobs_router, prefix=api_prefix)
app.include_router(analyses_router, prefix=api_prefix)
app.include_router(scenarios_router, prefix=api_prefix)
app.include_router(agents_router, prefix=api_prefix)
app.include_router(chat_router, prefix=api_prefix)
app.include_router(reports_router, prefix=api_prefix)
app.include_router(outcomes_router, prefix=api_prefix)
app.include_router(dashboard_router, prefix=api_prefix)
app.include_router(gaps_router, prefix=api_prefix)
app.include_router(market_router, prefix=api_prefix)
app.include_router(recommendations_router, prefix=api_prefix)
app.include_router(roadmaps_router, prefix=api_prefix)
app.include_router(settings_router, prefix=api_prefix)
app.include_router(admin_router, prefix=api_prefix)
app.include_router(skills_router, prefix=api_prefix)
app.include_router(profile_router, prefix=api_prefix)
app.include_router(projects_router, prefix=api_prefix)
app.include_router(passport_router, prefix=api_prefix)
app.include_router(notifications_router, prefix=api_prefix)
app.include_router(shares_router, prefix=api_prefix)
app.include_router(recruiter_router, prefix=api_prefix)
app.include_router(feedback_router, prefix=api_prefix)
app.include_router(evidence_router, prefix=api_prefix)
app.include_router(strategy_router, prefix=api_prefix)
app.include_router(resources_router, prefix=api_prefix)
app.include_router(portfolio_router, prefix=api_prefix)
app.include_router(integrations_router, prefix=api_prefix)
app.include_router(analytics_router, prefix=api_prefix)
app.include_router(institutions_router, prefix=api_prefix)

# WebSocket Real-Time Agent Stream
@app.websocket("/ws/agents/{run_id}")
async def agent_stream_ws(
    websocket: WebSocket,
    run_id: str,
    ticket: str = Query(None)
):
    from sqlalchemy import select, text
    from app.core.database import AsyncSessionLocal
    from app.models.models import AgentRun, AgentRunEvent
    from app.api.v1.agents import AGENT_INDEX_BY_NAME, _normalize_agent_status

    raw_ticket = ticket or websocket.query_params.get("ticket")
    auth_ctx = consume_ws_ticket(raw_ticket, run_id)
    if not auth_ctx:
        await websocket.close(code=1008)
        return

    await websocket.accept()

    queue: asyncio.Queue = asyncio.Queue()

    async def event_callback(event):
        if isinstance(event, dict):
            payload = dict(event)
        else:
            payload = event.model_dump()
        for sensitive_key in ("email", "raw_text", "password"):
            payload.pop(sensitive_key, None)
        await queue.put(payload)

    def _format_ws_agent_frame(ev_data: dict) -> dict:
        agent_name = ev_data.get("agent_name")
        norm_status = _normalize_agent_status(ev_data.get("status"))
        progress = int(ev_data.get("progress_pct") or 0)
        return {
            "type": "agent_event",
            "status": norm_status,
            "current_agent": agent_name,
            "agent": agent_name,
            "agent_name": agent_name,
            "agent_index": AGENT_INDEX_BY_NAME.get(agent_name or "", 0),
            "progress": progress,
            "duration_ms": int(ev_data.get("duration_ms") or 0),
            "message": ev_data.get("message") or (ev_data.get("details") or {}).get("message"),
            "data": ev_data,
        }

    # Subscribe BEFORE replaying DB events so no event is missed in the handoff
    orchestrator.subscribe(run_id, event_callback)
    replayed_seq: set[int] = set()

    try:
        await websocket.send_json({
            "type": "connected",
            "run_id": run_id,
            "message": "Connected to Skillora 10-Agent Live Stream",
        })

        # Replay persisted events + inspect terminal status from PostgreSQL
        run_terminal = None
        async with AsyncSessionLocal() as db:
            await db.execute(
                text("SELECT set_config('app.current_tenant', :tid, false)"),
                {"tid": str(auth_ctx["tenant_id"])},
            )
            res_run = await db.execute(
                select(AgentRun).where(
                    AgentRun.id == run_id,
                    AgentRun.user_id == auth_ctx["user_id"],
                    AgentRun.tenant_id == auth_ctx["tenant_id"],
                )
            )
            run_row = res_run.scalar_one_or_none()

            res_ev = await db.execute(
                select(AgentRunEvent)
                .where(
                    AgentRunEvent.job_id == run_id,
                    AgentRunEvent.tenant_id == auth_ctx["tenant_id"],
                )
                .order_by(AgentRunEvent.sequence_number.asc())
            )
            for db_ev in res_ev.scalars().all():
                replayed_seq.add(int(db_ev.sequence_number or 0))
                ev_dict = {
                    "sequence_number": db_ev.sequence_number,
                    "agent_name": db_ev.agent_name,
                    "status": db_ev.status,
                    "progress_pct": db_ev.progress_pct,
                    "duration_ms": db_ev.duration_ms,
                    "details": db_ev.details or {},
                    "message": (db_ev.details or {}).get("message") if isinstance(db_ev.details, dict) else None,
                    "timestamp": db_ev.created_at.isoformat() if db_ev.created_at else "",
                }
                await websocket.send_json(_format_ws_agent_frame(ev_dict))

            if run_row and run_row.status in ("completed", "partial", "failed"):
                run_terminal = run_row

        if run_terminal is not None:
            if run_terminal.status == "failed":
                await websocket.send_json({
                    "type": "error",
                    "status": "failed",
                    "run_id": run_id,
                    "current_agent": run_terminal.current_agent,
                    "progress": int(run_terminal.progress_pct or 0),
                    "error": run_terminal.error_message or "Agent run failed.",
                })
            else:
                await websocket.send_json({
                    "type": "done",
                    "status": run_terminal.status,
                    "run_id": run_id,
                    "analysis_id": run_terminal.analysis_id,
                    "current_agent": run_terminal.current_agent or "ValidationAgent",
                    "agent_index": 9,
                    "progress": 100,
                    "warnings": run_terminal.warnings or [],
                    "message": "All 10 Agents Completed",
                })
            return

        while True:
            try:
                item = await asyncio.wait_for(queue.get(), timeout=20.0)
                if item.get("type") in ("done", "error"):
                    await websocket.send_json(item)
                    break

                seq_no = item.get("sequence_number")
                if seq_no is not None and int(seq_no) in replayed_seq:
                    continue
                if seq_no is not None:
                    replayed_seq.add(int(seq_no))

                await websocket.send_json(_format_ws_agent_frame(item))
            except asyncio.TimeoutError:
                await websocket.send_json({"type": "ping"})

    except WebSocketDisconnect:
        pass
    finally:
        orchestrator.unsubscribe(run_id, event_callback)

@app.get("/")
async def root():
    return {
        "app": settings.APP_NAME,
        "version": settings.VERSION,
        "docs_url": "/docs",
        "api_v1": settings.API_V1_STR,
        "disclaimer": settings.DISCLAIMER_TEXT,
    }

