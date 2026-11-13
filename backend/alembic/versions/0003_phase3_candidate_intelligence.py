"""Phase 3 candidate intelligence models, roadmap versioning, assessments, copilot history, and tailored resumes.

Revision ID: 0003_phase3_candidate_intel
Revises: 0002_phase2_schema_extensions
Create Date: 2026-11-12
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "0003_phase3_candidate_intel"
down_revision: Union[str, Sequence[str], None] = "0002_phase2_schema_extensions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CLASS_C_NEW_TABLES = [
    "candidate_profiles",
    "simulation_scenarios",
    "candidate_projects",
    "skill_assessment_attempts",
    "chat_sessions",
    "chat_messages",
    "tailored_resumes",
]


def upgrade() -> None:
    # 1. Extend roadmap_items for Kahn topological ordering, progress status, versioning, and deliverables
    op.alter_column("roadmap_items", "phase_name", type_=sa.String(length=80), existing_type=sa.String(length=50), existing_nullable=True)
    op.alter_column("roadmap_items", "title", type_=sa.String(length=180), existing_type=sa.String(length=150), existing_nullable=False)

    op.add_column("roadmap_items", sa.Column("canonical_skill_id", sa.String(length=100), nullable=True))
    op.add_column("roadmap_items", sa.Column("roadmap_version", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("roadmap_items", sa.Column("order_index", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("roadmap_items", sa.Column("progress_status", sa.String(length=30), nullable=False, server_default="not_started"))
    op.add_column("roadmap_items", sa.Column("practical_activity", sa.Text(), nullable=True))
    op.add_column("roadmap_items", sa.Column("expected_deliverable", sa.Text(), nullable=True))
    op.add_column("roadmap_items", sa.Column("verification_task", sa.Text(), nullable=True))
    op.add_column("roadmap_items", sa.Column("estimated_hours", sa.Float(), nullable=True))
    op.add_column("roadmap_items", sa.Column("user_notes", sa.Text(), nullable=True))
    op.add_column("roadmap_items", sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column("roadmap_items", sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("roadmap_items", sa.Column("created_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_roadmap_items_canonical_skill_id", "roadmap_items", ["canonical_skill_id"])

    # Backfill progress_status cleanly from existing boolean completed flag
    op.execute("UPDATE roadmap_items SET progress_status = CASE WHEN completed THEN 'completed' ELSE 'not_started' END")

    # 2. Candidate Profiles (Class C RLS)
    op.create_table(
        "candidate_profiles",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("display_name", sa.String(length=150), nullable=True),
        sa.Column("headline", sa.String(length=220), nullable=True),
        sa.Column("career_summary", sa.Text(), nullable=True),
        sa.Column("target_role", sa.String(length=180), nullable=True),
        sa.Column("target_career_path", sa.String(length=180), nullable=True),
        sa.Column("preferred_locations", sa.JSON(), nullable=True),
        sa.Column("preferred_employment_type", sa.String(length=60), nullable=True),
        sa.Column("career_interests", sa.JSON(), nullable=True),
        sa.Column("experience_years", sa.Float(), nullable=True),
        sa.Column("experience_entries", sa.JSON(), nullable=True),
        sa.Column("education_entries", sa.JSON(), nullable=True),
        sa.Column("user_confirmed_skills", sa.JSON(), nullable=True),
        sa.Column("selected_resume_id", sa.String(length=36), sa.ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("completion_pct", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_completed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("profile_history", sa.JSON(), nullable=True),
        sa.Column("preferences", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("user_id", name="uq_candidate_profiles_user_id"),
    )
    op.create_index("ix_candidate_profiles_tenant_id", "candidate_profiles", ["tenant_id"])
    op.create_index("ix_candidate_profiles_user_id", "candidate_profiles", ["user_id"], unique=True)

    # 3. Saved What-If Simulation Scenarios (Class C RLS)
    op.create_table(
        "simulation_scenarios",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("analysis_id", sa.String(length=36), sa.ForeignKey("analyses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("overrides", sa.JSON(), nullable=True),
        sa.Column("baseline_readiness", sa.Float(), nullable=True),
        sa.Column("simulated_readiness", sa.Float(), nullable=True),
        sa.Column("delta", sa.Float(), nullable=True),
        sa.Column("dimensions_snapshot", sa.JSON(), nullable=True),
        sa.Column("assumptions", sa.JSON(), nullable=True),
        sa.Column("scoring_version", sa.String(length=10), nullable=False, server_default="1.0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_simulation_scenarios_tenant_id", "simulation_scenarios", ["tenant_id"])
    op.create_index("ix_simulation_scenarios_user_id", "simulation_scenarios", ["user_id"])
    op.create_index("ix_simulation_scenarios_analysis_id", "simulation_scenarios", ["analysis_id"])

    # 4. Candidate Project Progress (Class C RLS)
    op.create_table(
        "candidate_projects",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("project_id", sa.String(length=100), nullable=False),
        sa.Column("analysis_id", sa.String(length=36), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="saved"),
        sa.Column("target_skills", sa.JSON(), nullable=True),
        sa.Column("evidence_text", sa.Text(), nullable=True),
        sa.Column("evidence_url", sa.String(length=512), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_candidate_projects_tenant_id", "candidate_projects", ["tenant_id"])
    op.create_index("ix_candidate_projects_user_id", "candidate_projects", ["user_id"])
    op.create_index("ix_candidate_projects_project_id", "candidate_projects", ["project_id"])
    op.create_index("ix_candidate_projects_analysis_id", "candidate_projects", ["analysis_id"])

    # 5. Skill Assessment Attempts (Class C RLS)
    op.create_table(
        "skill_assessment_attempts",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("canonical_skill_id", sa.String(length=100), nullable=False),
        sa.Column("skill_name", sa.String(length=120), nullable=False),
        sa.Column("assessment_version", sa.String(length=20), nullable=False, server_default="1.0"),
        sa.Column("question_ids", sa.JSON(), nullable=True),
        sa.Column("submitted_answers", sa.JSON(), nullable=True),
        sa.Column("rubric_breakdown", sa.JSON(), nullable=True),
        sa.Column("score", sa.Float(), nullable=True),
        sa.Column("max_score", sa.Float(), nullable=True),
        sa.Column("percentage", sa.Float(), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="in_progress"),
        sa.Column("content_origin", sa.String(length=50), nullable=False, server_default="curated_rubric"),
        sa.Column("is_validated_exam", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_skill_assessment_attempts_tenant_id", "skill_assessment_attempts", ["tenant_id"])
    op.create_index("ix_skill_assessment_attempts_user_id", "skill_assessment_attempts", ["user_id"])
    op.create_index("ix_skill_assessment_attempts_canonical_skill_id", "skill_assessment_attempts", ["canonical_skill_id"])

    # 6. Chat Sessions & Messages (Class C RLS)
    op.create_table(
        "chat_sessions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("analysis_id", sa.String(length=36), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False, server_default="Career Copilot Session"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_chat_sessions_tenant_id", "chat_sessions", ["tenant_id"])
    op.create_index("ix_chat_sessions_user_id", "chat_sessions", ["user_id"])
    op.create_index("ix_chat_sessions_analysis_id", "chat_sessions", ["analysis_id"])

    op.create_table(
        "chat_messages",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("session_id", sa.String(length=36), sa.ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("citations", sa.JSON(), nullable=True),
        sa.Column("tools_invoked", sa.JSON(), nullable=True),
        sa.Column("grounding_mode", sa.String(length=40), nullable=False, server_default="deterministic_template"),
        sa.Column("feedback", sa.String(length=30), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_chat_messages_tenant_id", "chat_messages", ["tenant_id"])
    op.create_index("ix_chat_messages_session_id", "chat_messages", ["session_id"])
    op.create_index("ix_chat_messages_user_id", "chat_messages", ["user_id"])

    # 7. Tailored Resumes (Class C RLS)
    op.create_table(
        "tailored_resumes",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("source_resume_id", sa.String(length=36), sa.ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_id", sa.String(length=36), nullable=True),
        sa.Column("target_job_title", sa.String(length=200), nullable=False),
        sa.Column("target_company", sa.String(length=200), nullable=True),
        sa.Column("tailored_summary", sa.Text(), nullable=True),
        sa.Column("highlighted_skills", sa.JSON(), nullable=True),
        sa.Column("missing_skills", sa.JSON(), nullable=True),
        sa.Column("tailored_bullets", sa.JSON(), nullable=True),
        sa.Column("ai_assisted_notes", sa.JSON(), nullable=True),
        sa.Column("edited_markdown", sa.Text(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_tailored_resumes_tenant_id", "tailored_resumes", ["tenant_id"])
    op.create_index("ix_tailored_resumes_user_id", "tailored_resumes", ["user_id"])
    op.create_index("ix_tailored_resumes_source_resume_id", "tailored_resumes", ["source_resume_id"])
    op.create_index("ix_tailored_resumes_job_id", "tailored_resumes", ["job_id"])

    # Enable strict Class C RLS and grant runtime DML privileges
    for tbl in CLASS_C_NEW_TABLES:
        op.execute(f"GRANT ALL PRIVILEGES ON {tbl} TO skillora_app;")
        op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY;")
        op.execute(
            f"CREATE POLICY tenant_isolation_policy ON {tbl} FOR ALL TO skillora_app "
            f"USING (tenant_id = NULLIF(current_setting('app.current_tenant', true), '')) "
            f"WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant', true), ''));"
        )


def downgrade() -> None:
    for tbl in reversed(CLASS_C_NEW_TABLES):
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation_policy ON {tbl};")
        op.drop_table(tbl)

    op.drop_index("ix_roadmap_items_canonical_skill_id", table_name="roadmap_items")
    for col in [
        "created_at",
        "completed_at",
        "is_active",
        "user_notes",
        "estimated_hours",
        "verification_task",
        "expected_deliverable",
        "practical_activity",
        "progress_status",
        "order_index",
        "roadmap_version",
        "canonical_skill_id",
    ]:
        op.drop_column("roadmap_items", col)

    op.alter_column("roadmap_items", "title", type_=sa.String(length=150), existing_type=sa.String(length=180), existing_nullable=False)
    op.alter_column("roadmap_items", "phase_name", type_=sa.String(length=50), existing_type=sa.String(length=80), existing_nullable=True)
