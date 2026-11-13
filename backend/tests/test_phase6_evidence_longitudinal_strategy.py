"""Stage 2 Acceptance Tests: Evidence Intelligence 2.0, Longitudinal Skill History, Career Strategy & Scenario Optimizer."""
from __future__ import annotations

import uuid
from fastapi.testclient import TestClient

from app.main import app


def _register_and_login(client: TestClient, tag: str) -> dict:
    email = f"phase6-s2-{tag}-{uuid.uuid4().hex[:8]}@example.com"
    pwd = "StrongPassword123!"
    reg = client.post("/api/v1/auth/register", json={"email": email, "password": pwd, "role": "candidate"})
    assert reg.status_code == 200, reg.text
    token = reg.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}", "email": email}


def test_evidence_graph_conflicts_and_longitudinal_history():
    with TestClient(app) as client:
        h1 = _register_and_login(client, "cand1")
        headers1 = {"Authorization": h1["Authorization"]}
        h2 = _register_and_login(client, "cand2")
        headers2 = {"Authorization": h2["Authorization"]}

        # Empty profile -> Career pathways must return insufficient_profile_data rather than fake generic plans
        pw_empty = client.get("/api/v1/strategy/pathways", headers=headers1)
        assert pw_empty.status_code == 200
        assert pw_empty.json()["status"] == "insufficient_profile_data"
        assert pw_empty.json()["pathways"] == []

        # Upload real text resume and paste job description
        resume_txt = (
            b"Alex Candidate\n"
            b"Experience:\n"
            b"Backend Engineer at Acme (2022 - 2025): Built Python and FastAPI microservices using PostgreSQL and Docker.\n"
            b"Skills:\nPython, FastAPI, PostgreSQL, Docker\n"
        )
        up = client.post(
            "/api/v1/resumes/upload",
            headers=headers1,
            files={"file": ("resume.txt", resume_txt, "text/plain")},
        )
        assert up.status_code in (200, 201), up.text
        resume_id = up.json()["data"]["id"]

        # Reject one extracted skill, update proficiency, then create conflict via profile self-claim + overlapping dates
        r_det = client.get(f"/api/v1/resumes/{resume_id}", headers=headers1).json()["data"]
        skills_list = r_det["skills"]
        assert len(skills_list) >= 2
        first_sk = skills_list[0]
        second_sk = skills_list[1]
        first_sk_name = first_sk.get("skill_name") or first_sk.get("name")
        second_sk_name = second_sk.get("skill_name") or second_sk.get("name")

        prof_up = client.patch(
            f"/api/v1/resumes/{resume_id}/skills/{first_sk['id']}/proficiency",
            headers=headers1,
            json={"proficiency": 82.0},
        )
        assert prof_up.status_code == 200, prof_up.text

        rej = client.patch(
            f"/api/v1/resumes/{resume_id}/skills/{second_sk['id']}/review",
            headers=headers1,
            json={"status": "rejected"},
        )
        assert rej.status_code == 200, rej.text

        # Set overlapping experience dates + self-claimed skill + unverified extra skill -> detects conflicts!
        prof_put = client.put(
            "/api/v1/profile",
            headers=headers1,
            json={
                "display_name": "Alex Candidate",
                "target_role": "Applied Machine Learning Engineer",
                "career_interests": ["Machine Learning", "PyTorch"],
                "experience_entries": [
                    {"role": "Backend Engineer", "dates": "2021 - 2024"},
                    {"role": "Data Intern", "dates": "2022 - 2023"},
                ],
                "user_confirmed_skills": [
                    {"skill_name": second_sk_name, "canonical_id": second_sk.get("canonical_id")},
                    {"skill_name": "GraphQL", "canonical_id": "graphql"},
                ],
            },
        )
        assert prof_put.status_code == 200, prof_put.text

        # Task A: Evidence Graph + Conflicts + Freshness + Explicit Resolution
        g_resp = client.get("/api/v1/evidence/graph", headers=headers1)
        assert g_resp.status_code == 200, g_resp.text
        graph = g_resp.json()
        assert graph["summary"]["total_nodes"] > 0
        assert graph["summary"]["total_edges"] > 0
        conflict_types = {c["conflict_type"] for c in graph["conflicts"]}
        assert "conflicting_experience_dates" in conflict_types
        assert "rejected_evidence_reused" in conflict_types or "inconsistent_skill_claim" in conflict_types

        # Resolve one conflict explicitly
        c0 = graph["conflicts"][0]
        res_c = client.post(
            "/api/v1/evidence/conflicts/resolve",
            headers=headers1,
            json={
                "conflict_key": c0["conflict_key"],
                "conflict_type": c0["conflict_type"],
                "status": "kept_both",
                "resolution_note": "Overlap was concurrent part-time internship",
            },
        )
        assert res_c.status_code == 200, res_c.text
        assert res_c.json()["resolution_status"] == "kept_both"

        # Tenant isolation check: User 2 must not see User 1's graph nodes
        g2 = client.get("/api/v1/evidence/graph", headers=headers2).json()
        assert g2["summary"]["evidence_count"] == 0

        # Task B: Longitudinal timeline + non-overwritten proficiency history + assessment version checks
        a_get = client.get(f"/api/v1/skills/{first_sk_name}/assessment", headers=headers1)
        assert a_get.status_code == 200, a_get.text
        q_items = a_get.json()["questions"]
        answers = {(q.get("question_id") or q["id"]): 0 for q in q_items}
        a_sub1 = client.post(
            f"/api/v1/skills/{first_sk_name}/assessment",
            headers=headers1,
            json={"attempt_id": a_get.json()["attempt_id"], "answers": answers},
        )
        assert a_sub1.status_code == 200, a_sub1.text

        tl_resp = client.get(f"/api/v1/skills/{first_sk_name}/timeline", headers=headers1)
        assert tl_resp.status_code == 200, tl_resp.text
        tl = tl_resp.json()
        event_types = [e["event_type"] for e in tl["timeline"]]
        assert "proficiency_updated" in event_types
        assert "assessment_submitted" in event_types
        assert tl["freshness"]["invalidated"] is False

        an_resp = client.get("/api/v1/skills/longitudinal/analytics", headers=headers1)
        assert an_resp.status_code == 200
        assert an_resp.json()["history_events_count"] >= 2

        # Task C: Personalized Career Strategy + Plan Revision History + Milestones
        pw_ready = client.get("/api/v1/strategy/pathways", headers=headers1).json()
        assert pw_ready["status"] == "ready"
        assert len(pw_ready["pathways"]) >= 2
        top_pw = pw_ready["pathways"][0]
        assert top_pw["pathway_id"] == "applied_ml_engineer"  # User interest & target role alignment

        plan_save = client.post(
            "/api/v1/strategy/plans",
            headers=headers1,
            json={
                "title": "AI Transition Plan",
                "pathway_id": top_pw["pathway_id"],
                "target_role": top_pw["target_role"],
                "stages": top_pw["stages"],
                "assumptions": ["10h/week practice"],
                "initial_milestones": [{"title": "Build PyTorch API", "milestone_type": "project", "target_skill": "PyTorch"}],
            },
        )
        assert plan_save.status_code == 201, plan_save.text
        plan_data = plan_save.json()
        assert plan_data["version"] == 1
        ms_id = plan_data["milestones"][0]["id"]

        # Update plan creates version 2 without losing v1 in revision_history
        plan_v2 = client.post(
            "/api/v1/strategy/plans",
            headers=headers1,
            json={
                "existing_plan_id": plan_data["id"],
                "title": "AI Transition Plan v2",
                "pathway_id": top_pw["pathway_id"],
                "target_role": top_pw["target_role"],
                "stages": top_pw["stages"],
            },
        )
        assert plan_v2.status_code == 201
        assert plan_v2.json()["version"] == 2
        assert len(plan_v2.json()["revision_history"]) == 1

        ms_patch = client.patch(
            f"/api/v1/strategy/milestones/{ms_id}",
            headers=headers1,
            json={"status": "completed", "notes": "Done"},
        )
        assert ms_patch.status_code == 200
        assert ms_patch.json()["status"] == "completed"


def test_scenario_crud_comparison_and_strategy_optimizer():
    with TestClient(app) as client:
        h = _register_and_login(client, "opt")
        headers = {"Authorization": h["Authorization"]}

        resume_txt = b"Skills: Python, SQL\nExperience:\nDeveloper for 2 years building Python SQL tools.\n"
        res_id = client.post(
            "/api/v1/resumes/upload",
            headers=headers,
            files={"file": ("cv.txt", resume_txt, "text/plain")},
        ).json()["data"]["id"]

        # Create manual JD analysis
        jd_resp = client.post(
            "/api/v1/jobs/manual",
            headers=headers,
            json={
                "title": "ML Backend Engineer",
                "company": "OpenLab",
                "description": "Requires Python, SQL, FastAPI, Docker, PyTorch.",
                "requirements": [
                    {"skill_name": "Python", "importance": "required"},
                    {"skill_name": "SQL", "importance": "required"},
                    {"skill_name": "FastAPI", "importance": "required"},
                    {"skill_name": "Docker", "importance": "required"},
                    {"skill_name": "PyTorch", "importance": "preferred"},
                ],
                "years_required": 2.0,
            },
        )
        assert jd_resp.status_code in (200, 201), jd_resp.text
        analysis_id = jd_resp.json()["analysis_id"]

        # Strategy Optimization (Task E4)
        opt = client.post(
            f"/api/v1/analyses/{analysis_id}/strategy/optimize",
            headers=headers,
            json={"strategy_mode": "foundational_first", "weekly_hours": 8, "horizon_weeks": 4},
        )
        assert opt.status_code == 200, opt.text
        opt_body = opt.json()
        assert opt_body["algorithm_version"] == "strategy-opt-v1"
        assert len(opt_body["recommended_sequence"]) >= 2

        # Save, rename, compare, soft-delete & restore scenario
        s1 = client.post(
            f"/api/v1/analyses/{analysis_id}/scenarios",
            headers=headers,
            json={"name": "Add Docker", "scenario_type": "foundational_skill", "acquired_skills": ["Docker"], "baseline_readiness": 50.0, "simulated_readiness": 68.0, "delta": 18.0},
        ).json()
        s2 = client.post(
            f"/api/v1/analyses/{analysis_id}/scenarios",
            headers=headers,
            json={"name": "Add FastAPI + Docker", "scenario_type": "career_pathway_shift", "strategy_mode": "role_specialization", "acquired_skills": ["Docker", "FastAPI"], "baseline_readiness": 50.0, "simulated_readiness": 82.0, "delta": 32.0},
        ).json()

        comp = client.post(
            "/api/v1/analyses/scenarios/compare",
            headers=headers,
            json={"scenario_ids": [s1["id"], s2["id"]]},
        )
        assert comp.status_code == 200
        assert comp.json()["scenarios"][0]["id"] == s2["id"]

        ren = client.patch(
            f"/api/v1/analyses/scenarios/{s1['id']}",
            headers=headers,
            json={"name": "Docker Only v2"},
        )
        assert ren.status_code == 200 and ren.json()["name"] == "Docker Only v2"

        dlt = client.delete(f"/api/v1/analyses/scenarios/{s1['id']}", headers=headers)
        assert dlt.status_code == 200 and dlt.json()["is_deleted"] is True

        active_list = client.get(f"/api/v1/analyses/{analysis_id}/scenarios", headers=headers).json()
        assert all(x["id"] != s1["id"] for x in active_list)

        rst = client.post(f"/api/v1/analyses/scenarios/{s1['id']}/restore", headers=headers)
        assert rst.status_code == 200 and rst.json()["is_deleted"] is False
