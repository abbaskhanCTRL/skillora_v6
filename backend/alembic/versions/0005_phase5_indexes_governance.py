"""Phase 5 performance indexes, pgvector job embeddings, model/prompt lineage, agent trace/cancel, and user feedback table.

Revision ID: 0005_phase5_indexes_governance
Revises: 0004_phase4_governance
Create Date: 2026-11-12
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "0005_phase5_indexes_governance"
down_revision: Union[str, Sequence[str], None] = "0004_phase4_governance"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector;")

    # 1. Jobs: pgvector(384) embedding column + HNSW cosine index + public/active composite partial index
    op.execute("ALTER TABLE jobs ADD COLUMN IF NOT EXISTS embedding vector(384);")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_jobs_embedding_hnsw "
        "ON jobs USING hnsw (embedding vector_cosine_ops);"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_jobs_public_active_posted "
        "ON jobs (is_public, is_active, posted_at DESC, created_at DESC) "
        "WHERE tenant_id IS NULL;"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_job_requirements_job_skill "
        "ON job_requirements (job_id, canonical_id, skill_name);"
    )

    # 2. High-growth tenant query composite indexes
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_analyses_tenant_user_created "
        "ON analyses (tenant_id, user_id, created_at DESC);"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_outcomes_tenant_user_created "
        "ON outcomes (tenant_id, user_id, created_at DESC);"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_agent_run_events_job_seq "
        "ON agent_run_events (job_id, sequence_number ASC);"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_notifications_user_read_created "
        "ON notifications (user_id, is_read, created_at DESC);"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_audit_logs_tenant_created "
        "ON audit_logs (tenant_id, created_at DESC);"
    )

    # 3. Analyses: model, taxonomy, extractor, prompt version lineage (nullable/defaulted for legacy compatibility)
    op.add_column(
        "analyses",
        sa.Column("embedding_model", sa.String(length=80), nullable=True, server_default="all-MiniLM-L6-v2"),
    )
    op.add_column(
        "analyses",
        sa.Column("taxonomy_version", sa.String(length=40), nullable=True, server_default="1.0"),
    )
    op.add_column(
        "analyses",
        sa.Column("extractor_version", sa.String(length=40), nullable=True, server_default="1.0"),
    )
    op.add_column(
        "analyses",
        sa.Column("prompt_version", sa.String(length=40), nullable=True, server_default="copilot-v1"),
    )
    op.add_column(
        "analyses",
        sa.Column("config_hash", sa.String(length=64), nullable=True),
    )

    # 4. AgentRun: orchestrator config version, cancellation bit, structured execution trace
    op.add_column(
        "agent_runs",
        sa.Column("config_version", sa.String(length=40), nullable=True, server_default="orchestrator-v2"),
    )
    op.add_column(
        "agent_runs",
        sa.Column("cancelled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column(
        "agent_runs",
        sa.Column("execution_trace", sa.JSON(), nullable=True),
    )

    # 5. UserFeedback table (Class C RLS; review-only, never mutates global taxonomy automatically)
    op.create_table(
        "user_feedback",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("target_type", sa.String(length=50), nullable=False),
        sa.Column("target_id", sa.String(length=80), nullable=True),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("category", sa.String(length=60), nullable=False, server_default="quality"),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("review_status", sa.String(length=30), nullable=False, server_default="pending_review"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_user_feedback_tenant_id", "user_feedback", ["tenant_id"])
    op.create_index("ix_user_feedback_user_id", "user_feedback", ["user_id"])
    op.create_index("ix_user_feedback_target_type", "user_feedback", ["target_type"])
    op.create_index("ix_user_feedback_target_id", "user_feedback", ["target_id"])
    op.create_index("ix_user_feedback_created_at", "user_feedback", ["created_at"])

    op.execute("GRANT ALL PRIVILEGES ON TABLE user_feedback TO skillora_app;")
    op.execute("ALTER TABLE user_feedback ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE user_feedback FORCE ROW LEVEL SECURITY;")
    op.execute("DROP POLICY IF EXISTS tenant_isolation_policy ON user_feedback;")
    op.execute(
        """
        CREATE POLICY tenant_isolation_policy ON user_feedback
        FOR ALL
        TO skillora_app
        USING (tenant_id = NULLIF(current_setting('app.current_tenant', true), ''))
        WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant', true), ''));
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS tenant_isolation_policy ON user_feedback;")
    op.drop_table("user_feedback")

    op.drop_column("agent_runs", "execution_trace")
    op.drop_column("agent_runs", "cancelled")
    op.drop_column("agent_runs", "config_version")

    op.drop_column("analyses", "config_hash")
    op.drop_column("analyses", "prompt_version")
    op.drop_column("analyses", "extractor_version")
    op.drop_column("analyses", "taxonomy_version")
    op.drop_column("analyses", "embedding_model")

    op.execute("DROP INDEX IF EXISTS ix_audit_logs_tenant_created;")
    op.execute("DROP INDEX IF EXISTS ix_notifications_user_read_created;")
    op.execute("DROP INDEX IF EXISTS ix_agent_run_events_job_seq;")
    op.execute("DROP INDEX IF EXISTS ix_outcomes_tenant_user_created;")
    op.execute("DROP INDEX IF EXISTS ix_analyses_tenant_user_created;")
    op.execute("DROP INDEX IF EXISTS ix_job_requirements_job_skill;")
    op.execute("DROP INDEX IF EXISTS ix_jobs_public_active_posted;")
    op.execute("DROP INDEX IF EXISTS ix_jobs_embedding_hnsw;")
    op.execute("ALTER TABLE jobs DROP COLUMN IF EXISTS embedding;")

