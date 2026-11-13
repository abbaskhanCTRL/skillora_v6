import asyncio
import os
import sys
import uuid
from pathlib import Path
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.main import app
from app.core.database import AsyncSessionLocal


def test_phase4_settings_recruiter_admin_and_account_deletion():
    asyncio.run(_run_settings_recruiter_admin())


async def _run_settings_recruiter_admin():
    unique = uuid.uuid4().hex[:8]
    cand_email = f"p4_cand_{unique}@example.com"
    rec_email = f"p4_rec_{unique}@example.com"
    admin_email = f"p4_admin_{unique}@example.com"
    password = "StrongTestPassword!123"
    new_password = "NewStrongPassword!456"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Register candidate & recruiter & promote/create admin for test
        reg_cand = await client.post("/api/v1/auth/register", json={"email": cand_email, "password": password})
        assert reg_cand.status_code in (200, 201), reg_cand.text
        cand_data = reg_cand.json()["data"]
        cand_headers = {"Authorization": f"Bearer {cand_data['access_token']}"}
        cand_id = cand_data["user"]["id"]
        cand_tenant = cand_data["user"]["tenant_id"]

        reg_rec = await client.post("/api/v1/auth/register", json={"email": rec_email, "password": password})
        assert reg_rec.status_code in (200, 201), reg_rec.text
        rec_data = reg_rec.json()["data"]
        rec_id = rec_data["user"]["id"]
        rec_tenant = rec_data["user"]["tenant_id"]

        reg_adm = await client.post("/api/v1/auth/register", json={"email": admin_email, "password": password})
        assert reg_adm.status_code in (200, 201), reg_adm.text
        adm_id = reg_adm.json()["data"]["user"]["id"]
        adm_tenant = reg_adm.json()["data"]["user"]["tenant_id"]

        # Explicitly set recruiter/admin roles cleanly in DB and re-login to mint role-scoped JWTs
        async with AsyncSessionLocal() as db:
            await db.execute(text("SELECT set_config('app.current_tenant', :tid, true)"), {"tid": rec_tenant})
            await db.execute(text("UPDATE users SET role = 'recruiter' WHERE id = :uid"), {"uid": rec_id})
            await db.execute(text("SELECT set_config('app.current_tenant', :tid, true)"), {"tid": adm_tenant})
            await db.execute(text("UPDATE users SET role = 'admin' WHERE id = :uid"), {"uid": adm_id})
            await db.commit()

        rec_login = await client.post("/api/v1/auth/login", json={"email": rec_email, "password": password})
        assert rec_login.status_code == 200
        rec_headers = {"Authorization": f"Bearer {rec_login.json()['data']['access_token']}"}

        adm_login = await client.post("/api/v1/auth/login", json={"email": admin_email, "password": password})
        assert adm_login.status_code == 200
        adm_headers = {"Authorization": f"Bearer {adm_login.json()['data']['access_token']}"}

        # Upload resume for candidate so passport/skills/analyses/files exist
        res_up = await client.post(
            "/api/v1/resumes/upload",
            headers=cand_headers,
            data={"raw_text": "Skills: Python, FastAPI, PostgreSQL, React, TypeScript\nExperience: 4 years full stack engineering."},
        )
        assert res_up.status_code in (200, 201), res_up.text
        resume_id = res_up.json()["id"]

        async with AsyncSessionLocal() as db:
            await db.execute(text("SELECT set_config('app.current_tenant', :tid, true)"), {"tid": cand_tenant})
            disk_path = (
                await db.execute(text("SELECT file_path FROM resumes WHERE id = :rid"), {"rid": resume_id})
            ).scalar_one()
            assert os.path.exists(disk_path)

        # 1. Task C: Independent consents & data export (raw resume excluded by default)
        consents_get = await client.get("/api/v1/settings/consents", headers=cand_headers)
        assert consents_get.status_code == 200
        assert all(not c["granted"] for c in consents_get.json()["consents"])

        consents_patch = await client.patch(
            "/api/v1/settings/consents",
            headers=cand_headers,
            json={"consents": {"optional_ai_processing": True}},
        )
        assert consents_patch.status_code == 200
        by_p = {c["purpose"]: c["granted"] for c in consents_patch.json()["consents"]}
        assert by_p["optional_ai_processing"] is True
        assert by_p["research_outcomes"] is False

        exp_default = await client.get("/api/v1/settings/export", headers=cand_headers)
        assert exp_default.status_code == 200
        assert exp_default.json()["resumes"][0]["raw_text"].startswith("[OMITTED")

        exp_full = await client.get("/api/v1/settings/export?include_raw_resume=true", headers=cand_headers)
        assert exp_full.status_code == 200
        assert "FastAPI" in exp_full.json()["resumes"][0]["raw_text"]

        # 2. Task E: RBAC & Consent-Based Recruiter Sharing
        cand_forbidden_rec = await client.get("/api/v1/recruiter/candidates", headers=cand_headers)
        assert cand_forbidden_rec.status_code == 403

        share_create = await client.post(
            "/api/v1/shares",
            headers=cand_headers,
            json={
                "recruiter_email": rec_email,
                "shared_resources": ["passport", "skills", "analyses", "gaps"],
                "expires_in_days": 14,
            },
        )
        assert share_create.status_code == 201, share_create.text
        share_id = share_create.json()["id"]

        rec_list = await client.get("/api/v1/recruiter/candidates", headers=rec_headers)
        assert rec_list.status_code == 200, rec_list.text
        assert len(rec_list.json()["candidates"]) >= 1
        assert rec_list.json()["advisory_only"] is True

        rec_detail = await client.get(f"/api/v1/recruiter/candidates/{share_id}", headers=rec_headers)
        assert rec_detail.status_code == 200, rec_detail.text
        detail_data = rec_detail.json()["data"]
        assert cand_email not in str(detail_data)
        assert "raw_text" not in detail_data

        # Recruiter benchmark comparison & review note
        rec_jobs = await client.get("/api/v1/recruiter/jobs", headers=rec_headers)
        assert rec_jobs.status_code == 200
        if rec_jobs.json()["jobs"]:
            job_id = rec_jobs.json()["jobs"][0]["id"]
            cmp_res = await client.post(
                "/api/v1/recruiter/compare",
                headers=rec_headers,
                json={"share_id": share_id, "job_id": job_id},
            )
            assert cmp_res.status_code == 200, cmp_res.text
            assert cmp_res.json()["advisory_only"] is True
            assert "hiring_probability" not in cmp_res.json()

        note_res = await client.post(
            f"/api/v1/recruiter/candidates/{share_id}/notes",
            headers=rec_headers,
            json={
                "advisory_summary": "Strong Python/PostgreSQL fundamentals; discuss distributed indexing.",
                "interview_focus": ["PostgreSQL indexing", "FastAPI async testing"],
            },
        )
        assert note_res.status_code == 200, note_res.text

        # Candidate revokes share -> recruiter immediately blocked
        rev_res = await client.post(f"/api/v1/shares/{share_id}/revoke", headers=cand_headers)
        assert rev_res.status_code == 200 and rev_res.json()["status"] == "revoked"

        rec_after_revoke = await client.get(f"/api/v1/recruiter/candidates/{share_id}", headers=rec_headers)
        assert rec_after_revoke.status_code == 403

        # 3. Task F: Admin RBAC + Truthful Ops + n>=30 gate
        assert (await client.get("/api/v1/admin/metrics", headers=cand_headers)).status_code == 403
        adm_health = await client.get("/api/v1/admin/health/ready", headers=adm_headers)
        assert adm_health.status_code == 200
        assert "embeddings" in adm_health.json()["components"]

        adm_metrics = await client.get("/api/v1/admin/metrics", headers=adm_headers)
        assert adm_metrics.status_code == 200
        assert "ingestion" in adm_metrics.json()

        adm_outcomes = await client.get("/api/v1/admin/outcomes/analytics", headers=adm_headers)
        assert adm_outcomes.status_code == 200
        assert adm_outcomes.json()["status"] == "insufficient_sample_size"
        assert adm_outcomes.json()["minimum_required_candidates"] == 30

        # 4. Task C: Password Change & Account Deletion
        pwd_chg = await client.post(
            "/api/v1/auth/change-password",
            headers=cand_headers,
            json={"current_password": password, "new_password": new_password},
        )
        assert pwd_chg.status_code == 200
        assert (await client.post("/api/v1/auth/login", json={"email": cand_email, "password": password})).status_code == 401
        new_login = await client.post("/api/v1/auth/login", json={"email": cand_email, "password": new_password})
        assert new_login.status_code == 200
        cand_headers_2 = {"Authorization": f"Bearer {new_login.json()['data']['access_token']}"}

        del_res = await client.delete("/api/v1/auth/me", headers=cand_headers_2)
        assert del_res.status_code == 200, del_res.text
        assert del_res.json()["deleted"] is True

        # File removed from disk & old credentials rejected & immutable audit preserved
        assert not os.path.exists(disk_path)
        assert (await client.get("/api/v1/auth/me", headers=cand_headers_2)).status_code == 401
        assert (await client.post("/api/v1/auth/login", json={"email": cand_email, "password": new_password})).status_code == 401

        async with AsyncSessionLocal() as db:
            await db.execute(text("SELECT set_config('app.current_tenant', :tid, true)"), {"tid": cand_tenant})
            audit_actions = (
                await db.execute(
                    text("SELECT action FROM audit_logs WHERE user_id = :uid"),
                    {"uid": cand_id},
                )
            ).scalars().all()
            assert "ACCOUNT_DELETED" in audit_actions

