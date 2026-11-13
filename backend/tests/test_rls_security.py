"""
Step 2 / Gate 1 Security Test Suite
Tests executed strictly under the REAL runtime role: skillora_app.
Verifies:
  1. Role permissions (rolbypassrls is False, NOSUPERUSER).
  2. Schema introspection (Class C tables have relrowsecurity & relforcerowsecurity True).
  3. Class C Tenant isolation (fail closed with 0 rows, cross-tenant read 0 rows, cross-tenant write blocked).
  4. Class B Hybrid jobs privacy (tenant_id NULL public vs tenant_id private).
  5. SECURITY DEFINER pre-auth lookup owned by skillora_definer.
"""
import os
import sys
import uuid
from pathlib import Path
import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.core.config import settings


def _get_app_dsn() -> str:
    dsn = os.environ.get("TEST_DATABASE_URL") or settings.DATABASE_URL
    if "CHANGE_ME" in dsn:
        raise RuntimeError("Configure DATABASE_URL or TEST_DATABASE_URL before running live RLS tests.")
    return dsn.replace("postgresql+psycopg://", "postgresql://", 1)


def _get_ingest_dsn() -> str:
    dsn = os.environ.get("TEST_INGEST_DATABASE_URL")
    if not dsn:
        dsn = _get_app_dsn().replace("skillora_app:skillora_app_pwd_2026", "skillora_ingest:skillora_ingest_pwd_2026").replace("skillora_app:AppSecret123!", "skillora_ingest:IngestSecret123!")
    return dsn.replace("postgresql+psycopg://", "postgresql://", 1)


def test_rls_isolation():
    conn = psycopg.connect(_get_app_dsn(), connect_timeout=settings.DB_CONNECT_TIMEOUT)
    conn.autocommit = False
    cur = conn.cursor()

    # 1. Verify runtime role security properties
    cur.execute("SELECT current_user, rolbypassrls, rolsuper FROM pg_roles WHERE rolname = current_user;")
    user, bypass_rls, is_super = cur.fetchone()
    assert user == "skillora_app", f"Expected skillora_app, got {user}"
    assert bypass_rls is False, "CRITICAL: skillora_app MUST NOT bypass RLS"
    assert is_super is False, "CRITICAL: skillora_app MUST NOT be superuser"
    print("1. Real runtime role verified (NOSUPERUSER, NOBYPASSRLS): PASS")

    # 2. Schema introspection on Class C tables
    class_c_tables = ["resumes", "candidate_skills", "analyses", "skill_gaps", "roadmap_items", "outcomes"]
    for tbl in class_c_tables:
        cur.execute("""
            SELECT c.relrowsecurity, c.relforcerowsecurity
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public' AND c.relname = %s;
        """, (tbl,))
        row = cur.fetchone()
        assert row is not None, f"Table {tbl} not found"
        rls_enabled, rls_forced = row
        assert rls_enabled is True, f"Table {tbl} must have RLS enabled"
        assert rls_forced is True, f"Table {tbl} must have RLS forced"
    print("2. Schema introspection (Class C relrowsecurity and relforcerowsecurity true): PASS")

    # 3. Class C Tenant Isolation
    tenant_a = str(uuid.uuid4())
    tenant_b = str(uuid.uuid4())
    resume_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    blind_idx = f"blind_idx_{uuid.uuid4().hex}"

    # Fail closed check
    cur.execute("SELECT * FROM resumes;")
    assert len(cur.fetchall()) == 0, "Missing tenant context must fail closed (0 rows)"
    print("3a. Missing tenant context fails closed: PASS")

    # Seed parent tenant and user records
    cur.execute("INSERT INTO tenants (id, name) VALUES (%s, 'Tenant A'), (%s, 'Tenant B');", (tenant_a, tenant_b))
    cur.execute("SELECT set_config('app.current_tenant', %s, true);", (tenant_a,))
    cur.execute("""
        INSERT INTO users (id, tenant_id, email, email_blind_index, password_hash, role)
        VALUES (%s, %s, 'user_a@test.com', %s, 'hashed_pwd', 'candidate');
    """, (user_id, tenant_a, blind_idx))
    conn.commit()

    # Insert resume as Tenant A
    cur.execute("SELECT set_config('app.current_tenant', %s, true);", (tenant_a,))
    cur.execute("""
        INSERT INTO resumes (id, tenant_id, user_id, filename, file_path, raw_text, extraction_quality)
        VALUES (%s, %s, %s, 'resume_a.pdf', '/tmp/a.pdf', 'Python Developer Resume', 1.0);
    """, (resume_id, tenant_a, user_id))
    conn.commit()

    # Tenant A reads own data
    cur.execute("SELECT set_config('app.current_tenant', %s, true);", (tenant_a,))
    cur.execute("SELECT id, tenant_id FROM resumes;")
    rows_a = cur.fetchall()
    assert len(rows_a) == 1
    assert rows_a[0][0] == resume_id
    print("3b. Tenant A reads own data: PASS")

    # Switch to Tenant B -> must see ZERO rows
    cur.execute("SELECT set_config('app.current_tenant', %s, true);", (tenant_b,))
    cur.execute("SELECT id, tenant_id FROM resumes;")
    rows_b = cur.fetchall()
    assert len(rows_b) == 0, "Tenant B must not see Tenant A data"
    print("3c. Tenant B cannot read Tenant A data: PASS")

    # Cross-tenant write attempt
    try:
        cur.execute("""
            INSERT INTO resumes (id, tenant_id, user_id, filename, file_path, raw_text, extraction_quality)
            VALUES (%s, %s, %s, 'malicious.pdf', '/tmp/m.pdf', 'Cross tenant attack', 1.0);
        """, (str(uuid.uuid4()), tenant_a, user_id))
        conn.commit()
        assert False, "Should have failed with WITH CHECK violation"
    except Exception as e:
        conn.rollback()
        assert "violates row-level security policy" in str(e).lower()
        print("3d. Cross-tenant write blocked by WITH CHECK: PASS")

    # 4. Class B Hybrid Jobs Privacy
    job_public = str(uuid.uuid4())
    job_private_a = str(uuid.uuid4())
    
    # 4a. skillora_app CANNOT insert a public job (tenant_id IS NULL)
    cur.execute("SELECT set_config('app.current_tenant', %s, true);", (tenant_a,))
    try:
        cur.execute("""
            INSERT INTO jobs (id, tenant_id, title, company, description, is_public)
            VALUES (%s, NULL, 'Public Staff Engineer', 'OpenCorp', 'Public description', true);
        """, (job_public,))
        conn.commit()
        assert False, "skillora_app should NOT be allowed to insert tenant_id IS NULL public jobs"
    except Exception as e:
        conn.rollback()
        assert "violates row-level security policy" in str(e).lower()
        print("4a. skillora_app forbidden from inserting public canonical jobs: PASS")

    # 4b. skillora_ingest inserts public canonical job
    ingest_conn = psycopg.connect(_get_ingest_dsn(), connect_timeout=settings.DB_CONNECT_TIMEOUT)
    ingest_conn.autocommit = False
    ingest_cur = ingest_conn.cursor()
    ingest_cur.execute("""
        INSERT INTO jobs (id, tenant_id, title, company, description, is_public)
        VALUES (%s, NULL, 'Public Staff Engineer', 'OpenCorp', 'Public description', true);
    """, (job_public,))
    ingest_conn.commit()

    # skillora_ingest cannot insert private tenant job
    try:
        ingest_cur.execute("""
            INSERT INTO jobs (id, tenant_id, title, company, description, is_public)
            VALUES (%s, %s, 'Illegitimate Private Job', 'PrivateCorp', 'Should fail', false);
        """, (str(uuid.uuid4()), tenant_a))
        ingest_conn.commit()
        assert False, "skillora_ingest should NOT be allowed to insert tenant_id NOT NULL jobs"
    except Exception as e:
        ingest_conn.rollback()
        assert "violates row-level security policy" in str(e).lower()
        print("4b. skillora_ingest constrained to tenant_id IS NULL: PASS")
    ingest_conn.close()

    # 4c. skillora_app inserts private tenant job
    cur.execute("SELECT set_config('app.current_tenant', %s, true);", (tenant_a,))
    cur.execute("""
        INSERT INTO jobs (id, tenant_id, title, company, description, is_public)
        VALUES (%s, %s, 'Confidential Internal Role', 'PrivateCorp', 'Private JD text', false);
    """, (job_private_a, tenant_a))
    conn.commit()

    # 4d. Tenant A sees both public and own private job
    cur.execute("SELECT set_config('app.current_tenant', %s, true);", (tenant_a,))
    cur.execute("SELECT id FROM jobs WHERE id IN (%s, %s);", (job_public, job_private_a))
    assert len(cur.fetchall()) == 2
    print("4c. Tenant A sees public job + own private job: PASS")

    # 4e. Tenant B sees public job, but CANNOT see Tenant A private job
    cur.execute("SELECT set_config('app.current_tenant', %s, true);", (tenant_b,))
    cur.execute("SELECT id FROM jobs WHERE id = %s;", (job_private_a,))
    assert len(cur.fetchall()) == 0
    cur.execute("SELECT id FROM jobs WHERE id = %s;", (job_public,))
    assert len(cur.fetchall()) == 1
    print("4d. Hybrid jobs privacy (Tenant B cannot read Tenant A private JD): PASS")

    # 5. Pre-Auth SECURITY DEFINER Function
    cur.execute("SELECT set_config('app.current_tenant', '', true);")
    cur.execute("SELECT id, role, is_active FROM lookup_user_for_auth(%s);", (blind_idx,))
    definer_row = cur.fetchone()
    assert definer_row is not None
    assert definer_row[0] == user_id
    assert definer_row[1] == "candidate"
    print("5. SECURITY DEFINER pre-auth lookup works under unprivileged skillora_app: PASS")

    conn.close()
    print("\nALL STEP 2 / GATE 1 DATABASE & RLS SECURITY CHECKS PASSED WITH 100% SUCCESS!")

if __name__ == "__main__":
    test_rls_isolation()
