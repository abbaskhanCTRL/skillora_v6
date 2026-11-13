import sys
import asyncio
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
from pathlib import Path
BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_full_api_workflow():
    print("Testing Full API Workflow...")

    # 1. Healthcheck
    res = client.get("/health/ready")
    assert res.status_code == 200
    assert res.json()["status"] == "ready"
    print("1. Healthcheck: PASS")

    # 2. Register & Login
    reg_payload = {
        "email": "test_engineer@skillora.ai",
        "password": "ProductionPassword123!",
        "tenant_name": "Test Engineering Org"
    }
    res = client.post("/api/v1/auth/register", json=reg_payload)
    if res.status_code != 200:
        res = client.post("/api/v1/auth/login", json={"email": reg_payload["email"], "password": reg_payload["password"]})
    assert res.status_code == 200
    token_data = res.json()["data"]
    token = token_data["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    print("2. Auth Register & Login: PASS")

    # 3. Resume Upload
    resume_text = """
    ALEX MERCER
    Full Stack Cloud Architect
    
    EXPERIENCE:
    Senior Software Engineer at AlphaCloud (2020 - 2024)
    - Architected backend services with Python, FastAPI, and Docker.
    - Optimized relational databases with PostgreSQL and Redis caching.
    - Automated CI/CD deployments on AWS.
    
    SKILLS:
    Python, FastAPI, Docker, PostgreSQL, AWS, SQL, React, TypeScript, Git, Linux
    """
    res = client.post("/api/v1/resumes/upload", data={"raw_text": resume_text}, headers=headers)
    assert res.status_code == 200
    resume_data = res.json()["data"]
    resume_id = resume_data["id"]
    skills = resume_data["skills"]
    assert len(skills) > 0
    print(f"3. Resume Upload & Extraction ({len(skills)} skills found): PASS")

    # 4. Job Paste
    job_payload = {
        "title": "Lead Backend Python Engineer",
        "company": "NextGen Systems",
        "location": "Remote",
        "seniority": "Senior",
        "years_required": 3.0,
        "description": "We need a Senior Python Developer proficient in Python, FastAPI, Docker, and PostgreSQL. Familiarity with Kubernetes and AWS preferred."
    }
    res = client.post("/api/v1/jobs/paste", json=job_payload, headers=headers)
    assert res.status_code == 200
    job_data = res.json()["data"]
    job_id = job_data["id"]
    print(f"4. Job Ingestion ({len(job_data['requirements'])} requirements decomposed): PASS")

    # 5. Multi-Agent Analysis Execution
    res = client.post("/api/v1/analyses/run", json={"resume_id": resume_id, "job_id": job_id}, headers=headers)
    assert res.status_code == 200
    analysis_data = res.json()["data"]
    analysis_id = analysis_data["analysis_id"]
    r_score = analysis_data["readiness_raw"]
    assert r_score is not None
    assert 0 <= r_score <= 100
    print(f"5. 10 AI Agents Analysis Run (Score: {r_score}/100): PASS")

    # 6. Fetch Analysis Snapshot
    res = client.get(f"/api/v1/analyses/{analysis_id}", headers=headers)
    assert res.status_code == 200
    assert len(res.json()["data"]["gaps"]) > 0
    print("6. Analysis Snapshot Retrieval: PASS")

    # 7. What-If Simulation
    sim_payload = {
        "overrides": [
            {"skill_name": "Kubernetes", "proficiency": 90.0},
            {"skill_name": "AWS", "proficiency": 85.0}
        ]
    }
    res = client.post(f"/api/v1/analyses/{analysis_id}/simulate", json=sim_payload, headers=headers)
    assert res.status_code == 200
    sim_data = res.json()["data"]
    assert sim_data["hypothetical"] is True
    print(f"7. What-If Simulation (Current: {sim_data['current_readiness']}, Simulated: {sim_data['simulated_readiness']}, Delta: {sim_data['delta']}): PASS")

    # 8. Copilot Chat
    chat_payload = {
        "messages": [{"role": "user", "content": "What are my most critical skill gaps for this role?"}],
        "analysis_id": analysis_id
    }
    res = client.post("/api/v1/chat/", json=chat_payload, headers=headers)
    assert res.status_code == 200
    chat_resp = res.json()["data"]
    assert len(chat_resp["citations"]) > 0
    print(f"8. Grounded AI Copilot Chat ({len(chat_resp['citations'])} citations): PASS")

    # 9. PDF Report Generation
    res = client.get(f"/api/v1/reports/{analysis_id}/pdf", headers=headers)
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/pdf"
    print("9. ReportLab PDF Generation: PASS")

    # 10. Outcomes Flywheel
    outcome_payload = {
        "analysis_id": analysis_id,
        "target_role": "Lead Backend Python Engineer",
        "company": "NextGen Systems",
        "status": "interviewed",
        "predicted_readiness": r_score,
        "consent_research": True,
        "comment": "Completed preliminary technical screening."
    }
    res = client.post("/api/v1/outcomes/", json=outcome_payload, headers=headers)
    assert res.status_code in (200, 201)
    print("10. Outcome Logging: PASS")

    print("\nALL 10 API ROUTE ENDPOINTS VERIFIED AND PASSING SUCCESSFULLY!")

if __name__ == "__main__":
    test_full_api_workflow()

