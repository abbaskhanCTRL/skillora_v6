import uuid
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

class AgentEvent(BaseModel):
    sequence_number: int
    agent_name: str
    status: str  # running, complete, failed, skipped
    progress_pct: int
    duration_ms: int = 0
    message: str = ""
    details: Dict[str, Any] = Field(default_factory=dict)
    timestamp: str = ""

class AnalysisState(BaseModel):
    run_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default_tenant"
    user_id: str = "default_user"
    resume_id: Optional[str] = None
    job_id: Optional[str] = None

    # Input artifacts
    raw_resume_text: str = ""
    resume_sections: Dict[str, str] = Field(default_factory=dict)
    candidate_years: Optional[float] = None
    extraction_quality: float = 1.0

    # Skills & Evidence
    extracted_skills: List[Dict[str, Any]] = Field(default_factory=list)
    proficiencies: Dict[str, float] = Field(default_factory=dict)

    # Job requirements
    target_job_title: str = "Software Engineer"
    target_company: str = "Target Employer"
    job_description: str = ""
    job_years_required: Optional[float] = None
    job_requirements: List[Dict[str, Any]] = Field(default_factory=list)

    # 5-D Scores & Gaps
    scores: Dict[str, Any] = Field(default_factory=dict)
    gaps: List[Dict[str, Any]] = Field(default_factory=list)

    # Market & Career Insights
    market_insights: Dict[str, Any] = Field(default_factory=dict)
    recommendations: List[Dict[str, Any]] = Field(default_factory=list)
    roadmap: List[Dict[str, Any]] = Field(default_factory=list)

    # Explainability & Reports
    explanations: List[Dict[str, Any]] = Field(default_factory=list)
    report_summary: Dict[str, Any] = Field(default_factory=dict)

    # Validation
    validation_passed: bool = False
    validation_checks: List[Dict[str, Any]] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)

    # Pipeline Control & Trace
    events: List[AgentEvent] = Field(default_factory=list)
    current_agent: str = "Pending"
    terminal_status: str = "pending"  # pending, running, complete, partial, failed, cancelled
    config_version: str = "orchestrator-v2"
    cancelled: bool = False
    skipped_stages: List[str] = Field(default_factory=list)
    execution_trace: List[Dict[str, Any]] = Field(default_factory=list)
    collaboration_plan: Dict[str, Any] = Field(default_factory=dict)
    verification_summary: Dict[str, Any] = Field(default_factory=dict)
    human_intervention: Dict[str, Any] = Field(default_factory=dict)

