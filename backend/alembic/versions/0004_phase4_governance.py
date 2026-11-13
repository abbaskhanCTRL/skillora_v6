"""Phase 4 governance, outcomes, notifications, consent records, recruiter shares, and pgcrypto PII backfill.

Revision ID: 0004_phase4_governance
Revises: 0003_phase3_candidate_intel
Create Date: 2026-11-12
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "0004_phase4_governance"
down_revision: Union[str, Sequence[str], None] = "0003_phase3_candidate_intel"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CLASS_C_NEW_TABLES = [
    "notifications",
    "consent_records",
    "recruiter_review_notes",
]


def _resolve_pii_key() -> str | None:
    try:
        from app.core.pii import get_pii_encryption_key
        key = get_pii_encryption_key()
        if key and len(key) >= 16 and "change_me" not in key.lower():
            return key
    except Exception:
        pass
    return None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto;")

    # 1. Users: widen email to Text for AES-256 pgcrypto hex ciphertext and add deletion timestamps
    op.alter_column(
        "users",
        "email",
        type_=sa.Text(),
        existing_type=sa.String(length=255),
        existing_nullable=False,
    )
    op.add_column("users", sa.Column("deletion_requested_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))

    # 2. Outcomes: full application lifecycle, nullable analysis_id, opt-in consent default False
    op.alter_column("outcomes", "analysis_id", nullable=True, existing_type=sa.String(length=36))
    op.alter_column("outcomes", "predicted_readiness", nullable=True, existing_type=sa.Float())
    op.alter_column(
        "outcomes",
        "consent_research",
        server_default=sa.false(),
        existing_type=sa.Boolean(),
        existing_nullable=True,
    )
    op.add_column("outcomes", sa.Column("job_id", sa.String(length=36), nullable=True))
    op.add_column("outcomes", sa.Column("company_name", sa.String(length=200), nullable=True))
    op.add_column("outcomes", sa.Column("application_date", sa.DateTime(timezone=True), nullable=True))
    op.add_column("outcomes", sa.Column("status_updated_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("outcomes", sa.Column("milestones", sa.JSON(), nullable=True))
    op.add_column("outcomes", sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("outcomes", sa.Column("consent_version", sa.String(length=32), nullable=True))
    op.add_column("outcomes", sa.Column("consent_updated_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("outcomes", sa.Column("consent_revoked_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("outcomes", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_outcomes_analysis_id", "outcomes", ["analysis_id"])
    op.create_index("ix_outcomes_job_id", "outcomes", ["job_id"])
    op.execute(
        "UPDATE outcomes SET "
        "status_updated_at = COALESCE(status_updated_at, created_at, NOW()), "
        "updated_at = COALESCE(updated_at, created_at, NOW()), "
        "milestones = COALESCE(milestones, '[]'::json);"
    )

    # 3. Persistent Notifications (Class C RLS)
    op.create_table(
        "notifications",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("notification_type", sa.String(length=60), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("resource_type", sa.String(length=60), nullable=True),
        sa.Column("resource_id", sa.String(length=64), nullable=True),
        sa.Column("dedup_key", sa.String(length=180), nullable=True),
        sa.Column("delivery_status", sa.String(length=30), nullable=False, server_default="delivered"),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("user_id", "dedup_key", name="uq_notifications_user_dedup"),
    )
    op.create_index("ix_notifications_tenant_id", "notifications", ["tenant_id"])
    op.create_index("ix_notifications_user_id", "notifications", ["user_id"])
    op.create_index("ix_notifications_notification_type", "notifications", ["notification_type"])
    op.create_index("ix_notifications_created_at", "notifications", ["created_at"])

    # 4. Granular Consent Records (Class C RLS)
    op.create_table(
        "consent_records",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("purpose", sa.String(length=60), nullable=False),
        sa.Column("granted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("version", sa.String(length=32), nullable=False, server_default="1.0"),
        sa.Column("granted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("user_id", "purpose", name="uq_consent_records_user_purpose"),
    )
    op.create_index("ix_consent_records_tenant_id", "consent_records", ["tenant_id"])
    op.create_index("ix_consent_records_user_id", "consent_records", ["user_id"])
    op.create_index("ix_consent_records_purpose", "consent_records", ["purpose"])

    # 5. Candidate Shares (Scoped dual-tenant read policy: candidate owns writes, target recruiter can read)
    op.create_table(
        "candidate_shares",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("candidate_user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("recruiter_user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("recruiter_tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("shared_resources", sa.JSON(), nullable=True),
        sa.Column("permission_scope", sa.String(length=40), nullable=False, server_default="read_only"),
        sa.Column("consent_version", sa.String(length=32), nullable=False, server_default="1.0"),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="active"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_accessed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_candidate_shares_tenant_id", "candidate_shares", ["tenant_id"])
    op.create_index("ix_candidate_shares_candidate_user_id", "candidate_shares", ["candidate_user_id"])
    op.create_index("ix_candidate_shares_recruiter_user_id", "candidate_shares", ["recruiter_user_id"])
    op.create_index("ix_candidate_shares_recruiter_tenant_id", "candidate_shares", ["recruiter_tenant_id"])

    # 6. Recruiter Advisory Review Notes (Class C RLS on recruiter's tenant_id)
    op.create_table(
        "recruiter_review_notes",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("recruiter_user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("share_id", sa.String(length=36), sa.ForeignKey("candidate_shares.id", ondelete="CASCADE"), nullable=False),
        sa.Column("candidate_user_id", sa.String(length=36), nullable=False),
        sa.Column("job_id", sa.String(length=36), nullable=True),
        sa.Column("advisory_summary", sa.Text(), nullable=False),
        sa.Column("interview_focus", sa.JSON(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_recruiter_review_notes_tenant_id", "recruiter_review_notes", ["tenant_id"])
    op.create_index("ix_recruiter_review_notes_recruiter_user_id", "recruiter_review_notes", ["recruiter_user_id"])
    op.create_index("ix_recruiter_review_notes_share_id", "recruiter_review_notes", ["share_id"])
    op.create_index("ix_recruiter_review_notes_candidate_user_id", "recruiter_review_notes", ["candidate_user_id"])
    op.create_index("ix_recruiter_review_notes_job_id", "recruiter_review_notes", ["job_id"])

    # 7. Enable strict Class C RLS and grant runtime DML privileges
    for tbl in CLASS_C_NEW_TABLES:
        op.execute(f"GRANT ALL PRIVILEGES ON {tbl} TO skillora_app;")
        op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY;")
        op.execute(
            f"CREATE POLICY tenant_isolation_policy ON {tbl} FOR ALL TO skillora_app "
            f"USING (tenant_id = NULLIF(current_setting('app.current_tenant', true), '')) "
            f"WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant', true), ''));"
        )

    op.execute("GRANT ALL PRIVILEGES ON candidate_shares TO skillora_app;")
    op.execute("ALTER TABLE candidate_shares ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE candidate_shares FORCE ROW LEVEL SECURITY;")
    op.execute(
        "CREATE POLICY candidate_shares_scoped_policy ON candidate_shares FOR ALL TO skillora_app "
        "USING (tenant_id = NULLIF(current_setting('app.current_tenant', true), '') "
        "OR recruiter_tenant_id = NULLIF(current_setting('app.current_tenant', true), '')) "
        "WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant', true), ''));"
    )

    # 8. Non-destructive pgcrypto AES-256 PII encryption backfill
    pii_key = _resolve_pii_key()
    if pii_key:
        bind = op.get_bind()
        for tbl, col in [("users", "email"), ("resumes", "raw_text"), ("outcomes", "comment")]:
            bind.execute(
                sa.text(
                    f"""
                    UPDATE {tbl}
                    SET {col} = encode(pgp_sym_encrypt({col}::text, :key, 'cipher-algo=aes256'), 'hex')
                    WHERE {col} IS NOT NULL
                      AND {col} <> ''
                      AND NOT ({col} ~ '^[0-9a-fA-F]+$' AND length({col}) > 64)
                    """
                ),
                {"key": pii_key},
            )


def downgrade() -> None:
    pii_key = _resolve_pii_key()
    if pii_key:
        bind = op.get_bind()
        for tbl, col in [("users", "email"), ("resumes", "raw_text"), ("outcomes", "comment")]:
            bind.execute(
                sa.text(
                    f"""
                    UPDATE {tbl}
                    SET {col} = pgp_sym_decrypt(decode({col}, 'hex'), :key)
                    WHERE {col} IS NOT NULL
                      AND {col} ~ '^[0-9a-fA-F]+$'
                      AND length({col}) > 64
                    """
                ),
                {"key": pii_key},
            )

    for tbl in reversed(CLASS_C_NEW_TABLES):
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation_policy ON {tbl};")
        op.drop_table(tbl)

    op.execute("DROP POLICY IF EXISTS candidate_shares_scoped_policy ON candidate_shares;")
    op.drop_table("candidate_shares")

    op.drop_index("ix_outcomes_job_id", table_name="outcomes")
    op.drop_index("ix_outcomes_analysis_id", table_name="outcomes")
    for col in [
        "updated_at",
        "consent_revoked_at",
        "consent_updated_at",
        "consent_version",
        "is_archived",
        "milestones",
        "status_updated_at",
        "application_date",
        "company_name",
        "job_id",
    ]:
        op.drop_column("outcomes", col)

    op.alter_column(
        "outcomes",
        "consent_research",
        server_default=sa.true(),
        existing_type=sa.Boolean(),
        existing_nullable=True,
    )
    op.alter_column("outcomes", "analysis_id", nullable=False, existing_type=sa.String(length=36))

    op.drop_column("users", "deleted_at")
    op.drop_column("users", "deletion_requested_at")
    op.alter_column(
        "users",
        "email",
        type_=sa.String(length=255),
        existing_type=sa.Text(),
        existing_nullable=False,
    )

