import asyncio
import sys
import uuid
from pathlib import Path
from httpx import ASGITransport, AsyncClient

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.main import app


def test_phase3_task_jk_copilot_reports_and_tailor():
    asyncio.run(_run_phase3_task_jk())


async def _run_phase3_task_jk():
    unique = uuid.uuid4().hex[:8]
    email = f"p3_jk_{unique}@example.com"
    password = "StrongTestPassword!123"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        reg = await client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password},
        )
        assert reg.status_code in (200, 201), reg.text
        headers = {"Authorization": f"Bearer {reg.json()['data']['access_token']}"}

        # Task J before analysis: Copilot MUST NOT emit fake 74/100 or Benchmark standard-01
        empty_chat = await client.post(
            "/api/v1/chat",
            headers=headers,
            json={"message": "What is my compatibility score?"},
        )
        assert empty_chat.status_code == 200, empty_chat.text
        ej = empty_chat.json()
        assert "74/100" not in ej["reply"]
        assert not any(c.get("record_id") == "standard-01" for c in ej["citations"])
        assert len(ej["structured_response"]["unavailable"]) >= 1

        # Upload real resume & update profile
        res_up = await client.post(
            "/api/v1/resumes/upload",
            headers=headers,
            data={
                "raw_text": (
                    "EXPERIENCE\n"
                    "Software Engineer (2021 - Present)\n"
                    "Developed backend APIs using Python, FastAPI, PostgreSQL, and SQL queries for analytics."
                )
            },
        )
        assert res_up.status_code in (200, 201), res_up.text
        resume_id = res_up.json().get("id") or res_up.json()["data"]["id"]

        await client.patch(
            "/api/v1/profile",
            headers=headers,
            json={"display_name": "Jordan Lee", "target_role": "Senior Backend Engineer"},
        )

        # Grounded Copilot after analysis exists
        chat_res = await client.post(
            "/api/v1/chat",
            headers=headers,
            json={"message": "Explain my score and top gaps."},
        )
        assert chat_res.status_code == 200, chat_res.text
        cj = chat_res.json()
        assert cj["grounding_mode"] in ("deterministic_grounded", "ollama_grounded")
        assert any(c["record_type"] == "Analysis" for c in cj["citations"])
        assert len(cj["tools_invoked"]) >= 1
        turn_id = cj["turn_id"]
        analysis_id = next(c["record_id"] for c in cj["citations"] if c["record_type"] == "Analysis")

        # Chat history & feedback
        hist_res = await client.get("/api/v1/chat/history", headers=headers)
        assert hist_res.status_code == 200
        assert len(hist_res.json()["sessions"]) >= 2

        fb_res = await client.post(
            "/api/v1/chat/feedback",
            headers=headers,
            json={"turn_id": turn_id, "feedback": "helpful"},
        )
        assert fb_res.status_code == 200
        assert fb_res.json()["feedback"] == "helpful"

        # Task K Part 1: PDF Report with candidate identity & null-safe metrics
        rep_list = await client.get("/api/v1/reports", headers=headers)
        assert rep_list.status_code == 200
        assert len(rep_list.json()) >= 1
        assert rep_list.json()[0]["job_title"]

        pdf_res = await client.get(f"/api/v1/reports/{analysis_id}/pdf", headers=headers)
        assert pdf_res.status_code == 200
        assert pdf_res.headers["content-type"] == "application/pdf"
        assert pdf_res.content.startswith(b"%PDF")

        # Task K Part 2: Fact-preserving Tailored Resume (NO fake 64.0 / 96.5 ATS numbers!)
        tailor_res = await client.post(
            "/api/v1/resumes/tailor",
            headers=headers,
            json={
                "resume_id": resume_id,
                "target_job_title": "Principal API Platform Engineer",
                "target_company": "DataCore",
                "target_required_skills": ["Python", "FastAPI", "PostgreSQL", "Kubernetes"],
            },
        )
        assert tailor_res.status_code == 200, tailor_res.text
        tj = tailor_res.json()
        assert tj["ats_score_before"] is None
        assert tj["ats_score_after"] is None
        assert tj["candidate_name"] == "Jordan Lee"
        assert "Python" in tj["highlighted_skills"]
        assert "Kubernetes" in tj["missing_skills"]
        assert tj["factuality_policy"] == "grounded_in_source_resume_no_fabricated_metrics"
        tailored_id = tj["id"]

        # Candidate can review/edit markdown and download
        edit_res = await client.patch(
            f"/api/v1/resumes/tailored/{tailored_id}",
            headers=headers,
            json={"edited_markdown": tj["edited_markdown"] + "\n\n- Reviewed manually by candidate."},
        )
        assert edit_res.status_code == 200
        assert "Reviewed manually by candidate." in edit_res.json()["edited_markdown"]

        dl_res = await client.get(f"/api/v1/resumes/tailored/{tailored_id}/download", headers=headers)
        assert dl_res.status_code == 200
        assert "96.5" not in dl_res.text
        assert "Reviewed manually by candidate." in dl_res.text

