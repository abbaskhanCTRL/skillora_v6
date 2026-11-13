import asyncio
import time
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Set
from app.agents.state import AnalysisState, AgentEvent
from app.agents.tool_registry import tool_registry
from app.core.lineage import ORCHESTRATOR_VERSION
from app.core.observability import record_agent_run
from app.agents.agents import (
    ResumeAgent,
    SkillAgent,
    JobAgent,
    GapAgent,
    MarketAgent,
    RecommendationAgent,
    LearningRoadmapAgent,
    ExplainabilityAgent,
    ReportAgent,
    ValidationAgent,
)

CRITICAL_AGENTS = {"ResumeAgent", "SkillAgent", "JobAgent", "GapAgent", "ValidationAgent"}
OPTIONAL_AGENTS = {
    "MarketAgent",
    "RecommendationAgent",
    "LearningRoadmapAgent",
    "ExplainabilityAgent",
    "ReportAgent",
}
AGENT_EXECUTION_ROLES = {
    "ResumeAgent": "perception",
    "SkillAgent": "perception",
    "JobAgent": "perception",
    "GapAgent": "scoring",
    "MarketAgent": "intelligence",
    "RecommendationAgent": "intelligence",
    "LearningRoadmapAgent": "intelligence",
    "ExplainabilityAgent": "explanation",
    "ReportAgent": "explanation",
    "ValidationAgent": "verification",
}


class MultiAgentOrchestrator:
    """
    Control Plane state graph orchestrator.
    Coordinates the 10 distinct AI Agents with typed tool authorization, bounded timeouts,
    transient retries, cooperative cancellation, conditional skipping, and execution traces.
    """

    def __init__(self):
        # The 10 ordered AI Agents
        self.agents = [
            (ResumeAgent(), 10),
            (SkillAgent(), 20),
            (JobAgent(), 30),
            (GapAgent(), 45),
            (MarketAgent(), 55),
            (RecommendationAgent(), 65),
            (LearningRoadmapAgent(), 75),
            (ExplainabilityAgent(), 85),
            (ReportAgent(), 92),
            (ValidationAgent(), 100),
        ]
        self._listeners: Dict[str, List[Callable[[Any], Any]]] = {}
        self._run_owners: Dict[str, Dict[str, str]] = {}
        self._cancelled_runs: Set[str] = set()

    def get_agent_definitions(self) -> List[Dict[str, Any]]:
        """Canonical 10-agent registry metadata aligned across pipeline, status API, and UI."""
        return [
            {
                "name": agent.name,
                "role": agent.role,
                "execution_role": AGENT_EXECUTION_ROLES.get(agent.name, "intelligence"),
                "description": agent.role,
                "critical": agent.name in CRITICAL_AGENTS,
                "progress_target": progress_target,
                "allowed_tools": tool_registry.tools_for_agent(agent.name),
            }
            for agent, progress_target in self.agents
        ]

    def register_run(self, run_id: str, user_id: str, tenant_id: str) -> None:
        """Records owner and tenant bindings for an active or recently started run."""
        self._run_owners[run_id] = {"user_id": user_id, "tenant_id": tenant_id}
        self._cancelled_runs.discard(run_id)

    def cancel_run(self, run_id: str) -> None:
        """Requests cooperative cancellation before the next agent stage begins."""
        self._cancelled_runs.add(run_id)

    def is_cancelled(self, run_id: str) -> bool:
        return run_id in self._cancelled_runs

    def get_run_owner(self, run_id: str) -> Optional[Dict[str, str]]:
        return self._run_owners.get(run_id)

    def subscribe(self, run_id: str, callback: Callable[[AgentEvent], Any]):
        """Registers a listener for live WebSocket event streaming."""
        if run_id not in self._listeners:
            self._listeners[run_id] = []
        self._listeners[run_id].append(callback)

    def unsubscribe(self, run_id: str, callback: Callable[[AgentEvent], Any]):
        if run_id in self._listeners and callback in self._listeners[run_id]:
            self._listeners[run_id].remove(callback)

    async def emit_control_frame(self, run_id: str, frame: Dict[str, Any]) -> None:
        """Broadcasts a terminal or control frame (done/error) to active WS listeners."""
        callbacks = list(self._listeners.get(run_id, []))
        for cb in callbacks:
            try:
                if asyncio.iscoroutinefunction(cb):
                    await cb(frame)
                else:
                    cb(frame)
            except Exception as listener_exc:
                import structlog
                structlog.get_logger().warning("websocket_subscriber_failed", error=str(listener_exc))

    async def _emit_event(
        self,
        state: AnalysisState,
        event: AgentEvent,
        on_event: Optional[Callable[[AgentEvent], Any]] = None,
    ):
        """Records event in state, calls optional persistence hook, and notifies WS subscribers."""
        state.events.append(event)
        if on_event is not None:
            if asyncio.iscoroutinefunction(on_event):
                await on_event(event)
            else:
                on_event(event)

        callbacks = list(self._listeners.get(state.run_id, []))
        for cb in callbacks:
            try:
                if asyncio.iscoroutinefunction(cb):
                    await cb(event)
                else:
                    cb(event)
            except Exception as listener_exc:
                import structlog
                structlog.get_logger().warning("websocket_subscriber_failed", error=str(listener_exc))

    def _check_conditional_skip(self, agent_name: str, state: AnalysisState) -> Optional[str]:
        """Skips redundant pre-populated stages cleanly while keeping audit trace explicit."""
        if agent_name == "ResumeAgent" and state.resume_sections and state.candidate_years is not None:
            return "preparsed_resume_sections_reused"
        if agent_name == "SkillAgent" and state.extracted_skills:
            return "preextracted_candidate_skills_reused"
        if agent_name == "JobAgent" and state.job_requirements:
            return "preparsed_job_requirements_reused"
        return None

    async def run_pipeline(
        self,
        state: AnalysisState,
        on_event: Optional[Callable[[AgentEvent], Any]] = None,
        timeout_per_agent_s: float = 12.0,
        max_retries: int = 1,
    ) -> AnalysisState:
        """
        Executes the multi-agent graph with per-stage timeout, bounded transient retries,
        conditional skip checks, cooperative cancellation, and structured execution trace.
        """
        state.terminal_status = "running"
        state.config_version = ORCHESTRATOR_VERSION
        state.execution_trace = []
        state.skipped_stages = []
        state.collaboration_plan = {
            "orchestration_mode": "controlled_state_graph_v6",
            "total_agents": len(self.agents),
            "verification_gate": "ValidationAgent",
            "stages": [
                {
                    "sequence": idx + 1,
                    "agent": ag.name,
                    "execution_role": AGENT_EXECUTION_ROLES.get(ag.name, "intelligence"),
                    "critical": ag.name in CRITICAL_AGENTS,
                    "tools": tool_registry.tools_for_agent(ag.name),
                }
                for idx, (ag, _) in enumerate(self.agents)
            ],
        }
        self.register_run(state.run_id, state.user_id, state.tenant_id)
        seq = 1
        optional_failures: List[str] = []

        for agent, progress_target in self.agents:
            if self.is_cancelled(state.run_id) or state.cancelled:
                state.cancelled = True
                state.terminal_status = "cancelled"
                state.warnings = list(state.warnings or []) + [
                    f"Pipeline cancelled cleanly before {agent.name}."
                ]
                record_agent_run("cancelled")
                return state

            state.current_agent = agent.name
            t_start = time.perf_counter()
            tools_used = tool_registry.tools_for_agent(agent.name)

            # 1. Emit START event
            start_event = AgentEvent(
                sequence_number=seq,
                agent_name=agent.name,
                status="running",
                progress_pct=max(1, progress_target - 5),
                message=f"{agent.name} started ({agent.role})",
                timestamp=datetime.now(timezone.utc).isoformat(),
            )
            await self._emit_event(state, start_event, on_event=on_event)
            seq += 1

            skip_reason = self._check_conditional_skip(agent.name, state)
            if skip_reason:
                duration_ms = int((time.perf_counter() - t_start) * 1000)
                state.skipped_stages.append(agent.name)
                state.execution_trace.append({
                    "agent": agent.name,
                    "status": "skipped_reused",
                    "duration_ms": duration_ms,
                    "retries": 0,
                    "tools_used": tools_used,
                    "skipped_reason": skip_reason,
                })
                complete_event = AgentEvent(
                    sequence_number=seq,
                    agent_name=agent.name,
                    status="complete",
                    progress_pct=progress_target,
                    duration_ms=duration_ms,
                    message=f"{agent.name} completed (reused validated state: {skip_reason})",
                    details={
                        "message": f"{agent.name} reused validated state ({skip_reason})",
                        "skipped_reason": skip_reason,
                        "tools_used": tools_used,
                    },
                    timestamp=datetime.now(timezone.utc).isoformat(),
                )
                await self._emit_event(state, complete_event, on_event=on_event)
                seq += 1
                continue

            # 2. Execute agent with timeout & bounded retry for non-deterministic errors
            attempts = 0
            last_exc: Optional[BaseException] = None
            patch: Optional[Dict[str, Any]] = None
            while attempts <= max_retries:
                try:
                    patch = await asyncio.wait_for(agent.execute(state), timeout=timeout_per_agent_s)
                    last_exc = None
                    break
                except ValueError as val_exc:
                    last_exc = val_exc
                    break
                except Exception as exc:
                    last_exc = exc
                    attempts += 1
                    if attempts <= max_retries:
                        await asyncio.sleep(0.05 * attempts)

            duration_ms = int((time.perf_counter() - t_start) * 1000)

            if last_exc is None and patch is not None:
                for k, v in patch.items():
                    if hasattr(state, k):
                        setattr(state, k, v)

                state.execution_trace.append({
                    "agent": agent.name,
                    "status": "complete",
                    "duration_ms": duration_ms,
                    "retries": attempts,
                    "tools_used": tools_used,
                    "skipped_reason": None,
                })

                complete_event = AgentEvent(
                    sequence_number=seq,
                    agent_name=agent.name,
                    status="complete",
                    progress_pct=progress_target,
                    duration_ms=duration_ms,
                    message=f"{agent.name} completed successfully in {duration_ms}ms",
                    details={
                        "message": f"{agent.name} completed successfully in {duration_ms}ms",
                        "outputs": {k: str(type(v).__name__) for k, v in patch.items()},
                        "tools_used": tools_used,
                        "retries": attempts,
                    },
                    timestamp=datetime.now(timezone.utc).isoformat(),
                )
                await self._emit_event(state, complete_event, on_event=on_event)
                seq += 1
            else:
                err_text = str(last_exc) if last_exc else "Unknown agent execution failure"
                state.execution_trace.append({
                    "agent": agent.name,
                    "status": "failed",
                    "duration_ms": duration_ms,
                    "retries": attempts,
                    "tools_used": tools_used,
                    "error": err_text[:200],
                })
                fail_event = AgentEvent(
                    sequence_number=seq,
                    agent_name=agent.name,
                    status="failed",
                    progress_pct=progress_target,
                    duration_ms=duration_ms,
                    message=f"{agent.name} encountered error: {err_text}",
                    details={"message": f"{agent.name} encountered error: {err_text}", "retries": attempts},
                    timestamp=datetime.now(timezone.utc).isoformat(),
                )
                await self._emit_event(state, fail_event, on_event=on_event)
                seq += 1

                if agent.name in CRITICAL_AGENTS:
                    state.warnings = list(state.warnings or []) + [f"{agent.name} failed: {err_text}"]
                    state.terminal_status = "failed"
                    record_agent_run("failed")
                    return state

                optional_failures.append(agent.name)
                state.warnings = list(state.warnings or []) + [
                    f"Optional {agent.name} skipped due to error: {err_text}"
                ]

        state.terminal_status = "partial" if optional_failures else "complete"
        record_agent_run(state.terminal_status)
        return state


orchestrator = MultiAgentOrchestrator()
