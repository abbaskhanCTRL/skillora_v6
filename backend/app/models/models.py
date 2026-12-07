import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Column,
    String,
    Float,
    Integer,
    Boolean,
    DateTime,
    Text,
    ForeignKey,
    JSON,
    Index,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import relationship
from sqlalchemy.types import UserDefinedType
from app.core.database import Base
from app.core.pii import PgpEncryptedText


class PgVector384(UserDefinedType):
    """Lightweight PostgreSQL pgvector(384) column type without external Python driver deps."""

    cache_ok = True

    def __init__(self, dim: int = 384):
        self.dim = dim

    def get_col_spec(self, **kw) -> str:
        return f"vector({self.dim})"

    def bind_processor(self, dialect):
        def process(value):
            if value is None:
                return None
            if isinstance(value, str):
                return value
            return "[" + ",".join(f"{float(v):.6f}" for v in value) + "]"
        return process

    def result_processor(self, dialect, coltype):
        def process(value):
            if value is None:
                return None
            if isinstance(value, (list, tuple)):
                return [float(x) for x in value]
            s = str(value).strip()
            if s.startswith("[") and s.endswith("]"):
                inner = s[1:-1].strip()
                if not inner:
                    return []
                return [float(x) for x in inner.split(",")]
            return None
        return process

def generate_uuid() -> str:
    return str(uuid.uuid4())

def utc_now() -> datetime:
    return datetime.now(timezone.utc)

class Tenant(Base):
    __tablename__ = "tenants"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(100), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now)

class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    email = Column(PgpEncryptedText(), nullable=False)
    email_blind_index = Column(String(64), nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), default="candidate")  # candidate, recruiter, admin
    is_active = Column(Boolean, default=True)
    deletion_requested_at = Column(DateTime(timezone=True), nullable=True)
    deleted_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now)

class Skill(Base):
    __tablename__ = "skills"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(100), nullable=False, unique=True, index=True)
    canonical_id = Column(String(100), nullable=False, unique=True, index=True)
    category = Column(String(50), default="technology")
    aliases = Column(JSON, default=list)
    prerequisites = Column(JSON, default=list)
    related = Column(JSON, default=list)
    external_ids = Column(JSON, default=dict)  # ESCO, O*NET
    description = Column(Text, nullable=True)

class MarketTrend(Base):
    __tablename__ = "market_trends"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    skill_name = Column(String(100), nullable=False, index=True)
    target_role = Column(String(100), nullable=False, index=True)
    posting_frequency = Column(Float, default=0.0)
    centrality = Column(Float, default=0.0)
    demand_velocity = Column(Float, default=0.0)
    salary_band = Column(JSON, default=dict)
    forecast_quarters = Column(JSON, default=list)
    sample_size = Column(Integer, default=0)
    observation_count = Column(Integer, default=0)
    data_provenance = Column(String(40), nullable=True, default="historical")
    snapshot_id = Column(String(64), nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now)


class CareerRole(Base):
    __tablename__ = "career_roles"

    id = Column(String(64), primary_key=True, default=generate_uuid)
    title = Column(String(150), nullable=False, unique=True, index=True)
    normalized_title = Column(String(150), nullable=False, index=True)
    slug = Column(String(150), nullable=False, unique=True, index=True)
    industry = Column(String(100), nullable=False, index=True)
    domain = Column(String(100), nullable=False, index=True)
    role_family = Column(String(100), nullable=False, index=True)
    specialization = Column(String(100), nullable=True)
    experience_level = Column(String(50), default="Mid-Level")
    description = Column(Text, nullable=True)
    source = Column(String(50), default="Skillora Curated")
    source_code = Column(String(50), nullable=True)
    region = Column(String(50), default="Global")
    is_active = Column(Boolean, default=True, index=True)
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now)

    aliases = relationship("CareerRoleAlias", back_populates="role", cascade="all, delete-orphan", lazy="selectin")
    requirements = relationship("CareerRoleRequirement", back_populates="role", cascade="all, delete-orphan", lazy="selectin")


class CareerRoleAlias(Base):
    __tablename__ = "career_role_aliases"

    id = Column(String(64), primary_key=True, default=generate_uuid)
    role_id = Column(String(64), ForeignKey("career_roles.id", ondelete="CASCADE"), nullable=False, index=True)
    alias_title = Column(String(150), nullable=False, index=True)
    normalized_alias = Column(String(150), nullable=False, index=True)
    region = Column(String(50), default="Global")
    is_primary = Column(Boolean, default=False)

    role = relationship("CareerRole", back_populates="aliases")


class CareerRoleRequirement(Base):
    __tablename__ = "career_role_requirements"

    id = Column(String(64), primary_key=True, default=generate_uuid)
    role_id = Column(String(64), ForeignKey("career_roles.id", ondelete="CASCADE"), nullable=False, index=True)
    skill_name = Column(String(100), nullable=False, index=True)
    canonical_skill_id = Column(String(100), nullable=True, index=True)
    importance = Column(String(30), default="required")
    expected_level = Column(Float, default=0.70)
    min_years = Column(Float, nullable=True)
    weight = Column(Float, default=1.0)

    role = relationship("CareerRole", back_populates="requirements")

class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        Index(
            "ix_jobs_source_external_id_unique",
            "source",
            "external_id",
            unique=True,
            postgresql_where=text("external_id IS NOT NULL"),
        ),
        Index(
            "ix_jobs_public_fingerprint_unique",
            "fingerprint",
            unique=True,
            postgresql_where=text("tenant_id IS NULL AND fingerprint IS NOT NULL"),
        ),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), nullable=True, index=True)  # Null = public job
    title = Column(String(200), nullable=False, index=True)
    company = Column(String(200), nullable=False)
    employer_name = Column(String(200), nullable=True)
    location = Column(String(200), default="Remote")
    country = Column(String(80), nullable=True, index=True)
    seniority = Column(String(50), default="Mid-Level")
    employment_type = Column(String(60), nullable=True)
    years_required = Column(Float, nullable=True, default=None)
    salary_min = Column(Float, nullable=True)
    salary_max = Column(Float, nullable=True)
    salary_currency = Column(String(10), nullable=True)
    salary_period = Column(String(20), nullable=True)
    salary_source = Column(String(60), nullable=True)
    url = Column(String(1024), nullable=True)
    external_id = Column(String(160), nullable=True)
    fingerprint = Column(String(64), nullable=True, index=True)
    description = Column(Text, nullable=False)
    source = Column(String(50), default="manual_paste")
    data_provenance = Column(String(40), nullable=False, default="manual", server_default="manual")
    ingestion_metadata = Column(JSON, nullable=True, default=dict)
    is_public = Column(Boolean, default=False)
    is_active = Column(Boolean, nullable=False, default=True, server_default=text("true"))
    posted_at = Column(DateTime(timezone=True), nullable=True, index=True)
    fetched_at = Column(DateTime(timezone=True), nullable=True)
    last_verified_at = Column(DateTime(timezone=True), nullable=True)
    embedding = Column(PgVector384(384), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now)

    requirements = relationship("JobRequirement", back_populates="job", cascade="all, delete-orphan")

class JobRequirement(Base):
    __tablename__ = "job_requirements"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    job_id = Column(String(36), ForeignKey("jobs.id"), nullable=False, index=True)
    tenant_id = Column(String(36), nullable=True, index=True)
    skill_name = Column(String(100), nullable=False)
    canonical_id = Column(String(100), nullable=False)
    importance = Column(String(20), default="required")  # required, preferred, optional
    expected_level = Column(Float, default=0.70)
    evidence_snippet = Column(Text, nullable=True)
    is_inferred = Column(Boolean, default=False)

    job = relationship("Job", back_populates="requirements")

class Resume(Base):
    __tablename__ = "resumes"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    filename = Column(String(255), nullable=False)
    file_path = Column(String(512), nullable=False)
    raw_text = Column(PgpEncryptedText(), nullable=False)
    parsed_sections = Column(JSON, default=dict)
    extraction_quality = Column(Float, default=1.0)
    created_at = Column(DateTime(timezone=True), default=utc_now)

    skills = relationship("CandidateSkill", back_populates="resume", cascade="all, delete-orphan")

class CandidateSkill(Base):
    __tablename__ = "candidate_skills"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    resume_id = Column(String(36), ForeignKey("resumes.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    skill_name = Column(String(100), nullable=False)
    canonical_id = Column(String(100), nullable=False)
    section = Column(String(50), default="skills")
    sentence_text = Column(Text, nullable=True)
    span_start = Column(Integer, default=0)
    span_end = Column(Integer, default=0)
    extraction_method = Column(String(50), default="exact")
    confidence = Column(Float, default=1.0)
    explicit = Column(Boolean, default=True)
    review_status = Column(String(30), default="confirmed")  # unreviewed, confirmed, rejected, corrected
    self_proficiency = Column(Float, default=70.0)  # 0 to 100

    resume = relationship("Resume", back_populates="skills")

class Analysis(Base):
    __tablename__ = "analyses"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    resume_id = Column(String(36), ForeignKey("resumes.id"), nullable=False)
    job_id = Column(String(36), ForeignKey("jobs.id"), nullable=False)
    scoring_version = Column(String(10), default="1.0")
    embedding_model = Column(String(80), nullable=True, default="all-MiniLM-L6-v2", server_default="all-MiniLM-L6-v2")
    taxonomy_version = Column(String(40), nullable=True, default="1.0", server_default="1.0")
    extractor_version = Column(String(40), nullable=True, default="1.0", server_default="1.0")
    prompt_version = Column(String(40), nullable=True, default="copilot-v1", server_default="copilot-v1")
    config_hash = Column(String(64), nullable=True)

    skill_coverage = Column(Float, default=0.0)
    critical_coverage = Column(Float, default=0.0)
    semantic_alignment = Column(Float, default=0.0)
    experience_score = Column(Float, default=0.0)
    market_score = Column(Float, default=0.0)
    readiness_raw = Column(Float, default=0.0)
    readiness_calibrated = Column(Float, nullable=True)

    weights = Column(JSON, default=dict)
    effective_weights = Column(JSON, default=dict)
    partial = Column(Boolean, default=False)
    evidence_quality = Column(Float, default=0.85)
    disclaimer = Column(Text, default="")
    status = Column(String(30), default="complete")
    created_at = Column(DateTime(timezone=True), default=utc_now)

    gaps = relationship("SkillGap", back_populates="analysis", cascade="all, delete-orphan")
    roadmap_items = relationship("RoadmapItem", back_populates="analysis", cascade="all, delete-orphan")

class SkillGap(Base):
    __tablename__ = "skill_gaps"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    analysis_id = Column(String(36), ForeignKey("analyses.id"), nullable=False, index=True)
    skill_name = Column(String(100), nullable=False)
    importance = Column(String(20), default="required")
    required_level = Column(Float, default=0.70)
    user_proficiency = Column(Float, default=0.0)
    gap_size = Column(Float, default=0.0)
    status = Column(String(20), default="MISSING")  # MATCHED, PARTIAL, MISSING, CRITICAL
    is_critical = Column(Boolean, default=False)
    priority = Column(Float, default=0.0)
    reason_code = Column(String(50), default="CRITICAL_MISSING")
    evidence_snippet = Column(Text, nullable=True)

    analysis = relationship("Analysis", back_populates="gaps")

class RoadmapItem(Base):
    __tablename__ = "roadmap_items"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    analysis_id = Column(String(36), ForeignKey("analyses.id"), nullable=True, index=True)
    phase = Column(Integer, default=1)  # 1: Fundamentals, 2: Core Stack, 3: Advanced
    phase_name = Column(String(80), default="Phase 1: Fundamentals")
    title = Column(String(180), nullable=False)
    target_skill = Column(String(100), nullable=False)
    canonical_skill_id = Column(String(100), nullable=True, index=True)
    roadmap_version = Column(Integer, nullable=False, default=1, server_default="1")
    order_index = Column(Integer, nullable=False, default=0, server_default="0")
    progress_status = Column(String(30), nullable=False, default="not_started", server_default="not_started")
    rationale = Column(Text, nullable=True)
    prerequisites = Column(JSON, default=list)
    resources = Column(JSON, default=list)
    practical_activity = Column(Text, nullable=True)
    expected_deliverable = Column(Text, nullable=True)
    verification_task = Column(Text, nullable=True)
    estimated_hours = Column(Float, nullable=True)
    user_notes = Column(Text, nullable=True)
    priority = Column(Float, default=1.0)
    completed = Column(Boolean, default=False)
    is_active = Column(Boolean, nullable=False, default=True, server_default=text("true"))
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now)

    analysis = relationship("Analysis", back_populates="roadmap_items")

class AgentRun(Base):
    __tablename__ = "agent_runs"

    id = Column(String(64), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    resume_id = Column(String(36), nullable=True)
    job_id = Column(String(36), nullable=True)
    analysis_id = Column(String(36), nullable=True)
    status = Column(String(30), nullable=False, default="pending")  # pending, running, completed, partial, failed, cancelled
    current_agent = Column(String(60), nullable=True)
    progress_pct = Column(Integer, nullable=False, default=0)
    error_message = Column(Text, nullable=True)
    warnings = Column(JSON, default=list)
    agent_states = Column(JSON, default=dict)
    config_version = Column(String(40), nullable=True, default="orchestrator-v2", server_default="orchestrator-v2")
    cancelled = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    execution_trace = Column(JSON, nullable=True, default=dict)
    collaboration_plan = Column(JSON, nullable=True)
    verification_summary = Column(JSON, nullable=True)
    approval_status = Column(String(30), nullable=True, default="not_required", server_default="not_required")
    started_at = Column(DateTime(timezone=True), default=utc_now)
    completed_at = Column(DateTime(timezone=True), nullable=True)

class AgentRunEvent(Base):
    __tablename__ = "agent_run_events"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), nullable=False, index=True)
    job_id = Column(String(64), nullable=False, index=True)  # Analysis run ID
    sequence_number = Column(Integer, default=1)
    agent_name = Column(String(50), nullable=False)
    status = Column(String(20), default="complete")  # running, complete, failed
    duration_ms = Column(Integer, default=0)
    progress_pct = Column(Integer, default=0)
    details = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), default=utc_now)

class CareerOutcome(Base):
    __tablename__ = "outcomes"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    analysis_id = Column(String(36), nullable=True, index=True)
    job_id = Column(String(36), nullable=True, index=True)
    target_role = Column(String(100), nullable=False)
    company = Column(String(100), nullable=False)
    status = Column(String(30), default="saved")  # saved, applied, screen, interview, offer, hired, rejected, withdrawn, no_response
    predicted_readiness = Column(Float, nullable=True)
    application_date = Column(DateTime(timezone=True), nullable=True)
    status_updated_at = Column(DateTime(timezone=True), default=utc_now)
    milestones = Column(JSON, default=list)
    is_archived = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    consent_research = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    consent_version = Column(String(32), nullable=True)
    consent_updated_at = Column(DateTime(timezone=True), nullable=True)
    consent_revoked_at = Column(DateTime(timezone=True), nullable=True)
    comment = Column(PgpEncryptedText(), nullable=True)
    is_synthetic = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now)

class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), nullable=False, index=True)
    user_id = Column(String(36), nullable=True)
    action = Column(String(100), nullable=False)
    resource_type = Column(String(50), nullable=False)
    resource_id = Column(String(64), nullable=True)
    ip_address = Column(String(50), nullable=True)
    request_id = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now)

class RefreshTokenSession(Base):
    __tablename__ = "refresh_token_sessions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    family_id = Column(String(36), nullable=False, index=True)
    token_hash = Column(String(64), nullable=False, index=True)
    is_revoked = Column(Boolean, default=False, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now)
    user_agent = Column(String(255), nullable=True)
    ip_address = Column(String(50), nullable=True)

class ApiKey(Base):
    __tablename__ = "api_keys"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    name = Column(String(100), nullable=False)
    prefix = Column(String(16), nullable=False, index=True)
    key_digest = Column(String(64), nullable=False, index=True)
    scopes = Column(JSON, default=list)
    rate_tier = Column(String(50), default="standard")
    is_revoked = Column(Boolean, default=False, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    last_used_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now)


class CandidateProfile(Base):
    __tablename__ = "candidate_profiles"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, unique=True, index=True)
    display_name = Column(String(150), nullable=True)
    headline = Column(String(220), nullable=True)
    career_summary = Column(Text, nullable=True)
    target_role = Column(String(180), nullable=True)
    target_career_path = Column(String(180), nullable=True)
    preferred_locations = Column(JSON, default=list)
    preferred_employment_type = Column(String(60), nullable=True)
    career_interests = Column(JSON, default=list)
    experience_years = Column(Float, nullable=True)
    experience_entries = Column(JSON, default=list)
    education_entries = Column(JSON, default=list)
    user_confirmed_skills = Column(JSON, default=list)
    selected_resume_id = Column(String(36), ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True)
    completion_pct = Column(Integer, nullable=False, default=0, server_default="0")
    is_completed = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    profile_history = Column(JSON, default=list)
    preferences = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now)


class SimulationScenario(Base):
    __tablename__ = "simulation_scenarios"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    analysis_id = Column(String(36), ForeignKey("analyses.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(150), nullable=False)
    overrides = Column(JSON, default=list)
    baseline_readiness = Column(Float, nullable=True)
    simulated_readiness = Column(Float, nullable=True)
    delta = Column(Float, nullable=True)
    dimensions_snapshot = Column(JSON, default=list)
    assumptions = Column(JSON, default=list)
    scoring_version = Column(String(10), nullable=False, default="1.0")
    scenario_type = Column(String(40), nullable=True, default="skill_upgrade", server_default="skill_upgrade")
    strategy_mode = Column(String(40), nullable=True)
    is_deleted = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    deleted_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now)


class CandidateProjectProgress(Base):
    __tablename__ = "candidate_projects"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    project_id = Column(String(100), nullable=False, index=True)
    analysis_id = Column(String(36), nullable=True, index=True)
    status = Column(String(30), nullable=False, default="saved")  # saved, in_progress, completed
    target_skills = Column(JSON, default=list)
    evidence_text = Column(Text, nullable=True)
    evidence_url = Column(String(512), nullable=True)
    notes = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now)


class SkillAssessmentAttempt(Base):
    __tablename__ = "skill_assessment_attempts"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    canonical_skill_id = Column(String(100), nullable=False, index=True)
    skill_name = Column(String(120), nullable=False)
    assessment_version = Column(String(20), nullable=False, default="1.0")
    question_ids = Column(JSON, default=list)
    submitted_answers = Column(JSON, default=dict)
    rubric_breakdown = Column(JSON, default=list)
    score = Column(Float, nullable=True)
    max_score = Column(Float, nullable=True)
    percentage = Column(Float, nullable=True)
    status = Column(String(30), nullable=False, default="in_progress")  # in_progress, submitted
    content_origin = Column(String(50), nullable=False, default="curated_rubric")
    is_validated_exam = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    started_at = Column(DateTime(timezone=True), default=utc_now)
    submitted_at = Column(DateTime(timezone=True), nullable=True)


class ChatSession(Base):
    __tablename__ = "chat_sessions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    analysis_id = Column(String(36), nullable=True, index=True)
    title = Column(String(200), nullable=False, default="Career Copilot Session")
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now)

    messages = relationship("ChatTurn", back_populates="session", cascade="all, delete-orphan")


class ChatTurn(Base):
    __tablename__ = "chat_messages"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    session_id = Column(String(36), ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    role = Column(String(20), nullable=False)  # user, assistant
    content = Column(Text, nullable=False)
    citations = Column(JSON, default=list)
    tools_invoked = Column(JSON, default=list)
    grounding_mode = Column(String(40), nullable=False, default="deterministic_template")
    feedback = Column(String(30), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now)

    session = relationship("ChatSession", back_populates="messages")


class TailoredResume(Base):
    __tablename__ = "tailored_resumes"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    source_resume_id = Column(String(36), ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False, index=True)
    job_id = Column(String(36), nullable=True, index=True)
    target_job_title = Column(String(200), nullable=False)
    target_company = Column(String(200), nullable=True)
    tailored_summary = Column(Text, nullable=True)
    highlighted_skills = Column(JSON, default=list)
    missing_skills = Column(JSON, default=list)
    tailored_bullets = Column(JSON, default=list)
    ai_assisted_notes = Column(JSON, default=list)
    edited_markdown = Column(Text, nullable=False)
    version = Column(Integer, nullable=False, default=1, server_default="1")
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now)


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("user_id", "dedup_key", name="uq_notifications_user_dedup"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    notification_type = Column(String(60), nullable=False, index=True)
    title = Column(String(160), nullable=False)
    message = Column(Text, nullable=False)
    resource_type = Column(String(60), nullable=True)
    resource_id = Column(String(64), nullable=True)
    dedup_key = Column(String(180), nullable=True)
    delivery_status = Column(String(30), nullable=False, default="delivered")
    metadata_json = Column(JSON, default=dict)
    is_read = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    read_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, index=True)


class ConsentRecord(Base):
    __tablename__ = "consent_records"
    __table_args__ = (
        UniqueConstraint("user_id", "purpose", name="uq_consent_records_user_purpose"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    purpose = Column(String(60), nullable=False, index=True)
    granted = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    version = Column(String(32), nullable=False, default="1.0")
    granted_at = Column(DateTime(timezone=True), nullable=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now)


class CandidateShare(Base):
    __tablename__ = "candidate_shares"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    candidate_user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    recruiter_user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    recruiter_tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    shared_resources = Column(JSON, default=list)
    permission_scope = Column(String(40), nullable=False, default="read_only")
    consent_version = Column(String(32), nullable=False, default="1.0")
    status = Column(String(30), nullable=False, default="active")  # active, revoked, expired
    expires_at = Column(DateTime(timezone=True), nullable=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    last_accessed_at = Column(DateTime(timezone=True), nullable=True)
    notes = Column(PgpEncryptedText(), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now)


class RecruiterReviewNote(Base):
    __tablename__ = "recruiter_review_notes"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    recruiter_user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    share_id = Column(String(36), ForeignKey("candidate_shares.id", ondelete="CASCADE"), nullable=False, index=True)
    candidate_user_id = Column(String(36), nullable=False, index=True)
    job_id = Column(String(36), nullable=True, index=True)
    advisory_summary = Column(Text, nullable=False)
    interview_focus = Column(JSON, default=list)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now)


class UserFeedback(Base):
    """Persisted candidate/reviewer quality feedback; never mutates global taxonomy automatically."""

    __tablename__ = "user_feedback"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    target_type = Column(String(50), nullable=False, index=True)  # extraction, recommendation, matching, copilot, roadmap
    target_id = Column(String(80), nullable=True, index=True)
    rating = Column(Integer, nullable=False)  # 1..5 or -1/1 mapped cleanly
    category = Column(String(60), nullable=False, default="quality")  # false_positive, missing_skill, helpful, inaccurate, other
    comment = Column(PgpEncryptedText(), nullable=True)
    review_status = Column(String(30), nullable=False, default="pending_review", server_default="pending_review")
    severity = Column(String(20), nullable=False, default="medium", server_default="medium")
    priority_score = Column(Float, nullable=True)
    duplicate_of_id = Column(String(36), nullable=True)
    bug_reference = Column(String(100), nullable=True)
    resolution_note = Column(Text, nullable=True)
    reviewed_by = Column(String(36), nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, index=True)


class EvidenceConflictDecision(Base):
    """Persisted human review decision for detected evidence conflicts (Task A)."""

    __tablename__ = "evidence_conflict_decisions"
    __table_args__ = (
        UniqueConstraint("user_id", "conflict_key", name="uq_evidence_conflict_user_key"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    conflict_key = Column(String(160), nullable=False)
    conflict_type = Column(String(60), nullable=False, index=True)
    status = Column(String(30), nullable=False, default="pending")  # pending, kept_both, dismissed, needs_update
    resolution_note = Column(Text, nullable=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now)


class SkillHistoryEvent(Base):
    """Append-only longitudinal skill intelligence history (Task B). Never overwrites prior records."""

    __tablename__ = "skill_history_events"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    canonical_skill_id = Column(String(100), nullable=False, index=True)
    skill_name = Column(String(120), nullable=False)
    event_type = Column(String(50), nullable=False, index=True)
    source_type = Column(String(50), nullable=False)  # resume_evidence, user_claim, assessment, project, roadmap, portfolio
    source_id = Column(String(64), nullable=True)
    proficiency_value = Column(Float, nullable=True)
    assessment_version = Column(String(20), nullable=True)
    rubric_version = Column(String(20), nullable=True)
    details = Column(JSON, default=dict)
    recorded_at = Column(DateTime(timezone=True), default=utc_now, index=True)


class CareerPlan(Base):
    """Persisted multi-stage career pathway plan with immutable revision history (Task C)."""

    __tablename__ = "career_plans"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    title = Column(String(180), nullable=False)
    pathway_id = Column(String(80), nullable=False)
    target_role = Column(String(180), nullable=False)
    stages = Column(JSON, default=list)
    assumptions = Column(JSON, default=list)
    version = Column(Integer, nullable=False, default=1, server_default="1")
    revision_history = Column(JSON, default=list)
    status = Column(String(30), nullable=False, default="active")  # active, archived
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now)

    milestones = relationship("CareerMilestone", back_populates="plan", cascade="all, delete-orphan")


class CareerMilestone(Base):
    """Candidate-managed measurable milestone linked to real SKILLORA records (Task C)."""

    __tablename__ = "career_milestones"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    plan_id = Column(String(36), ForeignKey("career_plans.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(200), nullable=False)
    milestone_type = Column(String(50), nullable=False)  # project, learning_module, assessment, portfolio, coverage_target
    target_skill = Column(String(120), nullable=True)
    linked_record_type = Column(String(50), nullable=True)
    linked_record_id = Column(String(80), nullable=True)
    status = Column(String(30), nullable=False, default="pending")  # pending, in_progress, completed
    due_date = Column(String(30), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now)

    plan = relationship("CareerPlan", back_populates="milestones")


class MarketAlertSubscription(Base):
    """User subscription following roles or skills for real job-ingestion updates (Task D)."""

    __tablename__ = "market_alert_subscriptions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    watch_type = Column(String(20), nullable=False)  # role, skill
    watch_value = Column(String(160), nullable=False)
    location_filter = Column(String(120), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True, server_default=text("true"))
    last_checked_at = Column(DateTime(timezone=True), default=utc_now)
    created_at = Column(DateTime(timezone=True), default=utc_now)


class MarketAlertEvent(Base):
    """Alert generated strictly when newly ingested matching jobs arrive (Task D)."""

    __tablename__ = "market_alert_events"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    subscription_id = Column(String(36), ForeignKey("market_alert_subscriptions.id", ondelete="CASCADE"), nullable=False, index=True)
    matched_job_count = Column(Integer, nullable=False, default=0)
    sample_job_ids = Column(JSON, default=list)
    summary = Column(Text, nullable=False)
    is_read = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    created_at = Column(DateTime(timezone=True), default=utc_now, index=True)


class LearningResource(Base):
    """Structured open/verified educational resource catalogue (Class B hybrid: curated global or tenant user-supplied)."""

    __tablename__ = "learning_resources"

    id = Column(String(100), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), nullable=True, index=True)  # NULL = public curated catalog, NOT NULL = candidate link
    user_id = Column(String(36), nullable=True, index=True)
    title = Column(String(220), nullable=False)
    provider = Column(String(120), nullable=False)
    subject = Column(String(120), nullable=False)
    canonical_skills = Column(JSON, default=list)
    difficulty = Column(String(30), nullable=False, default="intermediate")
    resource_type = Column(String(40), nullable=False, default="official_docs")
    url = Column(String(512), nullable=False)
    pricing_status = Column(String(30), nullable=False, default="free_verified")  # free_verified, open_source, paid, unknown
    language = Column(String(20), nullable=False, default="en")
    last_verified_at = Column(DateTime(timezone=True), nullable=True)
    verification_status = Column(String(30), nullable=False, default="verified")  # verified, unverified, unavailable
    provenance = Column(String(80), nullable=False, default="curated_open_docs")
    created_at = Column(DateTime(timezone=True), default=utc_now)


class LearningResourceProgress(Base):
    """Candidate-reported or verified learning resource progress (Task F)."""

    __tablename__ = "learning_resource_progress"
    __table_args__ = (
        UniqueConstraint("user_id", "resource_id", name="uq_learning_progress_user_resource"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    resource_id = Column(String(100), ForeignKey("learning_resources.id", ondelete="CASCADE"), nullable=False, index=True)
    roadmap_item_id = Column(String(36), nullable=True)
    status = Column(String(30), nullable=False, default="saved")  # saved, in_progress, completed
    completion_source = Column(String(40), nullable=False, default="user_reported")
    notes = Column(Text, nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=utc_now)


class PortfolioArtifact(Base):
    """Persisted public GitHub/portfolio/documentation evidence with explicit ownership/inferred separation (Task G)."""

    __tablename__ = "portfolio_artifacts"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    source_type = Column(String(40), nullable=False)  # github_profile, github_repo, portfolio_url, project_docs, demo_link, uploaded_doc
    title = Column(String(200), nullable=False)
    url = Column(String(512), nullable=True)
    external_owner = Column(String(120), nullable=True)
    repo_name = Column(String(200), nullable=True)
    contribution_role = Column(String(120), nullable=True)
    user_confirmed_contribution = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    metadata_json = Column(JSON, default=dict)
    inferred_skills = Column(JSON, default=list)
    confirmed_skills = Column(JSON, default=list)
    documentation_excerpt = Column(Text, nullable=True)
    shared_with_recruiters = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    synced_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now)


class PassportShareLink(Base):
    """Explicit, revocable, field-scoped portable Skill Passport sharing token (Task H)."""

    __tablename__ = "passport_share_links"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    token_hash = Column(String(128), nullable=False, unique=True, index=True)
    label = Column(String(160), nullable=False, default="Portable Skill Passport Share")
    selected_sections = Column(JSON, default=list)
    status = Column(String(30), nullable=False, default="active")  # active, revoked
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    access_count = Column(Integer, nullable=False, default=0, server_default="0")
    last_accessed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now)


class CopilotActionProposal(Base):
    """Human-approval gate for any persistent Copilot modification (Task I)."""

    __tablename__ = "copilot_action_proposals"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    session_id = Column(String(36), nullable=True, index=True)
    action_type = Column(String(60), nullable=False)
    title = Column(String(200), nullable=False)
    rationale = Column(Text, nullable=False)
    payload = Column(JSON, default=dict)
    status = Column(String(30), nullable=False, default="pending_approval")  # pending_approval, approved, rejected
    decided_at = Column(DateTime(timezone=True), nullable=True)
    result_record_id = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now)


class ExternalIntegrationToken(Base):
    """Encrypted user-scoped external OAuth/PAT credential storage (Task L)."""

    __tablename__ = "external_integration_tokens"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    provider = Column(String(60), nullable=False, index=True)
    label = Column(String(120), nullable=False)
    encrypted_token = Column(PgpEncryptedText(), nullable=False)
    scopes = Column(JSON, default=list)
    is_revoked = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    expires_at = Column(DateTime(timezone=True), nullable=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    last_used_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now)


class WebhookEndpoint(Base):
    """Signed event webhook subscription with encrypted signing secret (Task L)."""

    __tablename__ = "webhook_endpoints"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    url = Column(String(512), nullable=False)
    events = Column(JSON, default=list)
    encrypted_secret = Column(PgpEncryptedText(), nullable=False)
    is_active = Column(Boolean, nullable=False, default=True, server_default=text("true"))
    secret_version = Column(Integer, nullable=False, default=1, server_default="1")
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now)


class WebhookDelivery(Base):
    """Idempotent signed webhook delivery ledger with retry/status tracking (Task L)."""

    __tablename__ = "webhook_deliveries"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    endpoint_id = Column(String(36), ForeignKey("webhook_endpoints.id", ondelete="CASCADE"), nullable=False, index=True)
    delivery_id = Column(String(80), nullable=False, unique=True, index=True)
    event_type = Column(String(80), nullable=False)
    payload_json = Column(JSON, default=dict)
    signature_header = Column(String(200), nullable=False)
    status = Column(String(30), nullable=False, default="recorded")  # recorded, delivered, failed_retrying
    attempts = Column(Integer, nullable=False, default=1, server_default="1")
    response_code = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now)


class ProductAnalyticsEvent(Base):
    """Privacy-separated usage analytics strictly isolated from outcomes, technical telemetry, and PII (Task M)."""

    __tablename__ = "product_analytics_events"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    feature = Column(String(60), nullable=False, index=True)
    action = Column(String(60), nullable=False)
    metadata_json = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), default=utc_now, index=True)





# ==========================================
# Phase 7: Institutional Career Intelligence
# ==========================================


class Organization(Base):
    """Institutional organization (university, college, placement center, training organization)."""

    __tablename__ = "organizations"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, unique=True, index=True)
    name = Column(String(150), nullable=False)
    organization_type = Column(String(50), nullable=False, default="university")  # university, college, bootcamp, training_center
    country = Column(String(100), nullable=True)
    location = Column(String(200), nullable=True)
    website = Column(String(255), nullable=True)
    status = Column(String(30), nullable=False, default="active")  # active, pending, suspended
    configuration = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now)


class OrganizationMembership(Base):
    """User membership within an institutional organization with assigned institutional role."""

    __tablename__ = "organization_memberships"
    __table_args__ = (
        UniqueConstraint("organization_id", "user_id", name="uq_org_membership_user"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    assigned_role = Column(String(30), nullable=False, default="student")  # org_owner, inst_admin, career_advisor, inst_analyst, student
    membership_status = Column(String(30), nullable=False, default="active")  # active, invited, revoked
    invitation_token = Column(String(64), nullable=True, index=True)
    invitation_email = Column(String(255), nullable=True)
    invitation_date = Column(DateTime(timezone=True), nullable=True)
    joining_date = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now)


class InstitutionalDepartment(Base):
    """Department within an academic or training organization."""

    __tablename__ = "institutional_departments"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(150), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(String(30), nullable=False, default="active")
    created_at = Column(DateTime(timezone=True), default=utc_now)


class AcademicProgram(Base):
    """Academic degree or certificate program offered by an institution."""

    __tablename__ = "academic_programs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    department_id = Column(String(36), ForeignKey("institutional_departments.id", ondelete="SET NULL"), nullable=True, index=True)
    name = Column(String(150), nullable=False)
    qualification_type = Column(String(50), nullable=False, default="bachelors")  # bachelors, masters, certificate, diploma
    duration_months = Column(Integer, nullable=False, default=36)
    description = Column(Text, nullable=True)
    curriculum_version = Column(String(30), nullable=False, default="1.0")
    created_at = Column(DateTime(timezone=True), default=utc_now)


class InstitutionalCohort(Base):
    """Academic or career-development group within an institution."""

    __tablename__ = "institutional_cohorts"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    department_id = Column(String(36), ForeignKey("institutional_departments.id", ondelete="SET NULL"), nullable=True, index=True)
    program_id = Column(String(36), ForeignKey("academic_programs.id", ondelete="SET NULL"), nullable=True, index=True)
    name = Column(String(150), nullable=False)
    enrollment_year = Column(Integer, nullable=False)
    graduation_year = Column(Integer, nullable=True)
    academic_term = Column(String(50), nullable=True)
    description = Column(Text, nullable=True)
    status = Column(String(30), nullable=False, default="active")
    created_at = Column(DateTime(timezone=True), default=utc_now)


class CohortMembership(Base):
    """Student membership within an institutional cohort."""

    __tablename__ = "cohort_memberships"
    __table_args__ = (
        UniqueConstraint("cohort_id", "user_id", name="uq_cohort_membership_user"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    cohort_id = Column(String(36), ForeignKey("institutional_cohorts.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    status = Column(String(30), nullable=False, default="active")  # active, invited, removed
    created_at = Column(DateTime(timezone=True), default=utc_now)


class CurriculumCourse(Base):
    """Course belonging to an academic program."""

    __tablename__ = "curriculum_courses"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    program_id = Column(String(36), ForeignKey("academic_programs.id", ondelete="CASCADE"), nullable=False, index=True)
    course_code = Column(String(30), nullable=False, index=True)
    course_name = Column(String(150), nullable=False)
    description = Column(Text, nullable=True)
    academic_term = Column(String(50), nullable=True)
    learning_outcomes = Column(JSON, default=list)
    credits = Column(Float, default=3.0)
    created_at = Column(DateTime(timezone=True), default=utc_now)


class CourseSkillMapping(Base):
    """Mapping between a curriculum course and a canonical skill."""

    __tablename__ = "course_skill_mappings"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    course_id = Column(String(36), ForeignKey("curriculum_courses.id", ondelete="CASCADE"), nullable=False, index=True)
    canonical_skill_id = Column(String(100), nullable=False, index=True)
    mapping_category = Column(String(30), nullable=False, default="primary")  # primary, secondary, foundational
    source_type = Column(String(30), nullable=False, default="ai_extracted")  # ai_extracted, manual_entry, syllabus_upload
    review_status = Column(String(30), nullable=False, default="pending_review")  # pending_review, approved, rejected
    confidence_score = Column(Float, default=1.0)
    source_text_snippet = Column(Text, nullable=True)
    reviewer_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now)


class CurriculumVersion(Base):
    """Versioned snapshot of an academic program curriculum."""

    __tablename__ = "curriculum_versions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    program_id = Column(String(36), ForeignKey("academic_programs.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number = Column(String(30), nullable=False)
    effective_date = Column(DateTime(timezone=True), default=utc_now)
    status = Column(String(30), nullable=False, default="draft")  # draft, active, archived
    created_at = Column(DateTime(timezone=True), default=utc_now)


class AdvisorNote(Base):
    """Protected career advisor notes for a consented student (encrypted note text)."""

    __tablename__ = "advisor_notes"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    advisor_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    candidate_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    note_text = Column(PgpEncryptedText(), nullable=False)
    is_shared_with_student = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=utc_now)


class InstitutionalRoadmapTemplate(Base):
    """Institutional learning program / roadmap template."""

    __tablename__ = "institutional_roadmap_templates"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    program_id = Column(String(36), ForeignKey("academic_programs.id", ondelete="SET NULL"), nullable=True, index=True)
    title = Column(String(150), nullable=False)
    target_role = Column(String(100), nullable=False)
    skill_clusters = Column(JSON, default=list)
    learning_activities = Column(JSON, default=list)
    milestones = Column(JSON, default=list)
    created_at = Column(DateTime(timezone=True), default=utc_now)


class InstitutionalDataShare(Base):
    """Candidate-controlled explicit data sharing with an institution (dual-tenant RLS)."""

    __tablename__ = "institutional_data_shares"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    candidate_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    organization_tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    authorized_roles = Column(JSON, default=lambda: ["career_advisor", "inst_admin"])
    shared_resource_categories = Column(JSON, default=lambda: ["profile", "skills", "evidence_summary", "passport", "assessments", "roadmaps", "analyses"])
    permission_scope = Column(String(30), nullable=False, default="view")  # view, advisory
    status = Column(String(30), nullable=False, default="active")  # active, revoked, expired
    created_at = Column(DateTime(timezone=True), default=utc_now)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    revocation_date = Column(DateTime(timezone=True), nullable=True)
    revocation_reason = Column(String(255), nullable=True)


class InstitutionalImportLog(Base):
    """Audit log of bulk imports (students, courses, syllabi)."""

    __tablename__ = "institutional_import_logs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    uploader_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    import_type = Column(String(50), nullable=False)  # student_enrollment_csv, course_catalog_csv, syllabus_upload
    filename = Column(String(255), nullable=False)
    total_rows = Column(Integer, default=0)
    accepted_count = Column(Integer, default=0)
    rejected_count = Column(Integer, default=0)
    error_details = Column(JSON, default=list)
    created_at = Column(DateTime(timezone=True), default=utc_now)
