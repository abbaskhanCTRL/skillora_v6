"""Baseline SKILLORA schema, PostgreSQL RLS policies, audit trigger, and SECURITY DEFINER auth helpers.

Revision ID: 0001_baseline_schema_rls
Revises:
Create Date: 2026-11-12
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0001_baseline_schema_rls"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


CLASS_C_TENANT_TABLES = (
    "users",
    "resumes",
    "candidate_skills",
    "analyses",
    "skill_gaps",
    "roadmap_items",
    "agent_run_events",
    "outcomes",
    "audit_logs",
    "refresh_token_sessions",
    "api_keys",
)


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto;")

    op.create_table(
        "tenants",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "users",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("email_blind_index", sa.String(length=64), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_users_tenant_id", "users", ["tenant_id"])
    op.create_index("ix_users_email_blind_index", "users", ["email_blind_index"])

    op.create_table(
        "skills",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("canonical_id", sa.String(length=100), nullable=False),
        sa.Column("category", sa.String(length=50), nullable=True),
        sa.Column("aliases", sa.JSON(), nullable=True),
        sa.Column("prerequisites", sa.JSON(), nullable=True),
        sa.Column("related", sa.JSON(), nullable=True),
        sa.Column("external_ids", sa.JSON(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
    )
    op.create_index("ix_skills_name", "skills", ["name"], unique=True)
    op.create_index("ix_skills_canonical_id", "skills", ["canonical_id"])

    op.create_table(
        "market_trends",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("skill_name", sa.String(length=100), nullable=False),
        sa.Column("target_role", sa.String(length=100), nullable=False),
        sa.Column("posting_frequency", sa.Float(), nullable=True),
        sa.Column("centrality", sa.Float(), nullable=True),
        sa.Column("demand_velocity", sa.Float(), nullable=True),
        sa.Column("salary_band", sa.JSON(), nullable=True),
        sa.Column("forecast_quarters", sa.JSON(), nullable=True),
        sa.Column("sample_size", sa.Integer(), nullable=True),
        sa.Column("snapshot_id", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_market_trends_skill_name", "market_trends", ["skill_name"])
    op.create_index("ix_market_trends_target_role", "market_trends", ["target_role"])

    op.create_table(
        "jobs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("company", sa.String(length=100), nullable=False),
        sa.Column("location", sa.String(length=100), nullable=True),
        sa.Column("seniority", sa.String(length=50), nullable=True),
        sa.Column("years_required", sa.Float(), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("source", sa.String(length=50), nullable=True),
        sa.Column("is_public", sa.Boolean(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_jobs_tenant_id", "jobs", ["tenant_id"])
    op.create_index("ix_jobs_title", "jobs", ["title"])

    op.create_table(
        "job_requirements",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("job_id", sa.String(length=36), sa.ForeignKey("jobs.id"), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=True),
        sa.Column("skill_name", sa.String(length=100), nullable=False),
        sa.Column("canonical_id", sa.String(length=100), nullable=False),
        sa.Column("importance", sa.String(length=20), nullable=True),
        sa.Column("expected_level", sa.Float(), nullable=True),
        sa.Column("evidence_snippet", sa.Text(), nullable=True),
        sa.Column("is_inferred", sa.Boolean(), nullable=True),
    )
    op.create_index("ix_job_requirements_job_id", "job_requirements", ["job_id"])
    op.create_index("ix_job_requirements_tenant_id", "job_requirements", ["tenant_id"])

    op.create_table(
        "resumes",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("file_path", sa.String(length=512), nullable=False),
        sa.Column("raw_text", sa.Text(), nullable=False),
        sa.Column("parsed_sections", sa.JSON(), nullable=True),
        sa.Column("extraction_quality", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_resumes_tenant_id", "resumes", ["tenant_id"])
    op.create_index("ix_resumes_user_id", "resumes", ["user_id"])

    op.create_table(
        "candidate_skills",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("resume_id", sa.String(length=36), sa.ForeignKey("resumes.id"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("skill_name", sa.String(length=100), nullable=False),
        sa.Column("canonical_id", sa.String(length=100), nullable=False),
        sa.Column("section", sa.String(length=50), nullable=True),
        sa.Column("sentence_text", sa.Text(), nullable=True),
        sa.Column("span_start", sa.Integer(), nullable=True),
        sa.Column("span_end", sa.Integer(), nullable=True),
        sa.Column("extraction_method", sa.String(length=50), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("explicit", sa.Boolean(), nullable=True),
        sa.Column("review_status", sa.String(length=30), nullable=True),
        sa.Column("self_proficiency", sa.Float(), nullable=True),
    )
    op.create_index("ix_candidate_skills_tenant_id", "candidate_skills", ["tenant_id"])
    op.create_index("ix_candidate_skills_resume_id", "candidate_skills", ["resume_id"])
    op.create_index("ix_candidate_skills_user_id", "candidate_skills", ["user_id"])

    op.create_table(
        "analyses",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("resume_id", sa.String(length=36), sa.ForeignKey("resumes.id"), nullable=False),
        sa.Column("job_id", sa.String(length=36), sa.ForeignKey("jobs.id"), nullable=False),
        sa.Column("scoring_version", sa.String(length=10), nullable=True),
        sa.Column("skill_coverage", sa.Float(), nullable=True),
        sa.Column("critical_coverage", sa.Float(), nullable=True),
        sa.Column("semantic_alignment", sa.Float(), nullable=True),
        sa.Column("experience_score", sa.Float(), nullable=True),
        sa.Column("market_score", sa.Float(), nullable=True),
        sa.Column("readiness_raw", sa.Float(), nullable=True),
        sa.Column("readiness_calibrated", sa.Float(), nullable=True),
        sa.Column("weights", sa.JSON(), nullable=True),
        sa.Column("effective_weights", sa.JSON(), nullable=True),
        sa.Column("partial", sa.Boolean(), nullable=True),
        sa.Column("evidence_quality", sa.Float(), nullable=True),
        sa.Column("disclaimer", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_analyses_tenant_id", "analyses", ["tenant_id"])
    op.create_index("ix_analyses_user_id", "analyses", ["user_id"])

    op.create_table(
        "skill_gaps",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("analysis_id", sa.String(length=36), sa.ForeignKey("analyses.id"), nullable=False),
        sa.Column("skill_name", sa.String(length=100), nullable=False),
        sa.Column("importance", sa.String(length=20), nullable=True),
        sa.Column("required_level", sa.Float(), nullable=True),
        sa.Column("user_proficiency", sa.Float(), nullable=True),
        sa.Column("gap_size", sa.Float(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=True),
        sa.Column("is_critical", sa.Boolean(), nullable=True),
        sa.Column("priority", sa.Float(), nullable=True),
        sa.Column("reason_code", sa.String(length=50), nullable=True),
        sa.Column("evidence_snippet", sa.Text(), nullable=True),
    )
    op.create_index("ix_skill_gaps_tenant_id", "skill_gaps", ["tenant_id"])
    op.create_index("ix_skill_gaps_analysis_id", "skill_gaps", ["analysis_id"])

    op.create_table(
        "roadmap_items",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("analysis_id", sa.String(length=36), sa.ForeignKey("analyses.id"), nullable=False),
        sa.Column("phase", sa.Integer(), nullable=True),
        sa.Column("phase_name", sa.String(length=50), nullable=True),
        sa.Column("title", sa.String(length=150), nullable=False),
        sa.Column("target_skill", sa.String(length=100), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("prerequisites", sa.JSON(), nullable=True),
        sa.Column("resources", sa.JSON(), nullable=True),
        sa.Column("priority", sa.Float(), nullable=True),
        sa.Column("completed", sa.Boolean(), nullable=True),
    )
    op.create_index("ix_roadmap_items_tenant_id", "roadmap_items", ["tenant_id"])
    op.create_index("ix_roadmap_items_analysis_id", "roadmap_items", ["analysis_id"])

    op.create_table(
        "agent_run_events",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("job_id", sa.String(length=64), nullable=False),
        sa.Column("sequence_number", sa.Integer(), nullable=True),
        sa.Column("agent_name", sa.String(length=50), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("progress_pct", sa.Integer(), nullable=True),
        sa.Column("details", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_agent_run_events_tenant_id", "agent_run_events", ["tenant_id"])
    op.create_index("ix_agent_run_events_job_id", "agent_run_events", ["job_id"])

    op.create_table(
        "outcomes",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("analysis_id", sa.String(length=36), nullable=False),
        sa.Column("target_role", sa.String(length=100), nullable=False),
        sa.Column("company", sa.String(length=100), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=True),
        sa.Column("predicted_readiness", sa.Float(), nullable=True),
        sa.Column("consent_research", sa.Boolean(), nullable=True),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("is_synthetic", sa.Boolean(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_outcomes_tenant_id", "outcomes", ["tenant_id"])
    op.create_index("ix_outcomes_user_id", "outcomes", ["user_id"])

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=True),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("resource_type", sa.String(length=50), nullable=False),
        sa.Column("resource_id", sa.String(length=64), nullable=True),
        sa.Column("ip_address", sa.String(length=50), nullable=True),
        sa.Column("request_id", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_audit_logs_tenant_id", "audit_logs", ["tenant_id"])

    op.create_table(
        "refresh_token_sessions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("family_id", sa.String(length=36), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("is_revoked", sa.Boolean(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("user_agent", sa.String(length=255), nullable=True),
        sa.Column("ip_address", sa.String(length=50), nullable=True),
    )
    op.create_index("ix_refresh_token_sessions_tenant_id", "refresh_token_sessions", ["tenant_id"])
    op.create_index("ix_refresh_token_sessions_user_id", "refresh_token_sessions", ["user_id"])
    op.create_index("ix_refresh_token_sessions_family_id", "refresh_token_sessions", ["family_id"])
    op.create_index("ix_refresh_token_sessions_token_hash", "refresh_token_sessions", ["token_hash"])

    op.create_table(
        "api_keys",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("prefix", sa.String(length=16), nullable=False),
        sa.Column("key_digest", sa.String(length=64), nullable=False),
        sa.Column("scopes", sa.JSON(), nullable=True),
        sa.Column("rate_tier", sa.String(length=50), nullable=True),
        sa.Column("is_revoked", sa.Boolean(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_api_keys_tenant_id", "api_keys", ["tenant_id"])
    op.create_index("ix_api_keys_user_id", "api_keys", ["user_id"])
    op.create_index("ix_api_keys_prefix", "api_keys", ["prefix"])
    op.create_index("ix_api_keys_key_digest", "api_keys", ["key_digest"])

    # Class C Row-Level Security: fail-closed when app.current_tenant is unset or empty.
    for tbl in CLASS_C_TENANT_TABLES:
        op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY;")
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{tbl} ON {tbl};")
        op.execute(f"""
            CREATE POLICY tenant_isolation_{tbl} ON {tbl}
            USING (tenant_id = NULLIF(current_setting('app.current_tenant', true), ''))
            WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant', true), ''));
        """)

    # Class B Hybrid Row-Level Security for jobs and job_requirements
    for tbl in ("jobs", "job_requirements"):
        op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY;")
        op.execute(f"DROP POLICY IF EXISTS hybrid_read_{tbl} ON {tbl};")
        op.execute(f"""
            CREATE POLICY hybrid_read_{tbl} ON {tbl}
            FOR SELECT
            USING (
                tenant_id IS NULL
                OR tenant_id = NULLIF(current_setting('app.current_tenant', true), '')
            );
        """)
        op.execute(f"DROP POLICY IF EXISTS tenant_write_{tbl} ON {tbl};")
        op.execute(f"""
            CREATE POLICY tenant_write_{tbl} ON {tbl}
            FOR ALL
            USING (tenant_id = NULLIF(current_setting('app.current_tenant', true), ''))
            WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant', true), ''));
        """)

    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'skillora_ingest') THEN
                DROP POLICY IF EXISTS ingest_public_jobs ON jobs;
                CREATE POLICY ingest_public_jobs ON jobs
                FOR ALL TO skillora_ingest
                USING (tenant_id IS NULL)
                WITH CHECK (tenant_id IS NULL);

                DROP POLICY IF EXISTS ingest_public_job_reqs ON job_requirements;
                CREATE POLICY ingest_public_job_reqs ON job_requirements
                FOR ALL TO skillora_ingest
                USING (tenant_id IS NULL)
                WITH CHECK (tenant_id IS NULL);
            END IF;
        END $$;
    """)

    # Append-only audit log immutability trigger
    op.execute("""
        CREATE OR REPLACE FUNCTION prevent_audit_log_modification()
        RETURNS TRIGGER AS $$
        BEGIN
            RAISE EXCEPTION 'Audit logs are immutable append-only records';
        END;
        $$ LANGUAGE plpgsql;
    """)
    op.execute("DROP TRIGGER IF EXISTS trg_audit_logs_immutable ON audit_logs;")
    op.execute("""
        CREATE TRIGGER trg_audit_logs_immutable
        BEFORE UPDATE OR DELETE ON audit_logs
        FOR EACH ROW
        EXECUTE FUNCTION prevent_audit_log_modification();
    """)

    # Pre-authentication SECURITY DEFINER lookup helpers for login & refresh under FORCE RLS
    op.execute("""
        CREATE OR REPLACE FUNCTION lookup_user_for_auth(p_blind_index TEXT)
        RETURNS TABLE(
            id VARCHAR(36),
            tenant_id VARCHAR(36),
            role VARCHAR(20),
            is_active BOOLEAN,
            password_hash VARCHAR(255)
        )
        SECURITY DEFINER
        SET search_path = public
        LANGUAGE plpgsql
        AS $$
        BEGIN
            RETURN QUERY
            SELECT u.id, u.tenant_id, u.role, u.is_active, u.password_hash
            FROM users u
            WHERE u.email_blind_index = p_blind_index
            LIMIT 1;
        END;
        $$;
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION lookup_refresh_session_for_auth(p_token_hash TEXT)
        RETURNS TABLE(
            id VARCHAR(36),
            tenant_id VARCHAR(36),
            user_id VARCHAR(36),
            family_id VARCHAR(36),
            is_revoked BOOLEAN,
            expires_at TIMESTAMPTZ
        )
        SECURITY DEFINER
        SET search_path = public
        LANGUAGE plpgsql
        AS $$
        BEGIN
            RETURN QUERY
            SELECT s.id, s.tenant_id, s.user_id, s.family_id, s.is_revoked, s.expires_at
            FROM refresh_token_sessions s
            WHERE s.token_hash = p_token_hash
            LIMIT 1;
        END;
        $$;
    """)


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS lookup_refresh_session_for_auth(TEXT);")
    op.execute("DROP FUNCTION IF EXISTS lookup_user_for_auth(TEXT);")
    op.execute("DROP TRIGGER IF EXISTS trg_audit_logs_immutable ON audit_logs;")
    op.execute("DROP FUNCTION IF EXISTS prevent_audit_log_modification();")

    for tbl in ("jobs", "job_requirements"):
        op.execute(f"DROP POLICY IF EXISTS tenant_write_{tbl} ON {tbl};")
        op.execute(f"DROP POLICY IF EXISTS hybrid_read_{tbl} ON {tbl};")
        op.execute(f"ALTER TABLE {tbl} NO FORCE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {tbl} DISABLE ROW LEVEL SECURITY;")

    for tbl in reversed(CLASS_C_TENANT_TABLES):
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{tbl} ON {tbl};")
        op.execute(f"ALTER TABLE {tbl} NO FORCE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {tbl} DISABLE ROW LEVEL SECURITY;")

    op.drop_table("api_keys")
    op.drop_table("refresh_token_sessions")
    op.drop_table("audit_logs")
    op.drop_table("outcomes")
    op.drop_table("agent_run_events")
    op.drop_table("roadmap_items")
    op.drop_table("skill_gaps")
    op.drop_table("analyses")
    op.drop_table("candidate_skills")
    op.drop_table("resumes")
    op.drop_table("job_requirements")
    op.drop_table("jobs")
    op.drop_table("market_trends")
    op.drop_table("skills")
    op.drop_table("users")
    op.drop_table("tenants")

