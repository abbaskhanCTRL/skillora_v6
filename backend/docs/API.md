# Skillora REST API & WebSocket Reference (V1)
**Base URL:** `http://127.0.0.1:8000/api/v1`  
**WebSocket URL:** `ws://127.0.0.1:8000/ws/agents/{run_id}`  
**Standard Response Envelope:** `{ "data": Any, "meta": Any, "error": Any, "request_id": str }`

---

## 1. Authentication

### User Login
```bash
curl -X POST http://127.0.0.1:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "candidate@skillora.local", "password": "Password123!"}'
```
**Response (200 OK):**
```json
{
  "data": {
    "access_token": "eyJhbGciOi...",
    "token_type": "bearer",
    "expires_in": 3600,
    "user_id": "u-101",
    "tenant_id": "t-001"
  },
  "error": null,
  "request_id": "req-auth-1"
}
```

---

## 2. Resumes

### Upload Resume
```bash
curl -X POST http://127.0.0.1:8000/api/v1/resumes/upload \
  -H "Authorization: Bearer <TOKEN>" \
  -F "file=@sample_resume.pdf"
```

### Review Extracted Skill
```bash
curl -X PATCH http://127.0.0.1:8000/api/v1/resumes/res-101/skills/skill-001/review \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"status": "confirmed", "self_proficiency": 85.0}'
```

---

## 3. Job Requirements & Pasting

### Paste Job Description (Private to Tenant)
```bash
curl -X POST http://127.0.0.1:8000/api/v1/jobs/paste \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Senior AI Backend Engineer",
    "description": "Looking for FastAPI, PyTorch, Docker, PostgreSQL expertise.",
    "years_required": 4.0
  }'
```

---

## 4. Multi-Agent Pipeline Execution

### Trigger 10-Agent Pipeline
```bash
curl -X POST http://127.0.0.1:8000/api/v1/agents/run \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"resume_id": "res-101", "job_id": "job-202"}'
```
**Response (202 Accepted):**
```json
{
  "data": {
    "run_id": "run-789",
    "status": "pending",
    "ws_url": "ws://127.0.0.1:8000/ws/agents/run-789"
  },
  "error": null
}
```

### WebSocket Real-Time Stream & Event Replay
Connect via WebSocket client: `ws://127.0.0.1:8000/ws/agents/run-789`  
**Emitted Frame:**
```json
{
  "sequence_number": 1,
  "agent": "ResumeAgent",
  "status": "complete",
  "progress_pct": 10.0,
  "duration_ms": 14.2
}
```

---

## 5. What-If Simulation

### Simulate Skill Upgrades In-Memory
```bash
curl -X POST http://127.0.0.1:8000/api/v1/analyses/analysis-001/simulate \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{
    "overrides": [
      {"skill_name": "Docker", "proficiency": 90.0}
    ]
  }'
```
**Response:** Returns simulated score, delta $\Delta R$, dimension increments, with zero database mutations.

---

## 6. PDF Executive Reports
```bash
curl -X GET http://127.0.0.1:8000/api/v1/reports/analysis-001/pdf \
  -H "Authorization: Bearer <TOKEN>" \
  --output skillora_intelligence_report.pdf
```

