# ADR-003: Controlled Orchestrator with Typed ToolRegistry, Bounded Retries & Explicit Cancellation

- **Status:** Accepted (2026-11-12)
- **Context:** Phase 4's `MultiAgentOrchestrator` executed a fixed 10-step linear loop without a centralized tool schema/permission boundary, per-stage timeouts or bounded retries, conditional stage skipping, cancellation support, or persisted execution trace summaries on `AgentRun`.
- **Decision:** Introduce a typed `ToolRegistry` (`backend/app/agents/tool_registry.py`) declaring allowed agent/copilot read-only tools and input bounds, wrap each agent execution in bounded `asyncio.wait_for` timeout + retry with jittered backoff for transient failures, support conditional stage skipping (when prerequisites already exist or optional stages degrade), support explicit cooperative cancellation via `AgentRun.cancelled` / `POST /agents/cancel/{run_id}`, and persist non-PII `execution_trace` + `config_version` on `AgentRun`.
- **Consequences:**
  - Improved resilience under partial timeouts and transparent auditability in Workspace UI and Admin metrics without removing real agent autonomy where scoped.
  - Critical stages (`ResumeAgent`, `SkillAgent`, `JobAgent`, `GapAgent`, `ValidationAgent`) still halt cleanly if invalid/empty inputs prevent valid 5-D scoring.

