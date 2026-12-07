"""Phase 8 career role catalog, canonical roles, aliases, and skill requirements.

Revision ID: 0008_phase8_career_role_catalog
Revises: 0007_phase7_institutional
Create Date: 2026-11-19
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "0008_phase8_career_role_catalog"
down_revision: Union[str, Sequence[str], None] = "0007_phase7_institutional"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. career_roles table
    op.create_table(
        "career_roles",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("title", sa.String(length=150), nullable=False),
        sa.Column("normalized_title", sa.String(length=150), nullable=False),
        sa.Column("slug", sa.String(length=150), nullable=False),
        sa.Column("industry", sa.String(length=100), nullable=False),
        sa.Column("domain", sa.String(length=100), nullable=False),
        sa.Column("role_family", sa.String(length=100), nullable=False),
        sa.Column("specialization", sa.String(length=100), nullable=True),
        sa.Column("experience_level", sa.String(length=50), server_default="Mid-Level", nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("source", sa.String(length=50), server_default="Skillora Curated", nullable=False),
        sa.Column("source_code", sa.String(length=50), nullable=True),
        sa.Column("region", sa.String(length=50), server_default="Global", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_career_roles_title", "career_roles", ["title"], unique=True)
    op.create_index("ix_career_roles_normalized_title", "career_roles", ["normalized_title"])
    op.create_index("ix_career_roles_slug", "career_roles", ["slug"], unique=True)
    op.create_index("ix_career_roles_industry", "career_roles", ["industry"])
    op.create_index("ix_career_roles_domain", "career_roles", ["domain"])
    op.create_index("ix_career_roles_role_family", "career_roles", ["role_family"])
    op.create_index("ix_career_roles_is_active", "career_roles", ["is_active"])

    # 2. career_role_aliases table
    op.create_table(
        "career_role_aliases",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column(
            "role_id",
            sa.String(length=64),
            sa.ForeignKey("career_roles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("alias_title", sa.String(length=150), nullable=False),
        sa.Column("normalized_alias", sa.String(length=150), nullable=False),
        sa.Column("region", sa.String(length=50), server_default="Global", nullable=False),
        sa.Column("is_primary", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.create_index("ix_career_role_aliases_role_id", "career_role_aliases", ["role_id"])
    op.create_index("ix_career_role_aliases_alias_title", "career_role_aliases", ["alias_title"])
    op.create_index("ix_career_role_aliases_normalized_alias", "career_role_aliases", ["normalized_alias"])

    # 3. career_role_requirements table
    op.create_table(
        "career_role_requirements",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column(
            "role_id",
            sa.String(length=64),
            sa.ForeignKey("career_roles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("skill_name", sa.String(length=100), nullable=False),
        sa.Column("canonical_skill_id", sa.String(length=100), nullable=True),
        sa.Column("importance", sa.String(length=30), server_default="required", nullable=False),
        sa.Column("expected_level", sa.Float(), server_default=sa.text("0.70"), nullable=False),
        sa.Column("min_years", sa.Float(), nullable=True),
        sa.Column("weight", sa.Float(), server_default=sa.text("1.0"), nullable=False),
    )
    op.create_index("ix_career_role_reqs_role_id", "career_role_requirements", ["role_id"])
    op.create_index("ix_career_role_reqs_skill_name", "career_role_requirements", ["skill_name"])
    op.create_index("ix_career_role_reqs_canonical_skill_id", "career_role_requirements", ["canonical_skill_id"])

    # 4. Grants to application role
    op.execute("GRANT ALL PRIVILEGES ON TABLE career_roles TO skillora_app;")
    op.execute("GRANT ALL PRIVILEGES ON TABLE career_role_aliases TO skillora_app;")
    op.execute("GRANT ALL PRIVILEGES ON TABLE career_role_requirements TO skillora_app;")


def downgrade() -> None:
    op.drop_table("career_role_requirements")
    op.drop_table("career_role_aliases")
    op.drop_table("career_roles")
