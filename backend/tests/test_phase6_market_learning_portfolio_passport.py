"""Phase 6 Stage 3 tests: Market Observatory (Task D), Learning Ecosystem (Task F), Portfolio (Task G), Passport v2 (Task H)."""
import copy
import uuid
from fastapi.testclient import TestClient
from sqlalchemy import text
from app.core.database import sync_engine
from app.main import app


def _reg(client: TestClient, prefix: str, role: str = "candidate"):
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
    return {"Authorization": f"Bearer {token}", "email": email, "user_id": user_obj["id"]}


def test_market_observatory_compare_import_and_real_alerts():
    with TestClient(app) as client:
        cand = _reg(client, "mkt")
        cand2 = _reg(client, "mkt2")
        h1 = {"Authorization": cand["Authorization"]}
        h2 = {"Authorization": cand2["Authorization"]}

        # Empty observatory check or populated observatory check: must always include honest metadata & disclaimer
        obs = client.get("/api/v1/market/observatory", headers=h1)
        assert obs.status_code == 200, obs.text
        obs_json = obs.json()
        assert "adapters" in obs_json and len(obs_json["adapters"]) >= 4
        assert "disclaimer" in obs_json

        # Role comparison requires >= 2 roles
        bad_cmp = client.get("/api/v1/market/compare?roles=Engineer", headers=h1)
        assert bad_cmp.status_code == 422
        cmp_ok = client.get("/api/v1/market/compare?roles=Backend Engineer,Data Engineer", headers=h1)
        assert cmp_ok.status_code == 200
        assert len(cmp_ok.json()["comparisons"]) == 2

        # Subscribe to a role watch before new matching job exists -> check produces 0 alerts
        sub = client.post(
            "/api/v1/market/subscriptions",
            headers=h1,
            json={"watch_type": "role", "watch_value": "Platform Quantum Architect"},
        )
        assert sub.status_code == 201, sub.text
        chk0 = client.post("/api/v1/market/subscriptions/check", headers=h1)
        assert chk0.status_code == 200
        assert chk0.json()["new_alerts"] == []

        # Import tenant-scoped job record matching the watch
        imp = client.post(
            "/api/v1/market/import",
            headers=h1,
            json={
                "records": [
                    {
                        "title": "Platform Quantum Architect",
                        "company": "Observatory Labs",
                        "location": "Remote",
                        "country": "DE",
                        "employment_type": "full_time",
                        "description": "Design distributed microservices in Python, FastAPI, PostgreSQL and Docker clusters.",
                    }
                ]
            },
        )
        assert imp.status_code == 201, imp.text
        assert imp.json()["inserted"] == 1
        assert imp.json()["data_provenance"] == "user_imported"

        # Now subscription check finds real new matching job
        chk1 = client.post("/api/v1/market/subscriptions/check", headers=h1)
        assert chk1.status_code == 200
        assert len(chk1.json()["new_alerts"]) == 1

        # Tenant isolation: user 2 sees 0 alerts/subscriptions from user 1
        s2 = client.get("/api/v1/market/subscriptions", headers=h2).json()
        assert s2["subscriptions"] == []
        assert s2["alerts"] == []


def test_learning_ecosystem_portfolio_and_passport_v2():
    with TestClient(app) as client:
        cand = _reg(client, "eco")
        rec = _reg(client, "rec", role="recruiter")
        other = _reg(client, "other")
        h1 = {"Authorization": cand["Authorization"]}
        h_rec = {"Authorization": rec["Authorization"]}
        h_other = {"Authorization": other["Authorization"]}

        # Task F: Curated verified resources + tenant user link + user_reported completion
        res_list = client.get("/api/v1/resources?skill=Python", headers=h1)
        assert res_list.status_code == 200, res_list.text
        curated = res_list.json()["resources"]
        assert len(curated) >= 1
        assert curated[0]["pricing_status"] in ("free_verified", "open_source")

        u_add = client.post(
            "/api/v1/resources/user",
            headers=h1,
            json={
                "title": "Internal Systems Study Guide",
                "provider": "Candidate Notes",
                "subject": "FastAPI",
                "url": "https://fastapi.tiangolo.com/",
                "canonical_skills": ["fastapi", "python"],
                "difficulty": "intermediate",
            },
        )
        assert u_add.status_code == 201, u_add.text
        u_res_id = u_add.json()["id"]
        assert u_add.json()["is_user_supplied"] is True

        # User 2 must NOT see User 1's tenant-scoped custom resource
        other_list = client.get("/api/v1/resources", headers=h_other).json()["resources"]
        assert all(r["id"] != u_res_id for r in other_list)

        prog = client.post(
            f"/api/v1/resources/{curated[0]['id']}/progress",
            headers=h1,
            json={"status": "completed", "notes": "Finished chapters 1-8"},
        )
        assert prog.status_code == 200, prog.text
        assert prog.json()["completion_source"] == "user_reported"

        # Task G: Portfolio artifact (submitted metadata -> inferred_portfolio -> explicit confirm + opt-in share)
        p_add = client.post(
            "/api/v1/portfolio",
            headers=h1,
            json={
                "source_type": "github_repo",
                "title": "Distributed Analytics Engine",
                "url": "https://github.com/octocat/Hello-World",
                "documentation_text": "Built REST APIs using Python, FastAPI, PostgreSQL, and Docker.",
                "fetch_github": False,
            },
        )
        assert p_add.status_code == 201, p_add.text
        p_json = p_add.json()
        art_id = p_json["id"]
        assert p_json["user_confirmed_contribution"] is False
        assert p_json["shared_with_recruiters"] is False
        assert len(p_json["inferred_skills"]) >= 1
        assert p_json["inferred_skills"][0]["evidence_origin"] == "inferred_portfolio"

        # Second unconfirmed private artifact to confirm it is NEVER leaked to recruiters
        p_priv = client.post(
            "/api/v1/portfolio",
            headers=h1,
            json={
                "source_type": "project_doc",
                "title": "Private Sandbox Draft",
                "documentation_text": "Experimental Redis prototype",
                "fetch_github": False,
            },
        ).json()

        # Before confirmation, passport portfolio_evidence is empty
        pass_before = client.get("/api/v1/passport", headers=h1).json()
        assert pass_before["passport_version"] == "2.0.0"
        assert pass_before["portfolio_evidence"] == []

        # Explicitly confirm role & verified skills + enable opt-in recruiter sharing
        p_conf = client.post(
            f"/api/v1/portfolio/{art_id}/confirm",
            headers=h1,
            json={
                "contribution_role": "Lead Backend Author",
                "confirmed_skills": ["Python", "FastAPI"],
                "shared_with_recruiters": True,
            },
        )
        assert p_conf.status_code == 200, p_conf.text
        assert p_conf.json()["user_confirmed_contribution"] is True
        assert p_conf.json()["shared_with_recruiters"] is True

        # Consent-based Recruiter Share sees confirmed shared artifact, NOT unshared draft
        sh_rec = client.post(
            "/api/v1/shares",
            headers=h1,
            json={"recruiter_email": rec["email"], "shared_resources": ["passport", "portfolio"]},
        )
        assert sh_rec.status_code in (200, 201), sh_rec.text
        share_id = sh_rec.json()["id"]
        rec_view = client.get(f"/api/v1/recruiter/candidates/{share_id}", headers=h_rec)
        assert rec_view.status_code == 200, rec_view.text
        rec_ports = rec_view.json()["confirmed_portfolio"]
        assert [x["id"] for x in rec_ports] == [art_id]
        assert all(x["id"] != p_priv["id"] for x in rec_ports)

        # Task H: Verifiable Skill Passport v2 + HMAC tamper check + revocable share link
        passport = client.get("/api/v1/passport", headers=h1).json()
        assert passport["passport_version"] == "2.0.0"
        assert passport["raw_resume_excluded"] is True
        assert len(passport["portfolio_evidence"]) == 1
        assert passport["integrity"]["algorithm"] == "HMAC-SHA256"

        v_ok = client.post("/api/v1/passport/verify", json=passport)
        assert v_ok.status_code == 200
        assert v_ok.json()["valid"] is True

        tampered = copy.deepcopy(passport)
        tampered["confirmed_skills"] = [{"skill_name": "Fabricated Skill"}]
        v_bad = client.post("/api/v1/passport/verify", json=tampered)
        assert v_bad.status_code == 200
        assert v_bad.json()["valid"] is False

        sh_link = client.post(
            "/api/v1/passport/shares",
            headers=h1,
            json={"label": "Hiring Team Review", "sections": ["identity", "portfolio_evidence"], "expires_in_days": 7},
        )
        assert sh_link.status_code == 201, sh_link.text
        raw_tok = sh_link.json()["share_token"]
        link_id = sh_link.json()["id"]

        shared_doc = client.get(f"/api/v1/passport/shared/{raw_tok}")
        assert shared_doc.status_code == 200, shared_doc.text
        assert shared_doc.json()["raw_resume_excluded"] is True
        assert len(shared_doc.json()["portfolio_evidence"]) == 1

        rev = client.post(f"/api/v1/passport/shares/{link_id}/revoke", headers=h1)
        assert rev.status_code == 200
        shared_after = client.get(f"/api/v1/passport/shared/{raw_tok}")
        assert shared_after.status_code == 403
