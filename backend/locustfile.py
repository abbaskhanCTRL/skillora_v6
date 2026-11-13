"""
Skillora Load Test Suite (Locustfile)
Simulates candidate workflows:
1. Health check
2. User authentication
3. Resume upload / parsing
4. Triggering 10-Agent Analysis Run
5. Fetching report & What-If simulation
"""
from locust import HttpUser, task, between
import json

class SkilloraCandidateUser(HttpUser):
    wait_time = between(1, 3)

    def on_start(self):
        # Health check on start
        self.client.get("/health/live")
        self.auth_token = None

        # Authenticate
        resp = self.client.post("/api/v1/auth/login", json={
            "email": "candidate@skillora.local",
            "password": "Password123!"
        })
        if resp.status_code == 200:
            data = resp.json().get("data", {})
            self.auth_token = data.get("access_token")

    @task(3)
    def check_health(self):
        self.client.get("/health/ready")

    @task(2)
    def trigger_agent_run(self):
        headers = {"Authorization": f"Bearer {self.auth_token}"} if self.auth_token else {}
        self.client.post("/api/v1/agents/run", headers=headers, json={
            "resume_id": "res_demo_101",
            "job_id": "job_demo_202"
        })

    @task(1)
    def test_simulation(self):
        headers = {"Authorization": f"Bearer {self.auth_token}"} if self.auth_token else {}
        self.client.post("/api/v1/analyses/analysis_demo_1/simulate", headers=headers, json={
            "overrides": [{"skill_name": "Docker", "proficiency": 95}]
        })

