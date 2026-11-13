"""Phase 7 institutional career intelligence, multi-tenant workspaces, curriculum mapping,
gap analyzer, cohort skill intelligence, career advisor workspace, and outcome reporting.

Revision ID: 0007_phase7_institutional
Revises: 0006_phase6_intelligence
Create Date: 2026-11-13
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "0007_phase7_institutional"
down_revision: Union[str, Sequence[str], None] = "0006_phase6_intelligence"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_CLASS_C_TABLES = [
    "organizations",
    "organization_memberships",
    "institutional_departments",
    "academic_programs",
    "institutional_cohorts",
    "cohort_memberships",
    "curriculum_courses",
    "course_skill_mappings",
    "curriculum_versions",
    "advisor_notes",
    "institutional_roadmap_templates",
    "institutional_import_logs",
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
    # 1. organizations
    op.create_table(
        "organizations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False, unique=True),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("organization_type", sa.String(50), nullable=False, server_default="university"),
        sa.Column("country", sa.String(100), nullable=True),
        sa.Column("location", sa.String(200), nullable=True),
        sa.Column("website", sa.String(255), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="active"),
        sa.Column("configuration", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )
    op.create_index("ix_organizations_tenant_id", "organizations", ["tenant_id"])

    # 2. organization_memberships
    op.create_table(
        "organization_memberships",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("assigned_role", sa.String(30), nullable=False, server_default="student"),
        sa.Column("membership_status", sa.String(30), nullable=False, server_default="active"),
        sa.Column("invitation_token", sa.String(64), nullable=True),
        sa.Column("invitation_email", sa.String(255), nullable=True),
        sa.Column("invitation_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("joining_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
        sa.UniqueConstraint("organization_id", "user_id", name="uq_org_membership_user"),
    )
    op.create_index("ix_org_memberships_tenant_id", "organization_memberships", ["tenant_id"])
    op.create_index("ix_org_memberships_org_id", "organization_memberships", ["organization_id"])
    op.create_index("ix_org_memberships_user_id", "organization_memberships", ["user_id"])
    op.create_index("ix_org_memberships_token", "organization_memberships", ["invitation_token"])

    # 3. institutional_departments
    op.create_table(
        "institutional_departments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )
    op.create_index("ix_inst_departments_tenant_id", "institutional_departments", ["tenant_id"])
    op.create_index("ix_inst_departments_org_id", "institutional_departments", ["organization_id"])

    # 4. academic_programs
    op.create_table(
        "academic_programs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("department_id", sa.String(36), sa.ForeignKey("institutional_departments.id", ondelete="SET NULL"), nullable=True),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("qualification_type", sa.String(50), nullable=False, server_default="bachelors"),
        sa.Column("duration_months", sa.Integer(), nullable=False, server_default="36"),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("curriculum_version", sa.String(30), nullable=False, server_default="1.0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )
    op.create_index("ix_academic_programs_tenant_id", "academic_programs", ["tenant_id"])
    op.create_index("ix_academic_programs_org_id", "academic_programs", ["organization_id"])
    op.create_index("ix_academic_programs_dept_id", "academic_programs", ["department_id"])

    # 5. institutional_cohorts
    op.create_table(
        "institutional_cohorts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("department_id", sa.String(36), sa.ForeignKey("institutional_departments.id", ondelete="SET NULL"), nullable=True),
        sa.Column("program_id", sa.String(36), sa.ForeignKey("academic_programs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("enrollment_year", sa.Integer(), nullable=False),
        sa.Column("graduation_year", sa.Integer(), nullable=True),
        sa.Column("academic_term", sa.String(50), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )
    op.create_index("ix_inst_cohorts_tenant_id", "institutional_cohorts", ["tenant_id"])
    op.create_index("ix_inst_cohorts_org_id", "institutional_cohorts", ["organization_id"])
    op.create_index("ix_inst_cohorts_dept_id", "institutional_cohorts", ["department_id"])
    op.create_index("ix_inst_cohorts_program_id", "institutional_cohorts", ["program_id"])

    # 6. cohort_memberships
    op.create_table(
        "cohort_memberships",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("cohort_id", sa.String(36), sa.ForeignKey("institutional_cohorts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
        sa.UniqueConstraint("cohort_id", "user_id", name="uq_cohort_membership_user"),
    )
    op.create_index("ix_cohort_memberships_tenant_id", "cohort_memberships", ["tenant_id"])
    op.create_index("ix_cohort_memberships_cohort_id", "cohort_memberships", ["cohort_id"])
    op.create_index("ix_cohort_memberships_user_id", "cohort_memberships", ["user_id"])

    # 7. curriculum_courses
    op.create_table(
        "curriculum_courses",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("program_id", sa.String(36), sa.ForeignKey("academic_programs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("course_code", sa.String(30), nullable=False),
        sa.Column("course_name", sa.String(150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("academic_term", sa.String(50), nullable=True),
        sa.Column("learning_outcomes", sa.JSON(), nullable=True),
        sa.Column("credits", sa.Float(), nullable=False, server_default="3.0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )
    op.create_index("ix_curriculum_courses_tenant_id", "curriculum_courses", ["tenant_id"])
    op.create_index("ix_curriculum_courses_program_id", "curriculum_courses", ["program_id"])
    op.create_index("ix_curriculum_courses_code", "curriculum_courses", ["course_code"])

    # 8. course_skill_mappings
    op.create_table(
        "course_skill_mappings",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("course_id", sa.String(36), sa.ForeignKey("curriculum_courses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("canonical_skill_id", sa.String(100), nullable=False),
        sa.Column("mapping_category", sa.String(30), nullable=False, server_default="primary"),
        sa.Column("source_type", sa.String(30), nullable=False, server_default="ai_extracted"),
        sa.Column("review_status", sa.String(30), nullable=False, server_default="pending_review"),
        sa.Column("confidence_score", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("source_text_snippet", sa.Text(), nullable=True),
        sa.Column("reviewer_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )
    op.create_index("ix_course_skill_mappings_tenant_id", "course_skill_mappings", ["tenant_id"])
    op.create_index("ix_course_skill_mappings_course_id", "course_skill_mappings", ["course_id"])
    op.create_index("ix_course_skill_mappings_skill_id", "course_skill_mappings", ["canonical_skill_id"])

    # 9. curriculum_versions
    op.create_table(
        "curriculum_versions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("program_id", sa.String(36), sa.ForeignKey("academic_programs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version_number", sa.String(30), nullable=False),
        sa.Column("effective_date", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
        sa.Column("status", sa.String(30), nullable=False, server_default="draft"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )
    op.create_index("ix_curriculum_versions_tenant_id", "curriculum_versions", ["tenant_id"])
    op.create_index("ix_curriculum_versions_program_id", "curriculum_versions", ["program_id"])

    # 10. advisor_notes
    op.create_table(
        "advisor_notes",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("advisor_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("candidate_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("note_text", sa.Text(), nullable=False),  # Stored encrypted with PgpEncryptedText
        sa.Column("is_shared_with_student", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )
    op.create_index("ix_advisor_notes_tenant_id", "advisor_notes", ["tenant_id"])
    op.create_index("ix_advisor_notes_org_id", "advisor_notes", ["organization_id"])
    op.create_index("ix_advisor_notes_cand_id", "advisor_notes", ["candidate_id"])

    # 11. institutional_roadmap_templates
    op.create_table(
        "institutional_roadmap_templates",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("program_id", sa.String(36), sa.ForeignKey("academic_programs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(150), nullable=False),
        sa.Column("target_role", sa.String(100), nullable=False),
        sa.Column("skill_clusters", sa.JSON(), nullable=True),
        sa.Column("learning_activities", sa.JSON(), nullable=True),
        sa.Column("milestones", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )
    op.create_index("ix_inst_templates_tenant_id", "institutional_roadmap_templates", ["tenant_id"])
    op.create_index("ix_inst_templates_org_id", "institutional_roadmap_templates", ["organization_id"])

    # 12. institutional_data_shares (dual-tenant scoped)
    op.create_table(
        "institutional_data_shares",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("candidate_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("organization_tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("authorized_roles", sa.JSON(), nullable=True),
        sa.Column("shared_resource_categories", sa.JSON(), nullable=True),
        sa.Column("permission_scope", sa.String(30), nullable=False, server_default="view"),
        sa.Column("status", sa.String(30), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revocation_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revocation_reason", sa.String(255), nullable=True),
    )
    op.create_index("ix_inst_shares_tenant_id", "institutional_data_shares", ["tenant_id"])
    op.create_index("ix_inst_shares_cand_id", "institutional_data_shares", ["candidate_id"])
    op.create_index("ix_inst_shares_org_id", "institutional_data_shares", ["organization_id"])
    op.create_index("ix_inst_shares_org_tenant_id", "institutional_data_shares", ["organization_tenant_id"])

    # 13. institutional_import_logs
    op.create_table(
        "institutional_import_logs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("uploader_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("import_type", sa.String(50), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("total_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("accepted_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rejected_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_details", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )
    op.create_index("ix_inst_imports_tenant_id", "institutional_import_logs", ["tenant_id"])
    op.create_index("ix_inst_imports_org_id", "institutional_import_logs", ["organization_id"])

    # Apply RLS policies
    for tbl in _CLASS_C_TABLES:
        _apply_class_c_rls(tbl)

    # Scoped dual-tenant RLS for institutional_data_shares
    op.execute("GRANT ALL PRIVILEGES ON TABLE institutional_data_shares TO skillora_app;")
    op.execute("ALTER TABLE institutional_data_shares ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE institutional_data_shares FORCE ROW LEVEL SECURITY;")
    op.execute("DROP POLICY IF EXISTS institutional_data_shares_policy ON institutional_data_shares;")
    op.execute(
        """
        CREATE POLICY institutional_data_shares_policy ON institutional_data_shares
        FOR ALL
        TO skillora_app
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')
            OR organization_tenant_id = NULLIF(current_setting('app.current_tenant', true), '')
        )
        WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant', true), ''));
        """
    )


def downgrade() -> None:
    op.drop_table("institutional_import_logs")
    op.drop_table("institutional_data_shares")
    op.drop_table("institutional_roadmap_templates")
    op.drop_table("advisor_notes")
    op.drop_table("curriculum_versions")
    op.drop_table("course_skill_mappings")
    op.drop_table("curriculum_courses")
    op.drop_table("cohort_memberships")
    op.drop_table("institutional_cohorts")
    op.drop_table("academic_programs")
    op.drop_table("institutional_departments")
    op.drop_table("organization_memberships")
    op.drop_table("organizations")
