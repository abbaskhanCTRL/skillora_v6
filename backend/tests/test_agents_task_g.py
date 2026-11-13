import asyncio
import uuid

from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient

from app.agents.agents import ExplainabilityAgent, LearningRoadmapAgent, RecommendationAgent
from app.agents.orchestrator import orchestrator
from app.agents.state import AnalysisState
from app.api.v1.agents import AGENT_PIPELINE
from app.main import app


def test_canonical_ten_agent_registry_alignment():
    expected_names = [
        "ResumeAgent",
        "SkillAgent",
        "JobAgent",
        "GapAgent",
        "MarketAgent",
        "RecommendationAgent",
        "LearningRoadmapAgent",
        "ExplainabilityAgent",
        "ReportAgent",
        "ValidationAgent",
    ]
    api_names = [a["name"] for a in AGENT_PIPELINE]
    orch_names = [a.name for a, _ in orchestrator.agents]
    assert api_names == expected_names
    assert orch_names == expected_names
    assert "Ingestion Agent" not in api_names
    assert "Outcome Analytics Agent" not in api_names


def test_agents_no_hardcoded_recommendations_or_fake_urls():
    async def _run():
        state = AnalysisState(
            run_id=f"unit-{uuid.uuid4().hex[:6]}",
            tenant_id="",
            extracted_skills=[
                {"skill_name": "Python", "canonical_id": "python", "self_proficiency": 85.0},
                {"skill_name": "PostgreSQL", "canonical_id": "postgresql", "self_proficiency": 80.0},
            ],
            gaps=[
                {
                    "skill_name": "Docker",
                    "importance": "required",
                    "status": "CRITICAL",
                    "gap_size": 80.0,
                    "base_credit": 0.0,
                    "priority": 1.0,
                }
            ],
            scores={
                "readiness_raw": None,
                "skill_coverage": {"value": 50.0, "status": "available"},
                "critical_coverage": {"value": 0.0, "status": "available"},
                "semantic_alignment": {"value": None, "status": "unavailable"},
                "experience": {"value": None, "status": "unavailable"},
                "market": {"value": None, "status": "unavailable"},
            },
        )
        rec_out = await RecommendationAgent().execute(state)
        recs = rec_out["recommendations"]
        assert isinstance(recs, list)
        # Ensure legacy hardcoded triplet (Senior Backend Engineer 88.0 / AI ML 74.0 / Cloud DevOps 68.0) is gone
        assert not (
            len(recs) == 3
            and recs[0].get("compatibility_estimate") == 88.0
            and recs[1].get("compatibility_estimate") == 74.0
        )

        road_out = await LearningRoadmapAgent().execute(state)
        for item in road_out["roadmap"]:
            assert item["target_skill"] != "LangGraph"
            for res in item.get("resources", []):
                assert "coursera.org" not in str(res.get("url", ""))
                assert "arxiv.org" not in str(res.get("url", ""))
                assert "devdocs.io" not in str(res.get("url", ""))

        exp_out = await ExplainabilityAgent().execute(state)
        overview_text = exp_out["explanations"][0]["narrative"]
        assert "None%" not in overview_text
        assert "unavailable" in overview_text.lower()

    asyncio.run(_run())


def test_agent_run_async_lifecycle_failure_and_ownership():
    async def _run():
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            email_a = f"agent_a_{uuid.uuid4().hex[:8]}@skillora.ai"
            email_b = f"agent_b_{uuid.uuid4().hex[:8]}@skillora.ai"
            ra = await client.post("/api/v1/auth/register", json={"email": email_a, "password": "StrongPassword123!", "tenant_name": "AgentOrgA"})
            rb = await client.post("/api/v1/auth/register", json={"email": email_b, "password": "StrongPassword123!", "tenant_name": "AgentOrgB"})
            assert ra.status_code == 200 and rb.status_code == 200
            tok_a = ra.json()["data"]["access_token"]
            tok_b = rb.json()["data"]["access_token"]

            # 1. User A with NO resume starts an agent run -> must fail honestly, NOT fake 100% completion
            fail_start = await client.post(
                "/api/v1/agents/run",
                headers={"Authorization": f"Bearer {tok_a}"},
                json={},
            )
            assert fail_start.status_code == 200
            fail_run_id = fail_start.json()["job_id"]

            fail_status_data = None
            for _ in range(30):
                st = await client.get(
                    f"/api/v1/agents/status/{fail_run_id}",
                    headers={"Authorization": f"Bearer {tok_a}"},
                )
                assert st.status_code == 200
                fail_status_data = st.json()
                if fail_status_data["status"] == "failed":
                    break
                await asyncio.sleep(0.1)

            assert fail_status_data is not None
            assert fail_status_data["status"] == "failed"
            assert "resume" in (fail_status_data.get("error") or "").lower()
            # Unexecuted downstream agents must remain pending (progress 0), never fabricated as completed
            downstream = {a["name"]: a for a in fail_status_data["agents"]}
            assert downstream["ValidationAgent"]["status"] == "pending"
            assert downstream["ValidationAgent"]["progress"] == 0

            # 2. Cross-tenant / cross-user access must return 404
            forbidden_st = await client.get(
                f"/api/v1/agents/status/{fail_run_id}",
                headers={"Authorization": f"Bearer {tok_b}"},
            )
            assert forbidden_st.status_code == 404
            forbidden_ticket = await client.post(
                f"/api/v1/agents/{fail_run_id}/ws-ticket",
                headers={"Authorization": f"Bearer {tok_b}"},
            )
            assert forbidden_ticket.status_code == 404

            # 3. Upload a real resume + create a real job for User A, then run the full 10-agent pipeline
            up = await client.post(
                "/api/v1/resumes/upload",
                headers={"Authorization": f"Bearer {tok_a}"},
                files={
                    "file": (
                        "candidate.txt",
                        b"EXPERIENCE\n4 years of Python, FastAPI, PostgreSQL, and Docker backend engineering.\nSKILLS\nPython, FastAPI, PostgreSQL, Docker, Git",
                        "text/plain",
                    )
                },
            )
            assert up.status_code == 200
            resume_id = up.json()["data"]["id"]

            job_res = await client.post(
                "/api/v1/jobs/paste",
                headers={"Authorization": f"Bearer {tok_a}"},
                json={
                    "title": f"Backend Engineer {uuid.uuid4().hex[:4]}",
                    "company": "VerifyCorp",
                    "description": "Requires 3 years experience with Python, FastAPI, PostgreSQL, Docker, Kubernetes.",
                    "is_public": False,
                },
            )
            assert job_res.status_code == 200
            job_id = job_res.json()["data"]["id"]

            ok_start = await client.post(
                "/api/v1/agents/run",
                headers={"Authorization": f"Bearer {tok_a}"},
                json={"resume_id": resume_id, "job_id": job_id},
            )
            assert ok_start.status_code == 200
            ok_run_id = ok_start.json()["job_id"]
            assert ok_start.json()["status"] == "pending"

            ok_status = None
            for _ in range(60):
                st = await client.get(
                    f"/api/v1/agents/status/{ok_run_id}",
                    headers={"Authorization": f"Bearer {tok_a}"},
                )
                assert st.status_code == 200
                ok_status = st.json()
                if ok_status["status"] in ("completed", "partial", "failed"):
                    break
                await asyncio.sleep(0.15)

            assert ok_status is not None
            assert ok_status["status"] in ("completed", "partial")
            assert ok_status["progress"] == 100
            assert ok_status["analysis_id"] == ok_run_id
            assert len(ok_status["agents"]) == 10
            assert all(a["status"] == "completed" for a in ok_status["agents"])

            # Verify Analysis persisted cleanly and is readable
            an_res = await client.get(
                f"/api/v1/analyses/{ok_run_id}",
                headers={"Authorization": f"Bearer {tok_a}"},
            )
            assert an_res.status_code == 200

    asyncio.run(_run())


def test_websocket_replay_and_single_use_ticket():
    with TestClient(app) as client:
        email = f"ws_user_{uuid.uuid4().hex[:8]}@skillora.ai"
        reg = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": "StrongPassword123!", "tenant_name": "WsOrg"},
        )
        assert reg.status_code == 200
        tok = reg.json()["data"]["access_token"]
        headers = {"Authorization": f"Bearer {tok}"}

        up = client.post(
            "/api/v1/resumes/upload",
            headers=headers,
            files={"file": ("cv.txt", b"SKILLS\nPython, FastAPI, PostgreSQL\n3 years experience.", "text/plain")},
        )
        assert up.status_code == 200
        resume_id = up.json()["data"]["id"]

        run_res = client.post("/api/v1/agents/run", headers=headers, json={"resume_id": resume_id})
        assert run_res.status_code == 200
        run_id = run_res.json()["job_id"]

        ticket_res = client.post(f"/api/v1/agents/{run_id}/ws-ticket", headers=headers)
        assert ticket_res.status_code == 200
        ticket = ticket_res.json()["data"]["ticket"]

        frames = []
        with client.websocket_connect(f"/ws/agents/{run_id}?ticket={ticket}") as ws:
            for _ in range(40):
                msg = ws.receive_json()
                frames.append(msg)
                if msg.get("type") in ("done", "error"):
                    break

        assert any(f.get("type") == "connected" for f in frames)
        assert any(f.get("type") == "agent_event" for f in frames)
        assert frames[-1].get("type") == "done"
        assert frames[-1].get("progress") == 100

        # Ticket is single-use: reconnecting with same ticket must fail
        try:
            with client.websocket_connect(f"/ws/agents/{run_id}?ticket={ticket}") as _ws2:
                assert False, "Reused WS ticket should be rejected"
        except Exception:
            pass

        # Mint a fresh ticket on already-completed run -> should replay full trace from PostgreSQL DB
        ticket_res2 = client.post(f"/api/v1/agents/{run_id}/ws-ticket", headers=headers)
        assert ticket_res2.status_code == 200
        ticket2 = ticket_res2.json()["data"]["ticket"]

        replay_frames = []
        with client.websocket_connect(f"/ws/agents/{run_id}?ticket={ticket2}") as ws_replay:
            for _ in range(40):
                msg = ws_replay.receive_json()
                replay_frames.append(msg)
                if msg.get("type") in ("done", "error"):
                    break

        replay_agents = {f.get("agent_name") for f in replay_frames if f.get("type") == "agent_event"}
        assert "ResumeAgent" in replay_agents
        assert "ValidationAgent" in replay_agents
        assert replay_frames[-1].get("type") == "done"

