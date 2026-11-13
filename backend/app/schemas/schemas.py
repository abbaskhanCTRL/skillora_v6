from typing import Any, Dict, Generic, List, Optional, TypeVar, Union
from pydantic import BaseModel, Field
from datetime import datetime

T = TypeVar("T")

class ResponseEnvelope(BaseModel, Generic[T]):
    data: Optional[T] = None
    meta: Dict[str, Any] = Field(default_factory=dict)
    error: Optional[str] = None
    request_id: str = "req_default"

# Auth schemas
class AuthUserData(BaseModel):
    id: str
    email: str
    name: Optional[str] = None
    full_name: Optional[str] = None
    role: str
    tenant_id: Optional[str] = None
    created_at: Optional[str] = None
    is_active: bool = True

class UserRegisterRequest(BaseModel):
    email: str
    password: str
    name: Optional[str] = None
    full_name: Optional[str] = None
    role: Optional[str] = "candidate"
    tenant_name: Optional[str] = "Personal Workspace"

class UserLoginRequest(BaseModel):
    email: Optional[str] = None
    username: Optional[str] = None
    password: str

class RefreshTokenRequest(BaseModel):
    refresh_token: Optional[str] = None

class TokenResponse(BaseModel):
    access_token: str
    token: Optional[str] = None
    token_type: str = "bearer"
    refresh_token: Optional[str] = None
    user_id: Optional[str] = None
    tenant_id: Optional[str] = None
    role: str
    user: Optional[AuthUserData] = None
    data: Optional[Any] = None

class ApiKeyCreateRequest(BaseModel):
    name: str
    scopes: List[str] = ["*"]

class ApiKeyResponse(BaseModel):
    id: str
    name: str
    prefix: str
    full_key: Optional[str] = None
    secret: Optional[str] = None
    scopes: List[str] = []
    created_at: datetime
    last_used_at: Optional[datetime] = None
    is_revoked: bool

class UserResponse(BaseModel):
    id: str
    email: str
    name: Optional[str] = None
    tenant_id: str
    role: str
    is_active: bool
    created_at: Optional[datetime] = None

# Resume & Skills schemas
class CandidateSkillSchema(BaseModel):
    id: str
    skill_name: str
    canonical_id: str
    section: str
    sentence_text: Optional[str] = None
    confidence: float
    explicit: bool
    review_status: str
    self_proficiency: float

class ResumeResponse(BaseModel):
    id: str
    filename: str
    extraction_quality: float
    created_at: datetime
    skills: List[CandidateSkillSchema] = []
    parsed_sections: Dict[str, Any] = {}

class SkillReviewRequest(BaseModel):
    status: str  # confirmed, rejected, corrected
    corrected_skill_id: Optional[str] = None

class ProficiencyUpdateRequest(BaseModel):
    proficiency: float = Field(..., ge=0, le=100)

class BulkProficiencyRequest(BaseModel):
    proficiencies: Union[Dict[str, Any], List[Dict[str, Any]]]

# Job schemas
class JobRequirementSchema(BaseModel):
    skill_name: str
    canonical_id: str
    importance: str  # required, preferred, optional
    expected_level: float = 0.70
    evidence_snippet: Optional[str] = None

class JobCreateRequest(BaseModel):
    title: str
    company: str = "Target Employer"
    location: str = "Remote"
    seniority: str = "Mid-Level"
    years_required: Optional[float] = None
    country: Optional[str] = None
    employment_type: Optional[str] = None
    description: str
    is_public: bool = False

class JobResponse(BaseModel):
    id: str
    title: str
    company: str
    employer_name: Optional[str] = None
    location: str
    country: Optional[str] = None
    seniority: str
    employment_type: Optional[str] = None
    years_required: Optional[float] = None
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    salary_currency: Optional[str] = None
    salary_period: Optional[str] = None
    salary_source: Optional[str] = None
    url: Optional[str] = None
    external_id: Optional[str] = None
    description: str
    source: str
    data_provenance: Optional[str] = None
    is_public: bool
    is_active: bool = True
    posted_at: Optional[datetime] = None
    fetched_at: Optional[datetime] = None
    requirements: List[JobRequirementSchema] = []

# Analysis & Readiness schemas
class DimensionScore(BaseModel):
    value: Optional[float] = None
    status: str = "available"  # available, unavailable
    evidence_coverage: float = 1.0
    reason_codes: List[str] = []

class SkillGapSchema(BaseModel):
    skill_name: str
    importance: str
    required_level: float
    user_proficiency: float
    gap_size: float
    status: str  # MATCHED, PARTIAL, MISSING, CRITICAL
    is_critical: bool
    priority: float
    reason_code: str
    evidence_snippet: Optional[str] = None

class RoadmapItemSchema(BaseModel):
    phase: int
    phase_name: str
    title: str
    target_skill: str
    rationale: str
    prerequisites: List[str] = []
    resources: List[Dict[str, Any]] = []
    priority: float
    completed: bool = False

class AnalysisResponse(BaseModel):
    analysis_id: str
    scoring_version: str = "1.0"
    skill_coverage: DimensionScore
    critical_coverage: DimensionScore
    semantic_alignment: DimensionScore
    experience: DimensionScore
    market: DimensionScore
    weights: Dict[str, float]
    effective_weights: Dict[str, float]
    partial: bool
    readiness_raw: Optional[float]
    readiness_calibrated: Optional[float] = None
    evidence_quality: Dict[str, Any]
    score_interpretation: str = "job_compatibility_not_hiring_probability"
    disclaimer: str
    gaps: List[SkillGapSchema] = []
    roadmap: List[RoadmapItemSchema] = []

# Simulation schemas
class SkillOverride(BaseModel):
    skill_name: str
    proficiency: float = Field(..., ge=0, le=100)

class SimulationRequest(BaseModel):
    overrides: Optional[List[SkillOverride]] = None
    proficiencies: Optional[Dict[str, float]] = None
    acquired_skills: Optional[List[str]] = None
    scenario_name: Optional[str] = None


class SimulationResponse(BaseModel):
    current_readiness: Optional[float] = None
    simulated_readiness: Optional[float] = None
    delta: Optional[float] = None
    per_dimension_deltas: Dict[str, Optional[float]] = {}
    affected_skills: List[str] = []
    acquired_skills: List[str] = []
    newly_covered_requirements: List[str] = []
    remaining_gaps: List[str] = []
    assumptions: List[str] = []
    unavailable_dimensions: List[str] = []
    scoring_version: str = "1.0"
    top_impact_skills: List[Dict[str, Any]] = []
    hypothetical: bool = True
    overall_readiness: Optional[float] = None
    score: Optional[float] = None
    highest_impact_skill: Optional[str] = None
    dimensions: Optional[List[Dict[str, Any]]] = None
    illustrative: bool = True

# Chat & Copilot schemas
class ChatMessage(BaseModel):
    role: str  # user, assistant, system
    content: str

class ChatRequest(BaseModel):
    message: Optional[str] = None
    messages: Optional[List[ChatMessage]] = None
    analysis_id: Optional[str] = None

class Citation(BaseModel):
    record_type: str
    record_id: str
    version: str = "1.0"
    snippet: str

class ChatResponse(BaseModel):
    reply: str
    answer: Optional[str] = None
    content: Optional[str] = None
    citations: List[Any] = []
    data: Optional[Any] = None

# Manual Job Analysis Schema
class ManualJobRequest(BaseModel):
    description: str
    title: Optional[str] = "Analyzed Role Description"
    company: Optional[str] = None


# Task A: Persistent Candidate Profile & Preferences
class ProfileSkillInput(BaseModel):
    canonical_skill_id: Optional[str] = None
    skill_name: str
    proficiency: Optional[float] = Field(default=None, ge=0, le=5)
    source: str = "user_confirmed"
    notes: Optional[str] = None


class ProfileEntryInput(BaseModel):
    title: Optional[str] = None
    role: Optional[str] = None
    organization: Optional[str] = None
    company: Optional[str] = None
    degree: Optional[str] = None
    institution: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    dates: Optional[str] = None
    period: Optional[str] = None
    duration: Optional[str] = None
    year: Optional[str] = None
    description: Optional[str] = None
    years: Optional[float] = Field(default=None, ge=0, le=60)
    source: str = "user_confirmed"


class CandidateProfileUpdateRequest(BaseModel):
    display_name: Optional[str] = None
    headline: Optional[str] = None
    career_summary: Optional[str] = None
    target_role: Optional[str] = None
    target_career_path: Optional[str] = None
    preferred_locations: Optional[List[str]] = None
    preferred_employment_type: Optional[str] = None
    career_interests: Optional[List[str]] = None
    experience_years: Optional[float] = Field(default=None, ge=0, le=60)
    experience_entries: Optional[List[ProfileEntryInput]] = None
    education_entries: Optional[List[ProfileEntryInput]] = None
    user_confirmed_skills: Optional[List[ProfileSkillInput]] = None
    selected_resume_id: Optional[str] = None
    preferences: Optional[Dict[str, Any]] = None
    change_note: Optional[str] = None


class UserPreferencesUpdateRequest(BaseModel):
    target_weekly_hours: Optional[int] = Field(default=None, ge=1, le=80)
    learning_style: Optional[str] = None
    ai_copilot_enabled: Optional[bool] = None
    proactive_copilot_enabled: Optional[bool] = None
    allow_ollama_llm: Optional[bool] = None
    email_digest: Optional[bool] = None
    show_confidence_warnings: Optional[bool] = None


