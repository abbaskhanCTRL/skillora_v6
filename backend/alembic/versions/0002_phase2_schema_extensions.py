"""Phase 2 job ingestion metadata, market provenance, taxonomy uniqueness, and persistent agent runs.

Revision ID: 0002_phase2_schema_extensions
Revises: 0001_baseline_schema_rls
Create Date: 2026-11-12
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "0002_phase2_schema_extensions"
down_revision: Union[str, Sequence[str], None] = "0001_baseline_schema_rls"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Taxonomy canonical_id uniqueness
    op.create_unique_constraint("uq_skills_canonical_id", "skills", ["canonical_id"])

    # 2. Extend market_trends provenance columns
    op.add_column("market_trends", sa.Column("observation_count", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("market_trends", sa.Column("data_provenance", sa.String(length=40), nullable=True, server_default="historical"))

    # 3. Extend jobs for free ingestion, deduplication, nullable salary/experience, and provenance
    op.alter_column("jobs", "company", type_=sa.String(length=200), existing_type=sa.String(length=100), existing_nullable=False)
    op.alter_column("jobs", "location", type_=sa.String(length=200), existing_type=sa.String(length=100), existing_nullable=True)
    op.alter_column("jobs", "years_required", nullable=True, existing_type=sa.Float())

    op.add_column("jobs", sa.Column("employer_name", sa.String(length=200), nullable=True))
    op.add_column("jobs", sa.Column("country", sa.String(length=80), nullable=True))
    op.add_column("jobs", sa.Column("employment_type", sa.String(length=60), nullable=True))
    op.add_column("jobs", sa.Column("salary_min", sa.Float(), nullable=True))
    op.add_column("jobs", sa.Column("salary_max", sa.Float(), nullable=True))
    op.add_column("jobs", sa.Column("salary_currency", sa.String(length=10), nullable=True))
    op.add_column("jobs", sa.Column("salary_period", sa.String(length=20), nullable=True))
    op.add_column("jobs", sa.Column("salary_source", sa.String(length=60), nullable=True))
    op.add_column("jobs", sa.Column("url", sa.String(length=1024), nullable=True))
    op.add_column("jobs", sa.Column("external_id", sa.String(length=160), nullable=True))
    op.add_column("jobs", sa.Column("fingerprint", sa.String(length=64), nullable=True))
    op.add_column("jobs", sa.Column("data_provenance", sa.String(length=40), nullable=False, server_default="manual"))
    op.add_column("jobs", sa.Column("ingestion_metadata", sa.JSON(), nullable=True))
    op.add_column("jobs", sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column("jobs", sa.Column("posted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("jobs", sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("jobs", sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True))

    op.create_index("ix_jobs_country", "jobs", ["country"])
    op.create_index("ix_jobs_fingerprint", "jobs", ["fingerprint"])
    op.create_index("ix_jobs_posted_at", "jobs", ["posted_at"])
    op.create_index(
        "ix_jobs_source_external_id_unique",
        "jobs",
        ["source", "external_id"],
        unique=True,
        postgresql_where=sa.text("external_id IS NOT NULL"),
    )
    op.create_index(
        "ix_jobs_public_fingerprint_unique",
        "jobs",
        ["fingerprint"],
        unique=True,
        postgresql_where=sa.text("tenant_id IS NULL AND fingerprint IS NOT NULL"),
    )

    # 4. Persistent AgentRun table with Class C tenant isolation RLS
    op.create_table(
        "agent_runs",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("resume_id", sa.String(length=36), nullable=True),
        sa.Column("job_id", sa.String(length=36), nullable=True),
        sa.Column("analysis_id", sa.String(length=36), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="pending"),
        sa.Column("current_agent", sa.String(length=60), nullable=True),
        sa.Column("progress_pct", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("warnings", sa.JSON(), nullable=True),
        sa.Column("agent_states", sa.JSON(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_agent_runs_tenant_id", "agent_runs", ["tenant_id"])
    op.create_index("ix_agent_runs_user_id", "agent_runs", ["user_id"])

    op.execute("ALTER TABLE agent_runs ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE agent_runs FORCE ROW LEVEL SECURITY;")
    op.execute("DROP POLICY IF EXISTS tenant_isolation_agent_runs ON agent_runs;")
    op.execute("""
        CREATE POLICY tenant_isolation_agent_runs ON agent_runs
        USING (tenant_id = NULLIF(current_setting('app.current_tenant', true), ''))
        WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant', true), ''));
    """)
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'skillora_app') THEN
                GRANT ALL PRIVILEGES ON TABLE agent_runs TO skillora_app;
            END IF;
        END $$;
    """)


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS tenant_isolation_agent_runs ON agent_runs;")
    op.drop_index("ix_agent_runs_user_id", table_name="agent_runs")
    op.drop_index("ix_agent_runs_tenant_id", table_name="agent_runs")
    op.drop_table("agent_runs")

    op.drop_index("ix_jobs_public_fingerprint_unique", table_name="jobs")
    op.drop_index("ix_jobs_source_external_id_unique", table_name="jobs")
    op.drop_index("ix_jobs_posted_at", table_name="jobs")
    op.drop_index("ix_jobs_fingerprint", table_name="jobs")
    op.drop_index("ix_jobs_country", table_name="jobs")

    for col in (
        "last_verified_at",
        "fetched_at",
        "posted_at",
        "is_active",
        "ingestion_metadata",
        "data_provenance",
        "fingerprint",
        "external_id",
        "url",
        "salary_source",
        "salary_period",
        "salary_currency",
        "salary_max",
        "salary_min",
        "employment_type",
        "country",
        "employer_name",
    ):
        op.drop_column("jobs", col)

    op.alter_column("jobs", "location", type_=sa.String(length=100), existing_type=sa.String(length=200), existing_nullable=True)
    op.alter_column("jobs", "company", type_=sa.String(length=100), existing_type=sa.String(length=200), existing_nullable=False)

    op.drop_column("market_trends", "data_provenance")
    op.drop_column("market_trends", "observation_count")
    op.drop_constraint("uq_skills_canonical_id", "skills", type_="unique")

