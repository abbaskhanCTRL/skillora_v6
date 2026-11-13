"""Typed Tool Registry & Governance Policies for SKILLORA Multi-Agent Orchestrator and Copilot."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, FrozenSet, List, Optional


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    scope: str  # "read_only" | "compute"
    timeout_seconds: float
    max_retries: int
    allowed_agents: FrozenSet[str] = field(default_factory=frozenset)


class ToolPermissionError(PermissionError):
    """Raised cleanly if an agent attempts to call an unregistered or unauthorized tool."""


class ToolRegistry:
    """Centralized, auditable registry of deterministic and read-only tools."""

    def __init__(self) -> None:
        self._tools: Dict[str, ToolSpec] = {
            "resume.split_sections": ToolSpec(
                name="resume.split_sections",
                description="Segment resume text into canonical sections without network I/O.",
                scope="compute",
                timeout_seconds=5.0,
                max_retries=0,
                allowed_agents=frozenset({"ResumeAgent", "SkillAgent"}),
            ),
            "resume.estimate_years": ToolSpec(
                name="resume.estimate_years",
                description="Estimate years of experience strictly from explicit resume dates/phrases.",
                scope="compute",
                timeout_seconds=5.0,
                max_retries=0,
                allowed_agents=frozenset({"ResumeAgent"}),
            ),
            "skill.extract_evidence": ToolSpec(
                name="skill.extract_evidence",
                description="Extract skills with span offsets and canonical taxonomy mapping.",
                scope="compute",
                timeout_seconds=8.0,
                max_retries=1,
                allowed_agents=frozenset({"SkillAgent"}),
            ),
            "job.extract_requirements": ToolSpec(
                name="job.extract_requirements",
                description="Decompose job description into structured canonical requirements.",
                scope="compute",
                timeout_seconds=8.0,
                max_retries=1,
                allowed_agents=frozenset({"JobAgent"}),
            ),
            "scoring.compute_5d": ToolSpec(
                name="scoring.compute_5d",
                description="Deterministic spec-locked 5-D compatibility engine for decision support.",
                scope="compute",
                timeout_seconds=10.0,
                max_retries=0,
                allowed_agents=frozenset({"GapAgent", "RecommendationAgent", "ValidationAgent"}),
            ),
            "market.holt_forecast": ToolSpec(
                name="market.holt_forecast",
                description="Chronological Holt linear demand forecasting (>= 4 valid periods required).",
                scope="compute",
                timeout_seconds=5.0,
                max_retries=1,
                allowed_agents=frozenset({"MarketAgent"}),
            ),
            "roadmap.topological_plan": ToolSpec(
                name="roadmap.topological_plan",
                description="Kahn DAG prerequisite ordering for learning milestones.",
                scope="compute",
                timeout_seconds=5.0,
                max_retries=0,
                allowed_agents=frozenset({"LearningRoadmapAgent"}),
            ),
            "explainability.build_cards": ToolSpec(
                name="explainability.build_cards",
                description="Generate dimension-level explanations and gap priority rationale.",
                scope="compute",
                timeout_seconds=5.0,
                max_retries=0,
                allowed_agents=frozenset({"ExplainabilityAgent", "ReportAgent"}),
            ),
            "copilot.load_user_context": ToolSpec(
                name="copilot.load_user_context",
                description="Read-only tenant/user-scoped DB lookup for Copilot grounding.",
                scope="read_only",
                timeout_seconds=5.0,
                max_retries=1,
                allowed_agents=frozenset({"CareerCopilot"}),
            ),
            "copilot.load_evidence_graph": ToolSpec(
                name="copilot.load_evidence_graph",
                description="Read-only lookup of user evidence graph conflicts and freshness alerts.",
                scope="read_only",
                timeout_seconds=5.0,
                max_retries=0,
                allowed_agents=frozenset({"CareerCopilot"}),
            ),
            "copilot.load_longitudinal_history": ToolSpec(
                name="copilot.load_longitudinal_history",
                description="Read-only lookup of skill timeline progression and reassessment flags.",
                scope="read_only",
                timeout_seconds=5.0,
                max_retries=0,
                allowed_agents=frozenset({"CareerCopilot"}),
            ),
            "copilot.load_career_strategy": ToolSpec(
                name="copilot.load_career_strategy",
                description="Read-only lookup of saved career plans and milestones.",
                scope="read_only",
                timeout_seconds=5.0,
                max_retries=0,
                allowed_agents=frozenset({"CareerCopilot"}),
            ),
            "copilot.load_portfolio_summary": ToolSpec(
                name="copilot.load_portfolio_summary",
                description="Read-only lookup of submitted and confirmed portfolio artifacts.",
                scope="read_only",
                timeout_seconds=5.0,
                max_retries=0,
                allowed_agents=frozenset({"CareerCopilot"}),
            ),
            "copilot.load_market_watchlist": ToolSpec(
                name="copilot.load_market_watchlist",
                description="Read-only lookup of market alert subscriptions and newly ingested job events.",
                scope="read_only",
                timeout_seconds=5.0,
                max_retries=0,
                allowed_agents=frozenset({"CareerCopilot"}),
            ),
            "copilot.propose_action": ToolSpec(
                name="copilot.propose_action",
                description="Create human-approval-gated action proposal (never mutates target records without approval).",
                scope="compute",
                timeout_seconds=5.0,
                max_retries=0,
                allowed_agents=frozenset({"CareerCopilot"}),
            ),
            "validation.verify_pipeline": ToolSpec(
                name="validation.verify_pipeline",
                description="Verify 5-D weights, score bounds, zero-credit ceiling, and downstream gap/roadmap consistency.",
                scope="compute",
                timeout_seconds=5.0,
                max_retries=0,
                allowed_agents=frozenset({"ValidationAgent"}),
            ),
        }

    def list_tools(self) -> List[Dict[str, object]]:
        return [
            {
                "name": t.name,
                "description": t.description,
                "scope": t.scope,
                "timeout_seconds": t.timeout_seconds,
                "max_retries": t.max_retries,
                "allowed_agents": sorted(t.allowed_agents),
            }
            for t in self._tools.values()
        ]

    def get(self, tool_name: str) -> Optional[ToolSpec]:
        return self._tools.get(tool_name)

    def authorize(self, agent_name: str, tool_name: str) -> ToolSpec:
        spec = self._tools.get(tool_name)
        if spec is None:
            raise ToolPermissionError(f"Tool '{tool_name}' is not registered in ToolRegistry.")
        if agent_name not in spec.allowed_agents:
            raise ToolPermissionError(
                f"Agent '{agent_name}' is not authorized to invoke tool '{tool_name}'."
            )
        return spec

    def tools_for_agent(self, agent_name: str) -> List[str]:
        return sorted(
            spec.name for spec in self._tools.values() if agent_name in spec.allowed_agents
        )


tool_registry = ToolRegistry()
