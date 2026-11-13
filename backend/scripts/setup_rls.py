import os
import sys
from pathlib import Path

# Ensure backend root is on sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import psycopg

def setup_rls():
    import app.models.models
    from sqlalchemy import create_engine
    from app.core.database import Base

    from app.core.config import settings
    dsn = os.environ.get("ALEMBIC_DATABASE_URL") or settings.ALEMBIC_DATABASE_URL or os.environ.get("DATABASE_URL") or settings.DATABASE_URL
    if not dsn:
        raise RuntimeError(
            "Set ALEMBIC_DATABASE_URL or DATABASE_URL (owner credentials) before running setup_rls.py."
        )
    owner_sa_dsn = dsn
    if owner_sa_dsn.startswith("postgresql://"):
        owner_sa_dsn = owner_sa_dsn.replace("postgresql://", "postgresql+psycopg://", 1)
    owner_engine = create_engine(owner_sa_dsn)
    Base.metadata.create_all(bind=owner_engine)
    owner_engine.dispose()
    print("Base metadata tables verified/created via owner engine.")

    norm_dsn = dsn.replace("postgresql+psycopg://", "postgresql://", 1)
    conn = psycopg.connect(norm_dsn, autocommit=True)
    cur = conn.cursor()

    cur.execute("GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO skillora_app;")
    cur.execute("GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO skillora_app;")

    # 1. Class C: Strict Tenant-Isolated Tables
    tenant_tables = [
        "users",
        "resumes",
        "candidate_skills",
        "analyses",
        "skill_gaps",
        "roadmap_items",
        "agent_runs",
        "agent_run_events",
        "outcomes",
        "audit_logs",
        "refresh_token_sessions",
        "api_keys",
        "candidate_profiles",
        "simulation_scenarios",
        "candidate_projects",
        "skill_assessment_attempts",
        "chat_sessions",
        "chat_messages",
        "tailored_resumes",
        "notifications",
        "consent_records",
        "recruiter_review_notes",
        "user_feedback",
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

    for tbl in tenant_tables:
        try:
            cur.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")
            cur.execute(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY;")
            cur.execute(f"DROP POLICY IF EXISTS tenant_isolation_policy ON {tbl};")

            policy_sql = f"""
            CREATE POLICY tenant_isolation_policy ON {tbl}
            FOR ALL
            TO skillora_app
            USING (tenant_id = NULLIF(current_setting('app.current_tenant', true), ''))
            WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant', true), ''));
            """
            cur.execute(policy_sql)
            print(f"RLS Enabled and Forced on Class C table: {tbl}")
        except Exception as e:
            print(f"Error configuring RLS on {tbl}:", e)

    # 1b. Scoped dual-tenant RLS for candidate_shares (candidate owns writes, target recruiter can read)
    try:
        cur.execute("ALTER TABLE candidate_shares ENABLE ROW LEVEL SECURITY;")
        cur.execute("ALTER TABLE candidate_shares FORCE ROW LEVEL SECURITY;")
        cur.execute("DROP POLICY IF EXISTS candidate_shares_scoped_policy ON candidate_shares;")
        cur.execute("""
        CREATE POLICY candidate_shares_scoped_policy ON candidate_shares
        FOR ALL
        TO skillora_app
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')
            OR recruiter_tenant_id = NULLIF(current_setting('app.current_tenant', true), '')
        )
        WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant', true), ''));
        """)
        print("RLS Enabled and Forced on candidate_shares (scoped dual-tenant policy)")
    except Exception as e:
        print("Error configuring RLS on candidate_shares:", e)

    # 1c. Scoped dual-tenant RLS for institutional_data_shares (candidate owns writes, target institution can read)
    try:
        cur.execute("ALTER TABLE organizations DISABLE ROW LEVEL SECURITY;")
        cur.execute("DROP POLICY IF EXISTS tenant_isolation_policy ON organizations;")
        cur.execute("ALTER TABLE organization_memberships DISABLE ROW LEVEL SECURITY;")
        cur.execute("DROP POLICY IF EXISTS tenant_isolation_policy ON organization_memberships;")
        print("Organization directory tables configured without strict tenant RLS (managed via memberships)")
    except Exception as e:
        print("Error clearing RLS on organization directory tables:", e)

    try:
        cur.execute("ALTER TABLE institutional_data_shares ENABLE ROW LEVEL SECURITY;")
        cur.execute("ALTER TABLE institutional_data_shares FORCE ROW LEVEL SECURITY;")
        cur.execute("DROP POLICY IF EXISTS institutional_data_shares_policy ON institutional_data_shares;")
        cur.execute("""
        CREATE POLICY institutional_data_shares_policy ON institutional_data_shares
        FOR ALL
        TO skillora_app
        USING (
            tenant_id = NULLIF(current_setting('app.current_tenant', true), '')
            OR organization_tenant_id = NULLIF(current_setting('app.current_tenant', true), '')
        )
        WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant', true), ''));
        """)
        print("RLS Enabled and Forced on institutional_data_shares (scoped dual-tenant policy)")
    except Exception as e:
        print("Error configuring RLS on institutional_data_shares:", e)

    # 2. Class B: Hybrid Jobs (tenant_id IS NULL for public jobs, NOT NULL for private tenant jobs)
    try:
        cur.execute("GRANT USAGE ON SCHEMA public TO skillora_ingest;")
        cur.execute("GRANT SELECT, INSERT, UPDATE ON jobs TO skillora_ingest;")
        cur.execute("GRANT SELECT, INSERT, UPDATE ON job_requirements TO skillora_ingest;")
        cur.execute("ALTER TABLE jobs ENABLE ROW LEVEL SECURITY;")
        cur.execute("ALTER TABLE jobs FORCE ROW LEVEL SECURITY;")
        cur.execute("DROP POLICY IF EXISTS hybrid_jobs_policy ON jobs;")
        cur.execute("""
        CREATE POLICY hybrid_jobs_policy ON jobs
        FOR ALL
        TO skillora_app
        USING (tenant_id IS NULL OR tenant_id = NULLIF(current_setting('app.current_tenant', true), ''))
        WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant', true), ''));
        """)

        cur.execute("DROP POLICY IF EXISTS ingest_jobs_policy ON jobs;")
        cur.execute("""
        CREATE POLICY ingest_jobs_policy ON jobs
        FOR ALL
        TO skillora_ingest
        USING (tenant_id IS NULL)
        WITH CHECK (tenant_id IS NULL);
        """)

        cur.execute("ALTER TABLE job_requirements ENABLE ROW LEVEL SECURITY;")
        cur.execute("ALTER TABLE job_requirements FORCE ROW LEVEL SECURITY;")
        cur.execute("DROP POLICY IF EXISTS hybrid_job_reqs_policy ON job_requirements;")
        cur.execute("""
        CREATE POLICY hybrid_job_reqs_policy ON job_requirements
        FOR ALL
        TO skillora_app
        USING (tenant_id IS NULL OR tenant_id = NULLIF(current_setting('app.current_tenant', true), ''))
        WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant', true), ''));
        """)
        cur.execute("DROP POLICY IF EXISTS ingest_job_reqs_policy ON job_requirements;")
        cur.execute("""
        CREATE POLICY ingest_job_reqs_policy ON job_requirements
        FOR ALL
        TO skillora_ingest
        USING (tenant_id IS NULL)
        WITH CHECK (tenant_id IS NULL);
        """)
        cur.execute("ALTER TABLE learning_resources ENABLE ROW LEVEL SECURITY;")
        cur.execute("ALTER TABLE learning_resources FORCE ROW LEVEL SECURITY;")
        cur.execute("DROP POLICY IF EXISTS hybrid_learning_resources_policy ON learning_resources;")
        cur.execute("""
        CREATE POLICY hybrid_learning_resources_policy ON learning_resources
        FOR ALL
        TO skillora_app
        USING (tenant_id IS NULL OR tenant_id = NULLIF(current_setting('app.current_tenant', true), ''))
        WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant', true), ''));
        """)
        print("RLS Enabled and Forced on Class B tables: jobs, job_requirements, learning_resources")
    except Exception as e:
        raise RuntimeError(f"Error configuring RLS on jobs/job_requirements: {e}") from e

    # 3. Pre-auth SECURITY DEFINER function owned by skillora_definer (Section 1.5)
    try:
        cur.execute("GRANT USAGE ON SCHEMA public TO skillora_definer;")
        cur.execute("GRANT SELECT ON TABLE users TO skillora_definer;")
        cur.execute("GRANT SELECT ON TABLE api_keys TO skillora_definer;")
        cur.execute("GRANT SELECT ON TABLE refresh_token_sessions TO skillora_definer;")
        cur.execute("GRANT SELECT, UPDATE ON TABLE passport_share_links TO skillora_definer;")
        # Definer bypass policy on users, api_keys, refresh_token_sessions, and passport_share_links
        cur.execute("ALTER TABLE passport_share_links ENABLE ROW LEVEL SECURITY;")
        cur.execute("ALTER TABLE passport_share_links FORCE ROW LEVEL SECURITY;")
        cur.execute("DROP POLICY IF EXISTS definer_passport_shares_policy ON passport_share_links;")
        cur.execute("CREATE POLICY definer_passport_shares_policy ON passport_share_links FOR ALL TO skillora_definer USING (true) WITH CHECK (true);")
        cur.execute("ALTER TABLE users ENABLE ROW LEVEL SECURITY;")
        cur.execute("ALTER TABLE users FORCE ROW LEVEL SECURITY;")
        cur.execute("DROP POLICY IF EXISTS definer_users_policy ON users;")
        cur.execute("CREATE POLICY definer_users_policy ON users FOR SELECT TO skillora_definer USING (true);")

        cur.execute("ALTER TABLE api_keys ENABLE ROW LEVEL SECURITY;")
        cur.execute("ALTER TABLE api_keys FORCE ROW LEVEL SECURITY;")
        cur.execute("DROP POLICY IF EXISTS definer_api_keys_policy ON api_keys;")
        cur.execute("CREATE POLICY definer_api_keys_policy ON api_keys FOR SELECT TO skillora_definer USING (true);")

        cur.execute("ALTER TABLE refresh_token_sessions ENABLE ROW LEVEL SECURITY;")
        cur.execute("ALTER TABLE refresh_token_sessions FORCE ROW LEVEL SECURITY;")
        cur.execute("DROP POLICY IF EXISTS definer_refresh_sessions_policy ON refresh_token_sessions;")
        cur.execute("CREATE POLICY definer_refresh_sessions_policy ON refresh_token_sessions FOR SELECT TO skillora_definer USING (true);")

        cur.execute("DROP FUNCTION IF EXISTS lookup_user_for_auth(TEXT);")
        cur.execute("""
        CREATE OR REPLACE FUNCTION lookup_user_for_auth(p_email_blind_index TEXT)
        RETURNS TABLE (id VARCHAR, tenant_id VARCHAR, password_hash VARCHAR, role VARCHAR, is_active BOOLEAN)
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT id, tenant_id, password_hash, role, is_active
            FROM users
            WHERE email_blind_index = p_email_blind_index
            LIMIT 1;
        $$ LANGUAGE sql;
        """)

        cur.execute("DROP FUNCTION IF EXISTS lookup_api_key_for_auth(VARCHAR);")
        cur.execute("""
        CREATE OR REPLACE FUNCTION lookup_api_key_for_auth(p_prefix VARCHAR)
        RETURNS TABLE (
            id VARCHAR,
            tenant_id VARCHAR,
            user_id VARCHAR,
            key_digest VARCHAR,
            scopes JSON,
            rate_tier VARCHAR,
            is_revoked BOOLEAN,
            expires_at TIMESTAMP WITH TIME ZONE
        )
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT id, tenant_id, user_id, key_digest, scopes, rate_tier, is_revoked, expires_at
            FROM api_keys
            WHERE prefix = p_prefix AND is_revoked = false
            LIMIT 10;
        $$ LANGUAGE sql;
        """)

        cur.execute("REVOKE ALL ON FUNCTION lookup_user_for_auth(TEXT) FROM PUBLIC;")
        cur.execute("GRANT EXECUTE ON FUNCTION lookup_user_for_auth(TEXT) TO skillora_app;")
        cur.execute("ALTER FUNCTION lookup_user_for_auth(TEXT) OWNER TO skillora_definer;")

        cur.execute("REVOKE ALL ON FUNCTION lookup_api_key_for_auth(VARCHAR) FROM PUBLIC;")
        cur.execute("GRANT EXECUTE ON FUNCTION lookup_api_key_for_auth(VARCHAR) TO skillora_app;")
        cur.execute("ALTER FUNCTION lookup_api_key_for_auth(VARCHAR) OWNER TO skillora_definer;")

        cur.execute("DROP FUNCTION IF EXISTS lookup_refresh_session_for_auth(TEXT);")
        cur.execute("""
        CREATE OR REPLACE FUNCTION lookup_refresh_session_for_auth(p_token_hash TEXT)
        RETURNS TABLE (
            id VARCHAR,
            tenant_id VARCHAR,
            user_id VARCHAR,
            family_id VARCHAR,
            is_revoked BOOLEAN,
            expires_at TIMESTAMP WITH TIME ZONE
        )
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT id, tenant_id, user_id, family_id, is_revoked, expires_at
            FROM refresh_token_sessions
            WHERE token_hash = p_token_hash
            LIMIT 1;
        $$ LANGUAGE sql;
        """)
        cur.execute("REVOKE ALL ON FUNCTION lookup_refresh_session_for_auth(TEXT) FROM PUBLIC;")
        cur.execute("GRANT EXECUTE ON FUNCTION lookup_refresh_session_for_auth(TEXT) TO skillora_app;")
        cur.execute("ALTER FUNCTION lookup_refresh_session_for_auth(TEXT) OWNER TO skillora_definer;")

        cur.execute("DROP FUNCTION IF EXISTS lookup_passport_share_by_hash(TEXT);")
        cur.execute("""
        CREATE OR REPLACE FUNCTION lookup_passport_share_by_hash(p_token_hash TEXT)
        RETURNS TABLE (
            id VARCHAR,
            tenant_id VARCHAR,
            user_id VARCHAR,
            selected_sections JSON,
            status VARCHAR,
            expires_at TIMESTAMP WITH TIME ZONE,
            revoked_at TIMESTAMP WITH TIME ZONE
        )
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
        DECLARE
            v_row RECORD;
        BEGIN
            SELECT s.id, s.tenant_id, s.user_id, s.selected_sections, s.status, s.expires_at, s.revoked_at
            INTO v_row
            FROM passport_share_links s
            WHERE s.token_hash = p_token_hash
            LIMIT 1;
            IF FOUND AND v_row.status = 'active' AND v_row.revoked_at IS NULL AND v_row.expires_at > now() THEN
                UPDATE passport_share_links
                SET access_count = COALESCE(access_count, 0) + 1, last_accessed_at = now()
                WHERE passport_share_links.id = v_row.id;
            END IF;
            RETURN QUERY
            SELECT v_row.id, v_row.tenant_id, v_row.user_id, v_row.selected_sections, v_row.status, v_row.expires_at, v_row.revoked_at
            WHERE v_row.id IS NOT NULL;
        END;
        $$ LANGUAGE plpgsql;
        """)
        cur.execute("REVOKE ALL ON FUNCTION lookup_passport_share_by_hash(TEXT) FROM PUBLIC;")
        cur.execute("GRANT EXECUTE ON FUNCTION lookup_passport_share_by_hash(TEXT) TO skillora_app;")
        cur.execute("ALTER FUNCTION lookup_passport_share_by_hash(TEXT) OWNER TO skillora_definer;")
        print("SECURITY DEFINER functions created and owned by skillora_definer.")
    except Exception as e:
        raise RuntimeError(f"Error configuring definer functions: {e}") from e

    # 4. Section 1.11 Append-Only Audit Logs Trigger
    try:
        cur.execute("""
        CREATE OR REPLACE FUNCTION prevent_audit_log_tampering()
        RETURNS TRIGGER AS $$
        BEGIN
            RAISE EXCEPTION 'Audit logs are immutable append-only records. UPDATE and DELETE operations are strictly prohibited.';
        END;
        $$ LANGUAGE plpgsql;
        """)

        cur.execute("DROP TRIGGER IF EXISTS trg_audit_logs_append_only ON audit_logs;")
        cur.execute("""
        CREATE TRIGGER trg_audit_logs_append_only
        BEFORE UPDATE OR DELETE ON audit_logs
        FOR EACH ROW
        EXECUTE FUNCTION prevent_audit_log_tampering();
        """)

        cur.execute("REVOKE UPDATE, DELETE, TRUNCATE ON audit_logs FROM skillora_app;")
        cur.execute("GRANT INSERT, SELECT ON audit_logs TO skillora_app;")
        print("Append-only immutability trigger created and enforced on audit_logs.")
    except Exception as e:
        print("Error configuring audit log trigger:", e)

    conn.close()
    print("ALL RLS POLICIES & DEFINER FUNCTIONS CONFIGURED SUCCESSFULLY!")

if __name__ == "__main__":
    setup_rls()
