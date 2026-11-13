"""Phase 6 Stage 4 tests: Proactive Copilot (I), Controlled Agents (J), Outcome Learning (K), Integrations (L), Feedback & Analytics (M)."""
from __future__ import annotations

import json
import time
import uuid
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.database import sync_engine
from app.main import app
from app.services.integration_service import verify_webhook_signature


def _reg(client: TestClient, prefix: str, role: str = "candidate") -> dict:
    uid = uuid.uuid4().hex[:8]
    email = f"{prefix}_{uid}@skillora-test.local"
    pwd = f"TestP@ss!{uid}99"
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": pwd, "full_name": f"{prefix.title()} User", "role": "candidate"},
    )
    assert res.status_code in (200, 201), res.text
    data = res.json()["data"]
    user_obj = data["user"]
    token = data["access_token"]
    if role != "candidate":
        with sync_engine.begin() as conn:
            conn.execute(text("SELECT set_config('app.current_tenant', :tid, true)"), {"tid": user_obj["tenant_id"]})
            conn.execute(text("UPDATE users SET role = :r WHERE id = :uid"), {"r": role, "uid": user_obj["id"]})
        login_res = client.post("/api/v1/auth/login", json={"email": email, "password": pwd})
        assert login_res.status_code == 200, login_res.text
        token = login_res.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}", "email": email, "user_id": user_obj["id"], "tenant_id": user_obj["tenant_id"]}


def test_proactive_copilot_action_gate_and_agent_collaboration():
    with TestClient(app) as client:
        cand = _reg(client, "copagent")
        headers = {"Authorization": cand["Authorization"]}

        # Tool registry includes new Phase 6 read & verification tools
        tools_res = client.get("/api/v1/agents/tools", headers=headers)
        assert tools_res.status_code == 200, tools_res.text
        tool_names = {t["name"] for t in tools_res.json()["tools"]}
        for expected in (
            "copilot.load_evidence_graph",
            "copilot.load_longitudinal_history",
            "copilot.load_career_strategy",
            "copilot.load_portfolio_summary",
            "copilot.load_market_watchlist",
            "copilot.propose_action",
            "validation.verify_pipeline",
        ):
            assert expected in tool_names

        # Seed resume + conflicting profile + job analysis so agent run & proactive insights have real records
        up = client.post(
            "/api/v1/resumes/upload",
            headers=headers,
            files={
                "file": (
                    "resume.txt",
                    b"Taylor Dev\nExperience:\nSoftware Engineer 2021-2025: Built Python, FastAPI, PostgreSQL services.\nSkills: Python, FastAPI, PostgreSQL\n",
                    "text/plain",
                )
            },
        )
        assert up.status_code in (200, 201), up.text
        resume_id = up.json()["data"]["id"]

        client.put(
            "/api/v1/profile",
            headers=headers,
            json={
                "display_name": "Taylor Dev",
                "target_role": "Backend Engineer",
                "experience_entries": [
                    {"title": "SE", "organization": "A", "start_date": "2020-01", "end_date": "2023-06"},
                    {"title": "Intern", "organization": "B", "start_date": "2021-06", "end_date": "2022-06"},
                ],
                "user_confirmed_skills": [{"skill_name": "Docker", "canonical_skill_id": "docker"}],
            },
        )

        jd = client.post(
            "/api/v1/jobs/manual",
            headers=headers,
            json={
                "title": "Senior Backend Engineer",
                "company": "AcmeCloud",
                "description": "Python, FastAPI, PostgreSQL, Docker, Kubernetes",
                "requirements": [
                    {"skill_name": "Python", "importance": "required"},
                    {"skill_name": "FastAPI", "importance": "required"},
                    {"skill_name": "Docker", "importance": "required"},
                    {"skill_name": "Kubernetes", "importance": "preferred"},
                ],
                "years_required": 3.0,
            },
        )
        assert jd.status_code in (200, 201), jd.text
        jd_body = jd.json()
        analysis_id = jd_body["analysis_id"]
        job_id = jd_body.get("job_id")

        # Trigger 10-agent orchestrator run and inspect controlled collaboration trace + HITL intervention
        run_start = client.post(
            "/api/v1/agents/run",
            headers=headers,
            json={"resume_id": resume_id, "job_id": job_id, "analysis_id": analysis_id},
        )
        assert run_start.status_code == 200, run_start.text
        run_id = run_start.json().get("run_id") or run_start.json().get("job_id")
        assert run_id

        final_status = None
        for _ in range(40):
            st = client.get(f"/api/v1/agents/status/{run_id}", headers=headers)
            assert st.status_code == 200
            final_status = st.json()["status"]
            if final_status in ("completed", "partial", "failed"):
                break
            time.sleep(0.15)
        assert final_status in ("completed", "partial"), final_status

        collab = client.get(f"/api/v1/agents/runs/{run_id}/collaboration", headers=headers)
        assert collab.status_code == 200, collab.text
        collab_json = collab.json()
        assert collab_json["collaboration_plan"]["total_agents"] == 10
        assert isinstance(collab_json["verification_summary"].get("checks"), list)

        intervene = client.post(
            f"/api/v1/agents/runs/{run_id}/intervene",
            headers=headers,
            json={"action": "approve", "note": "Verified skill evidence manually"},
        )
        assert intervene.status_code == 200, intervene.text
        assert intervene.json()["approval_status"] == "approved"
        assert len(intervene.json()["verification_summary"]["human_interventions"]) >= 1

        # Task I: Proactive insights & toggle opt-out
        pro_on = client.get("/api/v1/chat/proactive", headers=headers)
        assert pro_on.status_code == 200, pro_on.text
        assert pro_on.json()["enabled"] is True
        assert pro_on.json()["count"] >= 1

        toggle_off = client.patch(
            "/api/v1/profile",
            headers=headers,
            json={"preferences": {"proactive_copilot_enabled": False}},
        )
        assert toggle_off.status_code == 200, toggle_off.text
        pro_off = client.get("/api/v1/chat/proactive", headers=headers).json()
        assert pro_off["enabled"] is False
        assert pro_off["insights"] == []

        # Copilot multi-step plan + proposal approval/rejection gate (no silent mutation on reject)
        chat_res = client.post(
            "/api/v1/chat",
            headers=headers,
            json={"analysis_id": analysis_id, "message": "What gaps remain for my backend plan and portfolio?"},
        )
        assert chat_res.status_code == 200, chat_res.text
        chat_json = chat_res.json()
        assert len(chat_json.get("multi_step_plan") or []) >= 2

        prop_rej = client.post(
            "/api/v1/chat/actions",
            headers=headers,
            json={
                "action_type": "create_market_subscription",
                "title": "Watch Platform Engineer Roles",
                "rationale": "Candidate requested alert",
                "payload": {"role_keyword": "Platform", "min_demand": 1},
            },
        )
        assert prop_rej.status_code == 201, prop_rej.text
        rej_id = prop_rej.json()["id"]
        assert client.post(f"/api/v1/chat/actions/{rej_id}/reject", headers=headers).json()["status"] == "rejected"
        subs_after_reject = client.get("/api/v1/market/subscriptions", headers=headers).json()["subscriptions"]
        assert subs_after_reject == []

        prop_app = client.post(
            "/api/v1/chat/actions",
            headers=headers,
            json={
                "action_type": "create_market_subscription",
                "title": "Watch Backend Engineer Roles",
                "rationale": "Candidate approved market alert setup",
                "payload": {"role_keyword": "Backend", "min_demand": 1},
            },
        )
        assert prop_app.status_code == 201
        app_id = prop_app.json()["id"]
        approved = client.post(f"/api/v1/chat/actions/{app_id}/approve", headers=headers).json()
        assert approved["status"] == "approved"
        assert approved["result_record_id"] is not None
        subs_after_approve = client.get("/api/v1/market/subscriptions", headers=headers).json()["subscriptions"]
        assert len(subs_after_approve) == 1
        assert subs_after_approve[0]["id"] == approved["result_record_id"]


def test_outcome_learning_integrations_feedback_and_analytics():
    with TestClient(app) as client:
        cand = _reg(client, "integcand")
        admin = _reg(client, "integadmin", role="admin")
        ch = {"Authorization": cand["Authorization"]}
        ah = {"Authorization": admin["Authorization"]}

        # Task K: Consent-gated outcome learning strictly enforces n >= 30 and excludes synthetic rows
        syn_out = client.post(
            "/api/v1/outcomes",
            headers=ch,
            json={
                "target_role": "Backend Engineer",
                "company": "DemoCorp",
                "status": "interview",
                "consent_research": True,
            },
        )
        assert syn_out.status_code in (200, 201), syn_out.text
        syn_id = syn_out.json()["id"]
        with sync_engine.begin() as conn:
            conn.execute(text("SELECT set_config('app.current_tenant', :tid, true)"), {"tid": cand["tenant_id"]})
            conn.execute(text("UPDATE outcomes SET is_synthetic = true WHERE id = :oid"), {"oid": syn_id})

        cohorts_cand = client.get("/api/v1/outcomes/learning/cohorts", headers=ch)
        assert cohorts_cand.status_code == 200, cohorts_cand.text
        c_json = cohorts_cand.json()
        assert c_json["status"] == "insufficient_sample_size"
        assert c_json["insufficient_data"] is True
        assert c_json["minimum_required_candidates"] == 30
        assert c_json["current_unique_candidates"] == 0  # synthetic strictly excluded
        assert c_json["role_cohorts"] == []
        assert "non-causal" in c_json["disclaimer"].lower()
        assert "hiring-probability predictor" in c_json["disclaimer"].lower()

        cohorts_adm = client.get("/api/v1/admin/outcomes/learning", headers=ah)
        assert cohorts_adm.status_code == 200
        assert cohorts_adm.json()["status"] == "insufficient_sample_size"

        # Task L: Open Integration Catalog, Encrypted PAT vault + revoke, user_imported bundle + export, signed webhooks + replay check
        cat = client.get("/api/v1/integrations/catalog", headers=ch)
        assert cat.status_code == 200
        providers = {i["provider"] for i in cat.json()["integrations"]}
        assert {"github_public_api", "remotive_public_jobs", "user_json_csv_bundle", "signed_webhooks"}.issubset(providers)

        tok = client.post(
            "/api/v1/integrations/tokens",
            headers=ch,
            json={"provider": "github_public_api", "label": "My GitHub PAT", "token": "ghp_secretToken1234567890"},
        )
        assert tok.status_code == 201, tok.text
        tok_id = tok.json()["id"]
        assert "ghp_secretToken" not in tok.json().get("masked_preview", "")

        toks = client.get("/api/v1/integrations/tokens", headers=ch).json()["tokens"]
        assert len(toks) == 1
        assert "ghp_secretToken" not in json.dumps(toks)

        rev = client.post(f"/api/v1/integrations/tokens/{tok_id}/revoke", headers=ch)
        assert rev.status_code == 200
        assert rev.json()["is_revoked"] is True

        imp = client.post(
            "/api/v1/integrations/import",
            headers=ch,
            json={
                "skills": [{"skill_name": "Terraform", "proficiency": 75}],
                "portfolio": [{"title": "Infra Template", "url": "https://github.com/demo/infra", "summary": "IaC modules"}],
            },
        )
        assert imp.status_code == 200, imp.text
        assert imp.json()["data_provenance"] == "user_imported"
        assert imp.json()["imported_skills"] == 1
        assert imp.json()["imported_portfolio"] == 1

        exp = client.get("/api/v1/integrations/export", headers=ch)
        assert exp.status_code == 200
        exp_json = exp.json()
        assert exp_json["export_version"] == "skillora-export-2.0"
        assert exp_json["secrets_excluded"] is True
        assert exp_json["passport"]["passport_version"] == "2.0.0"
        assert any(s["skill_name"] == "Terraform" for s in exp_json["passport"]["confirmed_skills"])
        # Unconfirmed imported portfolio artifacts stay excluded from passport until candidate confirmation
        assert exp_json["passport"]["portfolio_evidence"] == []

        wh = client.post(
            "/api/v1/integrations/webhooks",
            headers=ch,
            json={"url": "https://hooks.example.com/skillora", "events": ["passport.exported"]},
        )
        assert wh.status_code == 201, wh.text
        wh_id = wh.json()["id"]
        secret_v1 = wh.json()["signing_secret"]

        disp = client.post(
            f"/api/v1/integrations/webhooks/{wh_id}/dispatch",
            headers=ch,
            json={"event_type": "passport.exported", "payload": {"ok": True}, "deliver_http": False},
        )
        assert disp.status_code == 200, disp.text
        disp_json = disp.json()
        raw_bytes = json.dumps(disp_json["payload_json"], sort_keys=True, separators=(",", ":")).encode("utf-8")
        assert verify_webhook_signature(secret_v1, raw_bytes, disp_json["signature_header"]) is True
        # Replay protection rejects signatures older than tolerance window
        assert verify_webhook_signature(secret_v1, raw_bytes, disp_json["signature_header"], now_ts=int(time.time()) + 3600) is False

        rot = client.post(f"/api/v1/integrations/webhooks/{wh_id}/rotate-secret", headers=ch).json()
        assert rot["secret_version"] == 2
        assert rot["signing_secret"] != secret_v1
        assert verify_webhook_signature(rot["signing_secret"], raw_bytes, disp_json["signature_header"]) is False

        # Task M: Feedback expanded target types + Admin-only triage + Separated Analytics
        fb = client.post(
            "/api/v1/feedback",
            headers=ch,
            json={"target_type": "pathway", "target_id": "pw-1", "rating": 4, "category": "helpful", "comment": "Useful transitions"},
        )
        assert fb.status_code == 201, fb.text
        fb_id = fb.json()["id"]

        # Candidate cannot triage feedback
        forbid = client.patch(
            f"/api/v1/feedback/{fb_id}/review",
            headers=ch,
            json={"review_status": "triaged"},
        )
        assert forbid.status_code == 403

        # Promote admin into same tenant to review feedback within tenant RLS scope
        with sync_engine.begin() as conn:
            conn.execute(text("SELECT set_config('app.current_tenant', :tid, true)"), {"tid": admin["tenant_id"]})
            fb_adm = client.post(
                "/api/v1/feedback",
                headers=ah,
                json={"target_type": "portfolio", "target_id": "art-1", "rating": 2, "category": "inaccurate", "comment": "Repo tag off"},
            )
            assert fb_adm.status_code == 201
            adm_fb_id = fb_adm.json()["id"]

        triaged = client.patch(
            f"/api/v1/feedback/{adm_fb_id}/review",
            headers=ah,
            json={
                "review_status": "accepted_backlog",
                "severity": "high",
                "priority_score": 88.5,
                "bug_reference": "SKILL-604",
                "resolution_note": "Queued for taxonomy reviewer verification",
            },
        )
        assert triaged.status_code == 200, triaged.text
        assert triaged.json()["review_status"] == "accepted_backlog"
        assert triaged.json()["bug_reference"] == "SKILL-604"

        backlog = client.get("/api/v1/admin/feedback/backlog", headers=ah)
        assert backlog.status_code == 200, backlog.text
        assert backlog.json()["counts_by_status"].get("accepted_backlog", 0) >= 1

        # Separated product usage analytics: PII keys are stripped
        ana = client.post(
            "/api/v1/analytics/events",
            headers=ah,
            json={
                "feature": "portfolio",
                "action": "opened_panel",
                "metadata": {"source": "nav", "email": "leak@example.com", "resume_text": "SECRET"},
            },
        )
        assert ana.status_code == 201, ana.text
        assert "email" not in ana.json()["metadata"]
        assert "resume_text" not in ana.json()["metadata"]
        assert ana.json()["metadata"].get("source") == "nav"

        usage = client.get("/api/v1/admin/analytics/usage", headers=ah)
        assert usage.status_code == 200, usage.text
        assert usage.json()["total_events"] >= 1
        assert "email" not in usage.text.lower()
