import asyncio
import sys
import uuid
from pathlib import Path
from httpx import ASGITransport, AsyncClient

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.main import app


def test_phase3_task_abc_profile_manual_jd_and_compare():
    asyncio.run(_run_phase3_task_abc())


async def _run_phase3_task_abc():
    unique = uuid.uuid4().hex[:8]
    email_a = f"p3_user_a_{unique}@example.com"
    email_b = f"p3_user_b_{unique}@example.com"
    password = "StrongTestPassword!123"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        reg_a = await client.post(
            "/api/v1/auth/register",
            json={"email": email_a, "password": password},
        )
        assert reg_a.status_code in (200, 201), reg_a.text
        token_a = reg_a.json()["data"]["access_token"]
        headers_a = {"Authorization": f"Bearer {token_a}"}

        reg_b = await client.post(
            "/api/v1/auth/register",
            json={"email": email_b, "password": password},
        )
        assert reg_b.status_code in (200, 201), reg_b.text
        headers_b = {"Authorization": f"Bearer {reg_b.json()['data']['access_token']}"}

        # Task A: Persistent Candidate Profile & Preferences
        prof_get = await client.get("/api/v1/profile", headers=headers_a)
        assert prof_get.status_code == 200, prof_get.text
        assert "user_id" in prof_get.json()

        # Upload a real resume so resume_extracted vs user_confirmed provenance are both tested
        res_upload = await client.post(
            "/api/v1/resumes/upload",
            headers=headers_a,
            data={
                "raw_text": (
                    "EXPERIENCE\n"
                    "Senior Backend Engineer (2021 - Present)\n"
                    "Built Python, FastAPI, PostgreSQL, Docker, and Git services for distributed APIs."
                ),
            },
        )
        assert res_upload.status_code in (200, 201), res_upload.text
        resume_id = res_upload.json().get("id") or res_upload.json()["data"]["id"]

        prof_patch = await client.patch(
            "/api/v1/profile",
            headers=headers_a,
            json={
                "display_name": "Candidate Alpha",
                "headline": "Backend & AI Platform Engineer",
                "target_role": "Senior Python Engineer",
                "target_career_path": "ML Platform Architect",
                "preferred_locations": ["Remote", "Bengaluru"],
                "preferred_employment_type": "Full-time",
                "experience_years": 4.5,
                "selected_resume_id": resume_id,
                "user_confirmed_skills": [
                    {"skill_name": "Kubernetes", "proficiency": 0.65, "source": "user_confirmed"}
                ],
                "education_entries": [
                    {"title": "B.Tech Computer Science", "organization": "NIT", "source": "user_confirmed"}
                ],
            },
        )
        assert prof_patch.status_code == 200, prof_patch.text
        patched = prof_patch.json()
        assert patched["target_role"] == "Senior Python Engineer"
        assert patched["experience_years"] == 4.5
        assert patched["experience_years_source"] == "user_confirmed"
        assert patched["selected_resume_id"] == resume_id
        assert len(patched["user_confirmed_skills"]) == 1
        assert patched["user_confirmed_skills"][0]["source"] == "user_confirmed"
        assert any(s["source"] == "resume_extracted" for s in patched["resume_extracted_skills"])
        assert patched["completion_pct"] >= 70
        assert patched["is_completed"] is True

        # Cross-tenant / invalid selected_resume_id must 404
        bad_resume_patch = await client.patch(
            "/api/v1/profile",
            headers=headers_b,
            json={"selected_resume_id": resume_id},
        )
        assert bad_resume_patch.status_code == 404

        hist = await client.get("/api/v1/profile/history", headers=headers_a)
        assert hist.status_code == 200
        assert len(hist.json()["history"]) >= 2

        pref_patch = await client.patch(
            "/api/v1/settings/preferences",
            headers=headers_a,
            json={"target_weekly_hours": 12, "learning_style": "project_based"},
        )
        assert pref_patch.status_code == 200
        assert pref_patch.json()["target_weekly_hours"] == 12
        pref_get = await client.get("/api/v1/settings/preferences", headers=headers_a)
        assert pref_get.json()["learning_style"] == "project_based"

        # Task B: Manual JD Analysis validation + real structured extraction + requirement editing
        short_jd = await client.post(
            "/api/v1/jobs/manual",
            headers=headers_a,
            json={"title": "Too Short", "description": "Python job"},
        )
        assert short_jd.status_code == 422

        manual_jd = await client.post(
            "/api/v1/jobs/manual",
            headers=headers_a,
            json={
                "title": "Senior Backend Engineer",
                "company": "Acme Platform",
                "description": (
                    "We seek a Senior Backend Engineer with 4+ years of experience.\n"
                    "Responsibilities:\n"
                    "- Design resilient microservices using Python, FastAPI, PostgreSQL, and Docker.\n"
                    "- Operate Kubernetes workloads in AWS.\n"
                    "Preferred:\n"
                    "- Experience with Redis and GraphQL is a plus.\n"
                    "Bachelor's degree in Computer Science."
                ),
            },
        )
        assert manual_jd.status_code == 200, manual_jd.text
        jd_data = manual_jd.json()
        assert jd_data["data_provenance"] == "manual"
        assert "Python" in jd_data["required_skills"]
        assert "PostgreSQL" in jd_data["required_skills"]
        assert jd_data["compatibility"] is not None
        assert jd_data["dimensions"]["skill_coverage"]["status"] == "available"
        assert len(jd_data["responsibilities"]) >= 1
        job_id_1 = jd_data["job_id"]

        # Candidate can review/edit extracted requirements
        req_edit = await client.patch(
            f"/api/v1/jobs/{job_id_1}/requirements",
            headers=headers_a,
            json={
                "requirements": [
                    {"skill_name": "Python", "importance": "required"},
                    {"skill_name": "FastAPI", "importance": "required"},
                    {"skill_name": "Docker", "importance": "required"},
                    {"skill_name": "Kubernetes", "importance": "required"},
                    {"skill_name": "PostgreSQL", "importance": "required"},
                    {"skill_name": "Terraform", "importance": "preferred"},
                ]
            },
        )
        assert req_edit.status_code == 200, req_edit.text
        assert "Terraform" in req_edit.json()["optional_skills"]

        # Create second manual job for comparison
        manual_jd_2 = await client.post(
            "/api/v1/jobs/manual",
            headers=headers_a,
            json={
                "title": "Frontend React Developer",
                "description": (
                    "Seeking a Frontend Engineer with 3+ years building TypeScript, React, Next.js, "
                    "Tailwind CSS, and GraphQL web applications with Playwright end-to-end testing."
                ),
            },
        )
        assert manual_jd_2.status_code == 200, manual_jd_2.text
        job_id_2 = manual_jd_2.json()["job_id"]

        # Task C: Real Job Comparison using ScoringEngine 5-D scores (distinct from retrieval score)
        cmp_res = await client.post(
            "/api/v1/jobs/compare",
            headers=headers_a,
            json={"job_ids": [job_id_1, job_id_2]},
        )
        assert cmp_res.status_code == 200, cmp_res.text
        compared = cmp_res.json()
        assert len(compared) == 2
        by_id = {item["id"]: item for item in compared}
        assert by_id[job_id_1]["compatibility_score"] is not None
        score_1 = by_id[job_id_1]["compatibility_score"]
        score_2 = by_id[job_id_2]["compatibility_score"]
        if score_2 is not None:
            assert score_1 > score_2
        else:
            assert by_id[job_id_2]["partial"] is True
            assert (
                by_id[job_id_1]["dimensions"]["skill_coverage"]["value"]
                > by_id[job_id_2]["dimensions"]["skill_coverage"]["value"]
            )
        assert "retrieval_score" in by_id[job_id_1]
        assert "dimensions" in by_id[job_id_1]
        assert "skill_coverage" in by_id[job_id_1]["dimensions"]
        assert "matched_skills" in by_id[job_id_1]
        assert "missing_skills" in by_id[job_id_1]
