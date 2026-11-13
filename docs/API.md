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

### List & Hybrid-Rank Jobs (`GET /api/v1/jobs`)
Query parameters: `q`, `location`, `country`, `employment_type`, `remote` (`bool`), `is_active` (default `true`), `provenance`, `limit` (`1..100`, default `60`). Combines PostgreSQL filtering with Reciprocal Rank Fusion (`k=60`) and computes `skill_match_pct` separately from `retrieval_score`.

### Market Snapshot & Series (`GET /api/v1/market`, `GET /api/v1/market/snapshot`)
- `GET /api/v1/market?format=snapshot&skill=<name>&role=<title>` returns real DB-aggregated job demand counts, salary bands, and chronological Holt forecast outputs (explicit `unavailable` when `< 4` historical observations exist).

---

## 4. Multi-Agent Pipeline Execution

### Trigger 10-Agent Pipeline
`POST /api/v1/agents/run` persists an `AgentRun` row (`status="pending"`), schedules asynchronous background execution across the canonical 10-agent orchestrator (`ResumeAgent` through `ValidationAgent`), and persists `Analysis`, `SkillGap`, and `RoadmapItem` records on completion.

### Poll Agent Run Status (`GET /api/v1/agents/status/{run_id}`)
Owner-verified against `AgentRun` and `Analysis`. Returns honest `pending` / `running` / `completed` / `partial` / `failed` overall state, `analysis_id`, `warnings`, and per-agent state from persisted `AgentRun` & `AgentRunEvent` rows.

### Issue Single-Use WebSocket Ticket (`POST /api/v1/agents/{run_id}/ws-ticket`)
Owner-verified endpoint returning a short-lived (`30s` TTL), single-use `ws_ticket` bound to `run_id`.

### WebSocket Real-Time Stream & Event Replay
Connect via WebSocket client: `ws://127.0.0.1:8000/ws/agents/{run_id}?ticket=<WS_TICKET>`

---

## 5. What-If Simulation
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

---

## 6. PDF Executive Reports
```bash
curl -X GET http://127.0.0.1:8000/api/v1/reports/analysis-001/pdf \
  -H "Authorization: Bearer <TOKEN>" \
  --output skillora_intelligence_report.pdf
```

---

## 7. Phase 3 Candidate Intelligence Endpoints
- **Candidate Profile & Preferences:** `GET / PUT / PATCH /api/v1/profile`, `GET /api/v1/profile/history`, `GET / PATCH /api/v1/settings/preferences`
- **Structured JD Analysis & Compare:** `POST /api/v1/jobs/manual`, `PATCH /api/v1/jobs/{job_id}/requirements`, `POST /api/v1/jobs/compare`
- **Career Transitions & Scenarios:** `GET /api/v1/recommendations/transitions`, `GET /api/v1/analyses/list`, `GET / POST /api/v1/analyses/{analysis_id}/scenarios`
- **DAG Adaptive Roadmaps:** `GET /api/v1/roadmaps`, `POST /api/v1/roadmaps/generate`, `PATCH /api/v1/roadmaps/items/{item_id}`
- **Project Recommendations & Validation Studio:** `GET /api/v1/projects`, `GET /api/v1/projects/recommendations`, `POST /api/v1/projects/{project_id}/save`, `GET / POST /api/v1/skills/{skill_id}/assessment`
- **Portable Skill Passport:** `GET /api/v1/passport`, `POST /api/v1/passport/export`, `GET /api/v1/passport/pdf`
- **Grounded Career Copilot & Tailored Resumes:** `POST /api/v1/chat`, `GET /api/v1/chat/history`, `POST /api/v1/resumes/tailor`

---

## 8. Phase 4 Governance, Privacy, Outcomes, Notifications, Recruiter & Admin Endpoints
- **Account Lifecycle:** `POST /api/v1/auth/change-password`, `DELETE /api/v1/auth/me`
- **Notifications:** `GET /api/v1/notifications`, `GET /api/v1/notifications/unread-count`, `PATCH /api/v1/notifications/{id}/read`, `POST /api/v1/notifications/mark-all-read`
- **Application Outcomes:** `POST /api/v1/outcomes`, `GET /api/v1/outcomes`, `PATCH /api/v1/outcomes/{id}`, `POST /api/v1/outcomes/{id}/milestones`, `DELETE /api/v1/outcomes/{id}`, `GET /api/v1/outcomes/reminders/due`, `POST /api/v1/outcomes/consent`
- **Privacy Consents & Export:** `GET / PUT /api/v1/settings/consents`, `GET /api/v1/settings/export`
- **Candidate Consent Sharing & Recruiter Workspace:** `POST /api/v1/shares`, `GET /api/v1/shares`, `POST /api/v1/shares/{id}/revoke`, `GET /api/v1/recruiter/candidates`, `GET /api/v1/recruiter/jobs`, `POST /api/v1/recruiter/compare`, `POST /api/v1/recruiter/notes`
- **Admin Governance:** `GET /api/v1/admin/metrics`, `GET /api/v1/admin/health/ready`, `GET /api/v1/admin/agents/runs`, `GET /api/v1/admin/audit`, `GET /api/v1/admin/users`, `GET /api/v1/admin/tenants`, `GET /api/v1/admin/outcomes/analytics`

---

## 9. Phase 6 Advanced Intelligence & Ecosystem Endpoints

### Candidate Evidence Graph & Decay (`/api/v1/evidence`)
- `GET /api/v1/evidence/graph`: Returns full candidate evidence graph (nodes, edges, overall freshness index, stale counts).
- `GET /api/v1/evidence/conflicts`: Returns detected evidence conflicts across skill claims.
- `POST /api/v1/evidence/resolve`: Records human-in-the-loop conflict resolution decision.
- `GET /api/v1/evidence/analytics`: Returns longitudinal skill progression, velocity, and freshness metrics.
- `GET /api/v1/evidence/timeline/{skill}`: Returns historical evidence points and decay trajectory for a specific skill.

### Multi-Horizon Strategy & Scenario Optimizer (`/api/v1/strategy`)
- `POST /api/v1/strategy/plans`: Generates a personalized 3-horizon strategy plan (immediate 0-3mo, tactical 3-12mo, aspirational 1-3yr).
- `GET /api/v1/strategy/transition-graph`: Returns graph topology of career pathways with PageRank centrality.
- `POST /api/v1/strategy/optimize-scenario`: Solves greedy Knapsack optimization to identify optimal skill acquisition under effort budget.

### Open Educational Resources & Market Observatory (`/api/v1/resources`)
- `GET /api/v1/resources/catalog`: Returns curated open-access learning platforms and course links.
- `POST /api/v1/resources/progress`: Updates candidate learning progress on an enrolled resource.
- `POST /api/v1/resources/alerts/subscribe`: Subscribes candidate to market demand trend shifts for specific skills.
- `GET /api/v1/resources/alerts/history`: Returns candidate's triggered market alert events.

### Portfolio & Verifiable Skill Passport v2 (`/api/v1/portfolio`)
- `POST /api/v1/portfolio/submit`: Ingests and extracts skills from GitHub repositories or project documentation.
- `POST /api/v1/portfolio/confirm`: Confirms extracted portfolio skills into candidate evidence graph.
- `GET /api/v1/portfolio/artifacts`: Returns all persisted portfolio artifacts for the candidate.
- `GET /api/v1/portfolio/passport/v2`: Exports verifiable passport with SHA-256 payload hash and HMAC-SHA256 signature.
- `POST /api/v1/portfolio/passport/verify`: Re-computes and verifies HMAC signature, rejecting tampered payloads.

### Ecosystem Integrations & Signed Webhooks (`/api/v1/integrations`)
- `GET /api/v1/integrations/adapters`: Returns available zero-cost ecosystem integration adapters.
- `POST /api/v1/integrations/tokens`: Stores encrypted integration credentials in the database secret vault.
- `POST /api/v1/integrations/webhooks/deliver`: Dispatches signed outbound webhook with `X-Skillora-Signature` and `X-Skillora-Timestamp`.
- `GET /api/v1/integrations/webhooks/logs`: Returns historical webhook delivery logs with status and retry counters.

### Proactive Copilot, Analytics & Continuous Learning (`/api/v1/analytics`)
- `GET /api/v1/analytics/copilot/proposals`: Returns pending proactive action proposals generated for the candidate.
- `POST /api/v1/analytics/copilot/proposals/{proposal_id}/confirm`: User confirms or rejects a proposed mutation.
- `GET /api/v1/analytics/agents/collaboration`: Returns directed multi-agent execution collaboration graph and latencies.
- `GET /api/v1/analytics/outcomes/learning`: Aggregated transition success probabilities (strictly gated by $k \ge 30$).
- `POST /api/v1/analytics/feedback`: Submits user corrections on extraction, gaps, or recommendations.
- `GET /api/v1/analytics/metrics`: Privacy-preserving platform telemetry.

---

## 10. Phase 7 Institutional Career Intelligence & Workforce Analytics Endpoints (`/api/v1/institutions`)

### Organization & Membership Management
- `POST /api/v1/institutions/create`: Creates a new institutional organization (tenant-scoped).
- `GET /api/v1/institutions/my-organizations`: Lists organizations the authenticated user belongs to.
- `GET /api/v1/institutions/{org_id}`: Retrieves organization profile details.
- `GET /api/v1/institutions/{org_id}/members`: Lists organization staff roster and RBAC roles.
- `POST /api/v1/institutions/{org_id}/members/invite`: Invites an institutional member (`org_owner`, `inst_admin`, `career_advisor`, `faculty`, `inst_analyst`, `placement_officer`).
- `DELETE /api/v1/institutions/{org_id}/members/{membership_id}`: Removes an institutional member.

### Academic Hierarchy & Bulk CSV Student Onboarding
- `GET /api/v1/institutions/{org_id}/departments`: Lists academic departments.
- `POST /api/v1/institutions/{org_id}/departments`: Creates a new academic department.
- `GET /api/v1/institutions/{org_id}/programs`: Lists degree programs (supports `?department_id=`).
- `POST /api/v1/institutions/{org_id}/programs`: Creates an academic program.
- `GET /api/v1/institutions/{org_id}/cohorts`: Lists student cohorts (supports `?program_id=`).
- `POST /api/v1/institutions/{org_id}/cohorts`: Creates a new academic cohort.
- `GET /api/v1/institutions/{org_id}/cohorts/{cohort_id}/students`: Lists enrolled students in a cohort.
- `POST /api/v1/institutions/{org_id}/cohorts/{cohort_id}/students`: Enrolls an individual student.
- `POST /api/v1/institutions/{org_id}/import/students-csv`: Bulk onboard students via RFC-4180 CSV (`email,student_identifier,full_name`).

### Candidate Consent & Scoped Sharing
- `POST /api/v1/institutions/shares`: Candidate grants scoped consent to an institution (`share_scopes`, `expires_in_days`).
- `GET /api/v1/institutions/shares/my`: Candidate lists all active institutional data shares.
- `POST /api/v1/institutions/shares/{share_id}/revoke`: Candidate instantly revokes institutional access.
- `GET /api/v1/institutions/{org_id}/shares/received`: Institutional staff views granted candidate shares.

### Course Catalog & Human-in-the-Loop Syllabus AI Extraction
- `GET /api/v1/institutions/{org_id}/courses`: Lists courses (supports `?program_id=`).
- `POST /api/v1/institutions/{org_id}/programs/{program_id}/courses`: Creates an academic course.
- `POST /api/v1/institutions/{org_id}/courses/{course_id}/extract-skills`: AI extracts canonical skills, evidence snippets, and confidence from syllabus text into `pending_review`.
- `GET /api/v1/institutions/{org_id}/courses/{course_id}/mappings`: Lists syllabus skill mappings (supports `?status_filter=`).
- `POST /api/v1/institutions/{org_id}/courses/{course_id}/mappings/{mapping_id}/review`: Faculty/Admin marks mapping `approved` or `rejected`.
- `GET /api/v1/institutions/{org_id}/programs/{program_id}/coverage`: Calculates explainable canonical taxonomy coverage percentage.
- `POST /api/v1/institutions/{org_id}/import/courses-csv`: Bulk course import via CSV.

### Curriculum-to-Market Gap Analyzer
- `POST /api/v1/institutions/{org_id}/programs/{program_id}/market-gap`: Benchmarks approved curriculum against live database job postings. Returns `critical_gaps`, `important_gaps`, `foundational_prerequisites`, `curriculum_surplus`, and actionable institutional recommendations.

### Privacy-Preserving Cohort Skill Intelligence & Heatmap
- `GET /api/v1/institutions/{org_id}/cohorts/{cohort_id}/skills/aggregate`: Aggregates cohort competencies with Small-Cell Suppression ($< 5$ students suppressed).
- `GET /api/v1/institutions/{org_id}/cohorts/heatmap`: Cross-cohort competency distribution matrix with small-cell privacy masking.

### Career Advisor Workspace & Encrypted Guidance Notes
- `GET /api/v1/institutions/{org_id}/advisor/students`: Lists candidates who have granted active consent to the organization.
- `GET /api/v1/institutions/{org_id}/advisor/students/{student_id}/profile`: Returns student profile scoped strictly to granted consent categories; unconsented fields return `null`.
- `GET /api/v1/institutions/{org_id}/advisor/students/{student_id}/notes`: Transparently decrypts and lists advisor guidance notes.
- `POST /api/v1/institutions/{org_id}/advisor/students/{student_id}/notes`: Persists confidential advisor guidance encrypted with AES-256 (`PgpEncryptedText`).

### Institutional Roadmap Templates
- `GET /api/v1/institutions/{org_id}/roadmaps/templates`: Lists institutional roadmap templates.
- `POST /api/v1/institutions/{org_id}/roadmaps/templates`: Creates a faculty-designed learning roadmap template.
- `POST /api/v1/institutions/{org_id}/roadmaps/templates/{template_id}/adopt`: Candidate personalizes template against their verified profile gaps without overwriting existing personal roadmaps.

### Placement & Outcome Intelligence ($n \ge 30$)
- `GET /api/v1/institutions/{org_id}/outcomes/analytics`: Descriptive placement, interview, and offer rates. Strictly protected by $n \ge 30$ cohort gate (`SAMPLE_SIZE_BELOW_THRESHOLD` when $n < 30$).

### Institutional Reports & Exports
- `GET /api/v1/institutions/{org_id}/reports/{report_type}`: Generates report bundle (`curriculum_gap`, `skill_coverage`, `cohort_analysis`, `placement_outcomes`). Format parameter `?format=json` returns structured JSON; `?format=csv` downloads RFC-4180 CSV export.
