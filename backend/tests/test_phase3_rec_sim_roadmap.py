import asyncio
import sys
import uuid
from pathlib import Path
from httpx import ASGITransport, AsyncClient

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.main import app
from app.services.roadmap_service import build_topological_roadmap


def test_kahn_topological_sort_ordering_and_cycle_detection(monkeypatch):
    from app.ml.taxonomy import taxonomy_service

    gaps = [
        {"skill_name": "Kubernetes", "status": "CRITICAL", "gap_size": 1.0, "priority": 0.9},
        {"skill_name": "Docker", "status": "MISSING", "gap_size": 1.0, "priority": 0.8},
        {"skill_name": "Linux", "status": "MISSING", "gap_size": 1.0, "priority": 0.6},
    ]
    fake_prereqs = {
        "Kubernetes": ["Docker"],
        "Docker": ["Linux"],
        "Linux": [],
    }
    monkeypatch.setattr(taxonomy_service, "get_prerequisites", lambda s: fake_prereqs.get(s, []))

    res = build_topological_roadmap(gaps=gaps, weekly_hours=8)
    assert res["cycle_detected"] is False
    order = res["kahn_order"]
    assert order.index("Linux") < order.index("Docker") < order.index("Kubernetes")

    # Cycle detection test (A <-> B)
    cycle_gaps = [
        {"skill_name": "Docker", "status": "MISSING", "gap_size": 1.0, "priority": 0.8},
        {"skill_name": "Kubernetes", "status": "MISSING", "gap_size": 1.0, "priority": 0.9},
    ]
    cyclic_prereqs = {
        "Docker": ["Kubernetes"],
        "Kubernetes": ["Docker"],
    }
    monkeypatch.setattr(taxonomy_service, "get_prerequisites", lambda s: cyclic_prereqs.get(s, []))
    res_cycle = build_topological_roadmap(gaps=cycle_gaps)
    assert res_cycle["cycle_detected"] is True
    assert len(res_cycle["cycle_nodes"]) == 2


def test_phase3_task_def_transitions_simulator_roadmap():
    asyncio.run(_run_phase3_task_def())


async def _run_phase3_task_def():
    unique = uuid.uuid4().hex[:8]
    email = f"p3_def_{unique}@example.com"
    password = "StrongTestPassword!123"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        reg = await client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password},
        )
        assert reg.status_code in (200, 201), reg.text
        headers = {"Authorization": f"Bearer {reg.json()['data']['access_token']}"}

        # Before uploading resume: recommendations must return honest insufficient_evidence
        empty_tr = await client.get("/api/v1/recommendations/transitions", headers=headers)
        assert empty_tr.status_code == 200, empty_tr.text
        assert empty_tr.json()["status"] == "insufficient_evidence"
        assert empty_tr.json()["candidate_has_evidence"] is False
        assert empty_tr.json()["recommendations"] == []

        # Upload real resume
        res_upload = await client.post(
            "/api/v1/resumes/upload",
            headers=headers,
            data={
                "raw_text": (
                    "EXPERIENCE\n"
                    "Software Engineer (2021 - Present)\n"
                    "Built Python, FastAPI, PostgreSQL, Docker, and Git services."
                )
            },
        )
        assert res_upload.status_code in (200, 201), res_upload.text
        analysis_id = (
            res_upload.json().get("analysis_id")
            or res_upload.json().get("data", {}).get("analysis_id")
        )
        if not analysis_id:
            analyses_list = await client.get("/api/v1/analyses/list", headers=headers)
            assert analyses_list.status_code == 200
            analysis_id = analyses_list.json()[0]["id"]

        # Task D: Real role transition recommendations
        tr_res = await client.get("/api/v1/recommendations/transitions", headers=headers)
        assert tr_res.status_code == 200, tr_res.text
        tr_data = tr_res.json()
        assert tr_data["status"] == "computed"
        assert len(tr_data["recommendations"]) >= 1
        first_rec = tr_data["recommendations"][0]
        assert first_rec["compatibility"] is not None
        assert "transferable_skills" in first_rec
        assert "dimensions" in first_rec

        # Task E: Dynamic What-If Simulator preserves original DB score & c_i=0 invariant
        base_analyses = (await client.get("/api/v1/analyses/list", headers=headers)).json()
        target_a = next(a for a in base_analyses if a["id"] == analysis_id)
        baseline_raw = target_a["readiness_raw"]
        missing_skill = next(
            (g["skill_name"] for g in target_a["gaps"] if g["status"] in ("MISSING", "CRITICAL")),
            "Kubernetes",
        )

        # Bare proficiency override on unacquired skill must keep c_i=0 (non-hypothetical acquisition)
        sim_ci0 = await client.post(
            f"/api/v1/analyses/{analysis_id}/simulate",
            headers=headers,
            json={"proficiencies": {missing_skill: 95.0}},
        )
        assert sim_ci0.status_code == 200, sim_ci0.text
        ci0_data = sim_ci0.json()["data"]
        assert ci0_data["delta"] == 0.0

        # Explicit hypothetical acquisition increases score without mutating DB
        sim_acq = await client.post(
            f"/api/v1/analyses/{analysis_id}/simulate",
            headers=headers,
            json={"acquired_skills": [missing_skill], "proficiencies": {missing_skill: 85.0}},
        )
        assert sim_acq.status_code == 200, sim_acq.text
        acq_data = sim_acq.json()["data"]
        assert acq_data["hypothetical"] is True
        assert acq_data["simulated_readiness"] >= acq_data["current_readiness"]
        assert missing_skill in acq_data["acquired_skills"]

        # Verify DB analysis was untouched
        after_analyses = (await client.get("/api/v1/analyses/list", headers=headers)).json()
        after_a = next(a for a in after_analyses if a["id"] == analysis_id)
        assert after_a["readiness_raw"] == baseline_raw

        # Save scenario
        save_sc = await client.post(
            f"/api/v1/analyses/{analysis_id}/scenarios",
            headers=headers,
            json={
                "name": f"Learn {missing_skill}",
                "acquired_skills": [missing_skill],
                "baseline_readiness": acq_data["current_readiness"],
                "simulated_readiness": acq_data["simulated_readiness"],
                "delta": acq_data["delta"],
                "assumptions": acq_data["assumptions"],
            },
        )
        assert save_sc.status_code == 200, save_sc.text
        list_sc = await client.get(f"/api/v1/analyses/{analysis_id}/scenarios", headers=headers)
        assert list_sc.status_code == 200
        assert any(s["name"] == f"Learn {missing_skill}" for s in list_sc.json())

        # Task F: Adaptive Kahn Roadmap generation, progress updates & version history
        gen_rm = await client.post(
            "/api/v1/roadmaps/generate",
            headers=headers,
            json={"analysis_id": analysis_id, "weekly_hours": 10},
        )
        assert gen_rm.status_code == 200, gen_rm.text
        gen_data = gen_rm.json()
        assert gen_data["version"] >= 2
        assert len(gen_data["items"]) >= 1
        item_id = gen_data["items"][0]["id"]

        upd_rm = await client.patch(
            f"/api/v1/roadmaps/items/{item_id}",
            headers=headers,
            json={"progress_status": "completed", "user_notes": "Built prototype and tests."},
        )
        assert upd_rm.status_code == 200, upd_rm.text
        assert upd_rm.json()["completed"] is True
        assert upd_rm.json()["progress_status"] == "completed"
        assert upd_rm.json()["user_notes"] == "Built prototype and tests."

        hist_rm = await client.get(f"/api/v1/roadmaps/history?analysis_id={analysis_id}", headers=headers)
        assert hist_rm.status_code == 200, hist_rm.text
        assert len(hist_rm.json()["versions"]) >= 2

