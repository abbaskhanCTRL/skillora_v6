"""Phase 6 advanced career intelligence, longitudinal history, strategy plans, market alerts,
learning ecosystem, portfolio artifacts, passport share links, copilot proposals, integrations, and analytics.

Revision ID: 0006_phase6_intelligence
Revises: 0005_phase5_indexes_governance
Create Date: 2026-11-12
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "0006_phase6_intelligence"
down_revision: Union[str, Sequence[str], None] = "0005_phase5_indexes_governance"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_CLASS_C_TABLES = [
    "evidence_conflict_decisions",
    "skill_history_events",
    "career_plans",
    "career_milestones",
    "market_alert_subscriptions",
    "market_alert_events",
    "learning_resource_progress",
    "portfolio_artifacts",
    "passport_share_links",
    "copilot_action_proposals",
    "external_integration_tokens",
    "webhook_endpoints",
    "webhook_deliveries",
    "product_analytics_events",
]


def _apply_class_c_rls(tbl: str) -> None:
    op.execute(f"GRANT ALL PRIVILEGES ON TABLE {tbl} TO skillora_app;")
    op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")
    op.execute(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY;")
    op.execute(f"DROP POLICY IF EXISTS tenant_isolation_policy ON {tbl};")
    op.execute(
        f"""
        CREATE POLICY tenant_isolation_policy ON {tbl}
        FOR ALL
        TO skillora_app
        USING (tenant_id = NULLIF(current_setting('app.current_tenant', true), ''))
        WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant', true), ''));
        """
    )


def upgrade() -> None:
    # 1. Non-destructive Phase 6 columns on existing tables
    op.add_column("agent_runs", sa.Column("collaboration_plan", sa.JSON(), nullable=True))
    op.add_column("agent_runs", sa.Column("verification_summary", sa.JSON(), nullable=True))
    op.add_column(
        "agent_runs",
        sa.Column("approval_status", sa.String(length=30), nullable=True, server_default="not_required"),
    )

    op.add_column(
        "simulation_scenarios",
        sa.Column("scenario_type", sa.String(length=40), nullable=True, server_default="skill_upgrade"),
    )
    op.add_column("simulation_scenarios", sa.Column("strategy_mode", sa.String(length=40), nullable=True))
    op.add_column(
        "simulation_scenarios",
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column("simulation_scenarios", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("simulation_scenarios", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))

    op.add_column(
        "user_feedback",
        sa.Column("severity", sa.String(length=20), nullable=False, server_default="medium"),
    )
    op.add_column("user_feedback", sa.Column("priority_score", sa.Float(), nullable=True))
    op.add_column("user_feedback", sa.Column("duplicate_of_id", sa.String(length=36), nullable=True))
    op.add_column("user_feedback", sa.Column("bug_reference", sa.String(length=100), nullable=True))
    op.add_column("user_feedback", sa.Column("resolution_note", sa.Text(), nullable=True))
    op.add_column("user_feedback", sa.Column("reviewed_by", sa.String(length=36), nullable=True))
    op.add_column("user_feedback", sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))

    # 2. Task A: Evidence Conflict Decisions
    op.create_table(
        "evidence_conflict_decisions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("conflict_key", sa.String(length=160), nullable=False),
        sa.Column("conflict_type", sa.String(length=60), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="pending"),
        sa.Column("resolution_note", sa.Text(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("user_id", "conflict_key", name="uq_evidence_conflict_user_key"),
    )
    op.create_index("ix_evidence_conflict_decisions_tenant_id", "evidence_conflict_decisions", ["tenant_id"])
    op.create_index("ix_evidence_conflict_decisions_user_id", "evidence_conflict_decisions", ["user_id"])

    # 3. Task B: Longitudinal Skill History Events
    op.create_table(
        "skill_history_events",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("canonical_skill_id", sa.String(length=100), nullable=False),
        sa.Column("skill_name", sa.String(length=120), nullable=False),
        sa.Column("event_type", sa.String(length=50), nullable=False),
        sa.Column("source_type", sa.String(length=50), nullable=False),
        sa.Column("source_id", sa.String(length=64), nullable=True),
        sa.Column("proficiency_value", sa.Float(), nullable=True),
        sa.Column("assessment_version", sa.String(length=20), nullable=True),
        sa.Column("rubric_version", sa.String(length=20), nullable=True),
        sa.Column("details", sa.JSON(), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_skill_history_events_tenant_user", "skill_history_events", ["tenant_id", "user_id", "recorded_at"])
    op.create_index("ix_skill_history_events_skill", "skill_history_events", ["canonical_skill_id"])

    # 4. Task C: Career Plans & Milestones
    op.create_table(
        "career_plans",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("pathway_id", sa.String(length=80), nullable=False),
        sa.Column("target_role", sa.String(length=180), nullable=False),
        sa.Column("stages", sa.JSON(), nullable=True),
        sa.Column("assumptions", sa.JSON(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("revision_history", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_career_plans_tenant_user", "career_plans", ["tenant_id", "user_id"])

    op.create_table(
        "career_milestones",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("plan_id", sa.String(length=36), sa.ForeignKey("career_plans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("milestone_type", sa.String(length=50), nullable=False),
        sa.Column("target_skill", sa.String(length=120), nullable=True),
        sa.Column("linked_record_type", sa.String(length=50), nullable=True),
        sa.Column("linked_record_id", sa.String(length=80), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="pending"),
        sa.Column("due_date", sa.String(length=30), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_career_milestones_plan_id", "career_milestones", ["plan_id"])

    # 5. Task D: Market Alert Subscriptions & Real Ingestion Alert Events
    op.create_table(
        "market_alert_subscriptions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("watch_type", sa.String(length=20), nullable=False),
        sa.Column("watch_value", sa.String(length=160), nullable=False),
        sa.Column("location_filter", sa.String(length=120), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_market_alert_subs_user", "market_alert_subscriptions", ["tenant_id", "user_id"])

    op.create_table(
        "market_alert_events",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("subscription_id", sa.String(length=36), sa.ForeignKey("market_alert_subscriptions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("matched_job_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("sample_job_ids", sa.JSON(), nullable=True),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_market_alert_events_sub", "market_alert_events", ["subscription_id", "created_at"])

    # 6. Task F: Learning Resources (Class B hybrid) & Progress (Class C)
    op.create_table(
        "learning_resources",
        sa.Column("id", sa.String(length=100), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), nullable=True),
        sa.Column("user_id", sa.String(length=36), nullable=True),
        sa.Column("title", sa.String(length=220), nullable=False),
        sa.Column("provider", sa.String(length=120), nullable=False),
        sa.Column("subject", sa.String(length=120), nullable=False),
        sa.Column("canonical_skills", sa.JSON(), nullable=True),
        sa.Column("difficulty", sa.String(length=30), nullable=False, server_default="intermediate"),
        sa.Column("resource_type", sa.String(length=40), nullable=False, server_default="official_docs"),
        sa.Column("url", sa.String(length=512), nullable=False),
        sa.Column("pricing_status", sa.String(length=30), nullable=False, server_default="free_verified"),
        sa.Column("language", sa.String(length=20), nullable=False, server_default="en"),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verification_status", sa.String(length=30), nullable=False, server_default="verified"),
        sa.Column("provenance", sa.String(length=80), nullable=False, server_default="curated_open_docs"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_learning_resources_tenant", "learning_resources", ["tenant_id"])

    op.create_table(
        "learning_resource_progress",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("resource_id", sa.String(length=100), sa.ForeignKey("learning_resources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("roadmap_item_id", sa.String(length=36), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="saved"),
        sa.Column("completion_source", sa.String(length=40), nullable=False, server_default="user_reported"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("user_id", "resource_id", name="uq_learning_progress_user_resource"),
    )

    # 7. Task G: Portfolio Artifacts
    op.create_table(
        "portfolio_artifacts",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("source_type", sa.String(length=40), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("url", sa.String(length=512), nullable=True),
        sa.Column("external_owner", sa.String(length=120), nullable=True),
        sa.Column("repo_name", sa.String(length=200), nullable=True),
        sa.Column("contribution_role", sa.String(length=120), nullable=True),
        sa.Column("user_confirmed_contribution", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
        sa.Column("inferred_skills", sa.JSON(), nullable=True),
        sa.Column("confirmed_skills", sa.JSON(), nullable=True),
        sa.Column("documentation_excerpt", sa.Text(), nullable=True),
        sa.Column("shared_with_recruiters", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_portfolio_artifacts_user", "portfolio_artifacts", ["tenant_id", "user_id"])

    # 8. Task H: Passport Share Links
    op.create_table(
        "passport_share_links",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("token_hash", sa.String(length=128), nullable=False, unique=True),
        sa.Column("label", sa.String(length=160), nullable=False, server_default="Portable Skill Passport Share"),
        sa.Column("selected_sections", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="active"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("access_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_accessed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_passport_share_links_user", "passport_share_links", ["tenant_id", "user_id"])

    # 9. Task I: Copilot Action Proposals
    op.create_table(
        "copilot_action_proposals",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("session_id", sa.String(length=36), nullable=True),
        sa.Column("action_type", sa.String(length=60), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="pending_approval"),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("result_record_id", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_copilot_action_proposals_user", "copilot_action_proposals", ["tenant_id", "user_id"])

    # 10. Task L & M: Integration Tokens, Webhooks, Product Analytics
    op.create_table(
        "external_integration_tokens",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("provider", sa.String(length=60), nullable=False),
        sa.Column("label", sa.String(length=120), nullable=False),
        sa.Column("encrypted_token", sa.Text(), nullable=False),
        sa.Column("scopes", sa.JSON(), nullable=True),
        sa.Column("is_revoked", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "webhook_endpoints",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("url", sa.String(length=512), nullable=False),
        sa.Column("events", sa.JSON(), nullable=True),
        sa.Column("encrypted_secret", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("secret_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "webhook_deliveries",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("endpoint_id", sa.String(length=36), sa.ForeignKey("webhook_endpoints.id", ondelete="CASCADE"), nullable=False),
        sa.Column("delivery_id", sa.String(length=80), nullable=False, unique=True),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("payload_json", sa.JSON(), nullable=True),
        sa.Column("signature_header", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="recorded"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("response_code", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "product_analytics_events",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("feature", sa.String(length=60), nullable=False),
        sa.Column("action", sa.String(length=60), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_product_analytics_feature_created", "product_analytics_events", ["feature", "created_at"])

    for tbl in _CLASS_C_TABLES:
        _apply_class_c_rls(tbl)

    # Class B Hybrid RLS on learning_resources (tenant_id IS NULL readable by all; private user resources tenant-isolated)
    op.execute("GRANT ALL PRIVILEGES ON TABLE learning_resources TO skillora_app;")
    op.execute("ALTER TABLE learning_resources ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE learning_resources FORCE ROW LEVEL SECURITY;")
    op.execute("DROP POLICY IF EXISTS hybrid_learning_resources_policy ON learning_resources;")
    op.execute(
        """
        CREATE POLICY hybrid_learning_resources_policy ON learning_resources
        FOR ALL
        TO skillora_app
        USING (tenant_id IS NULL OR tenant_id = NULLIF(current_setting('app.current_tenant', true), ''))
        WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant', true), ''));
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS hybrid_learning_resources_policy ON learning_resources;")
    for tbl in reversed(_CLASS_C_TABLES):
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation_policy ON {tbl};")
        op.drop_table(tbl)
    op.drop_table("learning_resources")

    op.drop_column("user_feedback", "reviewed_at")
    op.drop_column("user_feedback", "reviewed_by")
    op.drop_column("user_feedback", "resolution_note")
    op.drop_column("user_feedback", "bug_reference")
    op.drop_column("user_feedback", "duplicate_of_id")
    op.drop_column("user_feedback", "priority_score")
    op.drop_column("user_feedback", "severity")

    op.drop_column("simulation_scenarios", "updated_at")
    op.drop_column("simulation_scenarios", "deleted_at")
    op.drop_column("simulation_scenarios", "is_deleted")
    op.drop_column("simulation_scenarios", "strategy_mode")
    op.drop_column("simulation_scenarios", "scenario_type")

    op.drop_column("agent_runs", "approval_status")
    op.drop_column("agent_runs", "verification_summary")
    op.drop_column("agent_runs", "collaboration_plan")
