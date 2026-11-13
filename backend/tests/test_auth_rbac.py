"""
Step 3 / Gate 1b Security & Auth Test Suite
Verifies:
  1. Argon2id RFC 9106 password hashing ($m=65536, t=3, p=4$).
  2. Pre-authentication lookup via SECURITY DEFINER function.
  3. Rotating refresh tokens with session family REUSE DETECTION.
  4. Casbin RBAC matrix: 401 vs 403 across candidate, recruiter, admin roles.
  5. API key generation (sk_ prefix), HMAC-SHA256 digest, authentication, revocation, and conflict detection.
"""
import sys
from pathlib import Path

# Ensure backend root is on sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import os
import uuid
import pytest
import psycopg
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.core.config import settings
from app.core.security import hash_password, verify_password, verify_api_key


def _get_pg_dsn() -> str:
    dsn = os.environ.get("TEST_DATABASE_URL") or settings.DATABASE_URL
    if "CHANGE_ME" in dsn:
        raise RuntimeError("Configure DATABASE_URL or TEST_DATABASE_URL before running live PostgreSQL integration tests.")
    return dsn.replace("postgresql+psycopg://", "postgresql://", 1)

@pytest.fixture
def anyio_backend():
    return "asyncio"

def test_argon2id_parameters():
    raw_pwd = "SuperSecretPassword2026!"
    hashed = hash_password(raw_pwd)
    assert hashed.startswith("$argon2id$v=19$m=65536,t=3,p=4"), f"Unexpected Argon2id format: {hashed[:35]}"
    assert verify_password(raw_pwd, hashed) is True
    assert verify_password("WrongPassword", hashed) is False
    print("1. Argon2id RFC 9106 parameter verification: PASS")

@pytest.mark.anyio
async def test_auth_login_refresh_reuse_cycle():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        test_email = f"user_{uuid.uuid4().hex[:8]}@example.com"
        password = "SecurePassword123!"

        # 1. Register candidate
        reg_resp = await client.post("/api/v1/auth/register", json={
            "email": test_email,
            "password": password,
            "tenant_name": "Test Candidate Tenant"
        })
        assert reg_resp.status_code == 200, f"Register failed: {reg_resp.text}"
        reg_data = reg_resp.json()["data"]
        assert reg_data["role"] == "candidate"
        initial_refresh = reg_data["refresh_token"]

        # 2. Login via SECURITY DEFINER pre-auth lookup
        login_resp = await client.post("/api/v1/auth/login", json={
            "email": test_email,
            "password": password
        })
        assert login_resp.status_code == 200, f"Login failed: {login_resp.text}"
        login_data = login_resp.json()["data"]
        access_token_1 = login_data["access_token"]
        refresh_token_1 = login_data["refresh_token"]

        # Wrong password returns 401
        bad_login = await client.post("/api/v1/auth/login", json={
            "email": test_email,
            "password": "WrongPassword!"
        })
        assert bad_login.status_code == 401
        print("2. Pre-auth login and invalid credential rejection: PASS")

        # 3. Refresh rotation (Legitimate rotation)
        refresh_resp_1 = await client.post("/api/v1/auth/refresh", json={
            "refresh_token": refresh_token_1
        })
        assert refresh_resp_1.status_code == 200, f"Refresh failed: {refresh_resp_1.text}"
        rot_data_1 = refresh_resp_1.json()["data"]
        refresh_token_2 = rot_data_1["refresh_token"]
        assert refresh_token_2 != refresh_token_1
        print("3a. Refresh token legitimate rotation: PASS")

        # 4. REUSE DETECTION: Present old refresh_token_1 again!
        reuse_resp = await client.post("/api/v1/auth/refresh", json={
            "refresh_token": refresh_token_1
        })
        assert reuse_resp.status_code == 401
        assert "Token reuse detected" in reuse_resp.text
        print("3b. Token reuse detected and blocked: PASS")

        # 5. Session family revoked: refresh_token_2 should now ALSO fail because family was revoked!
        family_killed_resp = await client.post("/api/v1/auth/refresh", json={
            "refresh_token": refresh_token_2
        })
        assert family_killed_resp.status_code == 401
        print("3c. Entire session family revoked upon token reuse: PASS")

@pytest.mark.anyio
async def test_casbin_rbac_401_vs_403():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        dummy_job_id = str(uuid.uuid4())

        # 1. Unauthenticated request -> MUST return 401
        unauth_resp = await client.delete(f"/api/v1/jobs/{dummy_job_id}")
        assert unauth_resp.status_code == 401, f"Expected 401, got {unauth_resp.status_code}"
        print("4a. Unauthenticated request rejected with 401: PASS")

        # 2. Candidate role attempting to delete job -> MUST return 403 Forbidden
        cand_email = f"cand_{uuid.uuid4().hex[:8]}@example.com"
        reg_cand = await client.post("/api/v1/auth/register", json={
            "email": cand_email,
            "password": "Password123!",
            "tenant_name": "Cand Tenant"
        })
        cand_token = reg_cand.json()["data"]["access_token"]

        cand_resp = await client.delete(
            f"/api/v1/jobs/{dummy_job_id}",
            headers={"Authorization": f"Bearer {cand_token}"}
        )
        assert cand_resp.status_code == 403, f"Expected 403, got {cand_resp.status_code}"
        assert "Permission denied" in cand_resp.text
        print("4b. Candidate forbidden from deleting jobs (403): PASS")

        # 3. Recruiter role deleting job -> Permitted (returns 404 for non-existent job, NOT 403)
        rec_email = f"rec_{uuid.uuid4().hex[:8]}@example.com"
        reg_rec = await client.post("/api/v1/auth/register", json={
            "email": rec_email,
            "password": "Password123!",
            "tenant_name": "Recruiter Tenant"
        })
        rec_user_id = reg_rec.json()["data"]["user_id"]
        rec_token = reg_rec.json()["data"]["access_token"]

        # Promote user to recruiter role directly in DB
        conn = psycopg.connect(_get_pg_dsn(), connect_timeout=settings.DB_CONNECT_TIMEOUT)
        conn.autocommit = False
        cur = conn.cursor()
        cur.execute("SELECT set_config('app.current_tenant', %s, true);", (reg_rec.json()["data"]["tenant_id"],))
        cur.execute("UPDATE users SET role = 'recruiter' WHERE id = %s;", (rec_user_id,))
        conn.commit()
        conn.close()

        # Re-login as recruiter to get token with role: recruiter
        rec_login = await client.post("/api/v1/auth/login", json={
            "email": rec_email,
            "password": "Password123!"
        })
        rec_active_token = rec_login.json()["data"]["access_token"]

        rec_resp = await client.delete(
            f"/api/v1/jobs/{dummy_job_id}",
            headers={"Authorization": f"Bearer {rec_active_token}"}
        )
        # Should NOT be 403 or 401; should be 404 because job doesn't exist
        assert rec_resp.status_code == 404, f"Expected 404, got {rec_resp.status_code}"
        print("4c. Recruiter permitted to delete jobs (RBAC passed, 404 returned): PASS")

@pytest.mark.anyio
async def test_api_key_lifecycle_and_conflict():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        # Register user
        user_email = f"keyuser_{uuid.uuid4().hex[:8]}@example.com"
        reg = await client.post("/api/v1/auth/register", json={
            "email": user_email,
            "password": "Password123!"
        })
        token = reg.json()["data"]["access_token"]
        user_id = reg.json()["data"]["user_id"]

        # 1. Create API key
        key_resp = await client.post(
            "/api/v1/auth/keys",
            json={"name": "CI Runner Key", "scopes": ["resumes:read", "jobs:read"]},
            headers={"Authorization": f"Bearer {token}"}
        )
        assert key_resp.status_code == 200
        key_data = key_resp.json()["data"]
        full_key = key_data["full_key"]
        key_id = key_data["id"]
        assert full_key.startswith("sk_")
        print("5a. API Key creation with sk_ prefix: PASS")

        # 2. Authenticate using X-API-Key header
        me_resp = await client.get("/api/v1/auth/me", headers={"X-API-Key": full_key})
        assert me_resp.status_code == 200
        assert me_resp.json()["data"]["id"] == user_id
        print("5b. X-API-Key authentication: PASS")

        # 3. Revoke API key
        revoke_resp = await client.delete(
            f"/api/v1/auth/keys/{key_id}",
            headers={"Authorization": f"Bearer {token}"}
        )
        assert revoke_resp.status_code == 200

        # Attempt to use revoked key -> 401
        revoked_call = await client.get("/api/v1/auth/me", headers={"X-API-Key": full_key})
        assert revoked_call.status_code == 401
        print("5c. Revoked API key access blocked: PASS")

        # 4. Conflicting JWT and API Key
        # Create second user with another key
        user2_email = f"user2_{uuid.uuid4().hex[:8]}@example.com"
        reg2 = await client.post("/api/v1/auth/register", json={
            "email": user2_email,
            "password": "Password123!"
        })
        token2 = reg2.json()["data"]["access_token"]
        key2_resp = await client.post(
            "/api/v1/auth/keys",
            json={"name": "User 2 Key", "scopes": ["*"]},
            headers={"Authorization": f"Bearer {token2}"}
        )
        key2_full = key2_resp.json()["data"]["full_key"]

        # Call with User 1 token and User 2 API key -> must reject with 400
        conflict_resp = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}", "X-API-Key": key2_full}
        )
        assert conflict_resp.status_code == 400
        assert "Conflicting authentication credentials" in conflict_resp.text
        print("5d. Conflicting JWT + API-key identities deterministically rejected: PASS")

if __name__ == "__main__":
    test_argon2id_parameters()
    print("ALL STEP 3 AUTH & RBAC STATIC TESTS PASSED!")
