import asyncio
import sys
import uuid
from pathlib import Path
from httpx import ASGITransport, AsyncClient

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.main import app


def test_phase3_task_ghi_projects_validation_passport():
    asyncio.run(_run_phase3_task_ghi())


async def _run_phase3_task_ghi():
    unique = uuid.uuid4().hex[:8]
    email = f"p3_ghi_{unique}@example.com"
    password = "StrongTestPassword!123"
    sentinel_raw_secret = "CONFIDENTIAL_RAW_RESUME_SENTENCE_DO_NOT_EXPORT"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        reg = await client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password},
        )
        assert reg.status_code in (200, 201), reg.text
        headers = {"Authorization": f"Bearer {reg.json()['data']['access_token']}"}

        # Seed resume + profile
        res_up = await client.post(
            "/api/v1/resumes/upload",
            headers=headers,
            data={
                "raw_text": (
                    f"EXPERIENCE\nBackend Engineer (2022 - Present)\nPython, FastAPI, SQL.\n{sentinel_raw_secret}"
                )
            },
        )
        assert res_up.status_code in (200, 201), res_up.text

        await client.patch(
            "/api/v1/profile",
            headers=headers,
            json={
                "display_name": "Ghi Candidate",
                "target_role": "Platform Engineer",
                "user_confirmed_skills": [{"skill_name": "Docker", "proficiency": 0.7, "source": "user_confirmed"}],
            },
        )

        # Task G: Curated Project Recommendations & Portfolio Progress
        proj_list = await client.get("/api/v1/projects/recommendations", headers=headers)
        assert proj_list.status_code == 200, proj_list.text
        proj_data = proj_list.json()
        assert len(proj_data["projects"]) >= 4
        target_pid = proj_data["projects"][0]["project_id"]

        save_proj = await client.post(
            f"/api/v1/projects/{target_pid}/save",
            headers=headers,
            json={"status": "saved", "notes": "Will build this sprint."},
        )
        assert save_proj.status_code == 200, save_proj.text
        assert save_proj.json()["progress_status"] == "saved"

        comp_proj = await client.patch(
            f"/api/v1/projects/{target_pid}/progress",
            headers=headers,
            json={
                "status": "completed",
                "evidence_text": "Implemented RBAC + RLS tests in FastAPI.",
                "evidence_url": "https://example.org/repo-evidence",
            },
        )
        assert comp_proj.status_code == 200, comp_proj.text
        assert comp_proj.json()["progress_status"] == "completed"
        assert comp_proj.json()["evidence_category"] == "project_evidence"

        # Task H: Skill Validation Studio without answer leakage or fake mastery
        curated_q = await client.get("/api/v1/skills/python/assessment", headers=headers)
        assert curated_q.status_code == 200, curated_q.text
        q_data = curated_q.json()
        assert q_data["content_origin"] == "curated_rubric"
        assert q_data["is_validated_exam"] is False
        for q in q_data["questions"]:
            assert "correct_option" not in q

        unval_q = await client.get("/api/v1/skills/obscurecustomtool/assessment", headers=headers)
        assert unval_q.status_code == 200, unval_q.text
        assert unval_q.json()["content_origin"] == "taxonomy_template_unvalidated"
        assert "Unvalidated" in unval_q.json()["validation_warning"]

        answers = {q["id"]: 1 for q in q_data["questions"]}
        sub_res = await client.post(
            "/api/v1/skills/python/assessment",
            headers=headers,
            json={"attempt_id": q_data["attempt_id"], "answers": answers},
        )
        assert sub_res.status_code == 200, sub_res.text
        graded = sub_res.json()
        assert graded["percentage"] == 100.0
        assert graded["evidence_category"] == "assessment_evidence"
        assert len(graded["rubric_breakdown"]) == len(q_data["questions"])

        hist = await client.get("/api/v1/skills/assessments/history", headers=headers)
        assert hist.status_code == 200
        assert any(a["attempt_id"] == graded["attempt_id"] for a in hist.json())

        # Task I: Portable Skill Passport JSON & PDF without leaking raw resume text
        passport_res = await client.get("/api/v1/passport", headers=headers)
        assert passport_res.status_code == 200, passport_res.text
        passport = passport_res.json()
        assert passport["raw_resume_excluded"] is True
        assert sentinel_raw_secret not in passport_res.text
        assert len(passport["confirmed_skills"]) >= 1
        assert len(passport["assessment_evidence"]) >= 1
        assert any(p["project_id"] == target_pid for p in passport["project_evidence"])

        filtered = await client.get("/api/v1/passport?sections=identity,project_evidence", headers=headers)
        assert filtered.status_code == 200
        assert filtered.json()["target_roles"] is None
        assert len(filtered.json()["project_evidence"]) >= 1

        pdf_res = await client.get("/api/v1/passport/pdf", headers=headers)
        assert pdf_res.status_code == 200
        assert pdf_res.headers["content-type"] == "application/pdf"
        assert pdf_res.content.startswith(b"%PDF")

