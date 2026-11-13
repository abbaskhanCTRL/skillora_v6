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
from app.services.notification_service import create_notification


def test_phase4_pii_outcomes_notifications():
    asyncio.run(_run_pii_outcomes_notifications())


async def _run_pii_outcomes_notifications():
    unique = uuid.uuid4().hex[:8]
    email_a = f"p4_cand_a_{unique}@example.com"
    email_b = f"p4_cand_b_{unique}@example.com"
    password = "StrongTestPassword!123"
    raw_resume_sample = (
        "Summary: Senior Python Backend Engineer with FastAPI and PostgreSQL experience.\n"
        "Skills: Python, FastAPI, PostgreSQL, Docker\n"
        "Experience: Built distributed REST APIs and microservices across 5 years."
    )
    comment_secret = f"Confidential salary note {unique}"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        reg_a = await client.post("/api/v1/auth/register", json={"email": email_a, "password": password})
        assert reg_a.status_code in (200, 201), reg_a.text
        data_a = reg_a.json()["data"]
        token_a = data_a["access_token"]
        user_a_id = data_a["user"]["id"]
        tenant_a_id = data_a["user"]["tenant_id"]
        headers_a = {"Authorization": f"Bearer {token_a}"}

        reg_b = await client.post("/api/v1/auth/register", json={"email": email_b, "password": password})
        assert reg_b.status_code in (200, 201), reg_b.text
        headers_b = {"Authorization": f"Bearer {reg_b.json()['data']['access_token']}"}

        # 1. Verify Users PII encrypted in raw PostgreSQL storage
        async with AsyncSessionLocal() as db:
            await db.execute(text("SELECT set_config('app.current_tenant', :tid, true)"), {"tid": tenant_a_id})
            raw_email = (
                await db.execute(text("SELECT email FROM users WHERE id = :uid"), {"uid": user_a_id})
            ).scalar_one()
            assert raw_email != email_a
            assert len(raw_email) > 64
            assert all(c in "0123456789abcdefABCDEF" for c in raw_email)

        # 2. Upload resume -> encrypted raw_text in DB & AES-256-GCM file on disk
        res_up = await client.post(
            "/api/v1/resumes/upload",
            headers=headers_a,
            data={"raw_text": raw_resume_sample},
        )
        assert res_up.status_code in (200, 201), res_up.text
        resume_id = res_up.json()["id"]

        async with AsyncSessionLocal() as db:
            await db.execute(text("SELECT set_config('app.current_tenant', :tid, true)"), {"tid": tenant_a_id})
            row = (
                await db.execute(
                    text("SELECT raw_text, file_path FROM resumes WHERE id = :rid"),
                    {"rid": resume_id},
                )
            ).fetchone()
            assert row is not None
            raw_text_db, file_path_disk = row[0], row[1]
            assert raw_text_db != raw_resume_sample
            assert len(raw_text_db) > 64
            assert os.path.exists(file_path_disk)
            with open(file_path_disk, "rb") as fh:
                disk_bytes = fh.read()
            assert disk_bytes.startswith(b"SKLPII1\x00")
            assert b"Senior Python Backend Engineer" not in disk_bytes

        # 3. Outcomes Task A: no fabricated defaults, opt-in consent=False, encrypted comment, n>=30 gate
        out_create = await client.post(
            "/api/v1/outcomes",
            headers=headers_a,
            json={
                "target_role": "Backend Engineer",
                "company": "Acme Labs",
                "status": "applied",
                "comment": comment_secret,
            },
        )
        assert out_create.status_code == 201, out_create.text
        out_body = out_create.json()["data"]
        outcome_id = out_body["id"]
        assert out_body["analysis_id"] is None
        assert out_body["predicted_readiness"] is None
        assert out_body["consent_research"] is False
        assert out_body["comment"] == comment_secret

        async with AsyncSessionLocal() as db:
            await db.execute(text("SELECT set_config('app.current_tenant', :tid, true)"), {"tid": tenant_a_id})
            raw_comment = (
                await db.execute(text("SELECT comment FROM outcomes WHERE id = :oid"), {"oid": outcome_id})
            ).scalar_one()
            assert raw_comment != comment_secret
            assert len(raw_comment) > 64

        out_patch = await client.patch(
            f"/api/v1/outcomes/{outcome_id}",
            headers=headers_a,
            json={"status": "offer", "note": "Received written offer"},
        )
        assert out_patch.status_code == 200, out_patch.text
        assert out_patch.json()["status"] == "offer"
        assert len(out_patch.json()["milestones"]) >= 2

        out_analytics = await client.get("/api/v1/outcomes/analytics", headers=headers_a)
        assert out_analytics.status_code == 200
        an_data = out_analytics.json()["data"]
        assert an_data["aggregate_cohort"]["status"] == "insufficient_sample_size"
        assert an_data["aggregate_cohort"]["insufficient_data"] is True
        assert an_data["aggregate_cohort"]["minimum_required_candidates"] == 30

        # Consent grant + revoke
        c_grant = await client.post(
            "/api/v1/outcomes/consent",
            headers=headers_a,
            json={"outcome_id": outcome_id, "consent_research": True},
        )
        assert c_grant.status_code == 200 and c_grant.json()["consent_research"] is True

        c_revoke = await client.post(
            "/api/v1/outcomes/consent",
            headers=headers_a,
            json={"outcome_id": outcome_id, "consent_research": False},
        )
        assert c_revoke.status_code == 200 and c_revoke.json()["consent_research"] is False

        # 4. Notifications Task B: persistence, deduplication, PII hygiene, tenant isolation, mark read
        notif_resp = await client.get("/api/v1/notifications", headers=headers_a)
        assert notif_resp.status_code == 200, notif_resp.text
        notif_list = notif_resp.json()["notifications"]
        assert len(notif_list) >= 2
        for item in notif_list:
            assert email_a not in item["title"]
            assert email_a not in item["message"]

        # Idempotent dedup_key check
        async with AsyncSessionLocal() as db:
            n1 = await create_notification(
                db,
                user_id=user_a_id,
                tenant_id=tenant_a_id,
                notification_type="security_update",
                title="Test Dedup",
                message=f"Triggered for {email_a}",
                dedup_key=f"dedup-test-{unique}",
                commit=True,
            )
            n2 = await create_notification(
                db,
                user_id=user_a_id,
                tenant_id=tenant_a_id,
                notification_type="security_update",
                title="Test Dedup",
                message="Duplicate should be ignored",
                dedup_key=f"dedup-test-{unique}",
                commit=True,
            )
            assert n1.id == n2.id
            assert email_a not in n1.message

        # Cross-tenant isolation check
        first_id = notif_list[0]["id"]
        b_get = await client.get(f"/api/v1/notifications/{first_id}", headers=headers_b)
        assert b_get.status_code == 404

        read_one = await client.patch(f"/api/v1/notifications/{first_id}/read", headers=headers_a)
        assert read_one.status_code == 200 and read_one.json()["is_read"] is True

        read_all = await client.post("/api/v1/notifications/read-all", headers=headers_a)
        assert read_all.status_code == 200 and read_all.json()["unread_count"] == 0

        unread = await client.get("/api/v1/notifications/unread-count", headers=headers_a)
        assert unread.status_code == 200 and unread.json()["unread_count"] == 0

