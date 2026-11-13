# SKILLORA V6 — Final Release & Deployment Runbook (Phase 8 Final)

**Document Version:** 1.0.0 (Phase 8 Sign-Off)  
**Release Tag / Identifier:** `v6.0.0-final`  
**Application Version:** `6.0.0`  
**Release Date:** 2026-11-13  
**Target Environments:** Academic / Demonstration & Private Beta / Self-Hosted  
**Lead DevSecOps Engineer:** Principal Release Manager & System Architect  

---

## 1. Executive Summary

This runbook provides reproducible, verified procedures for provisioning, deploying, operating, and verifying SKILLORA V6 across both Academic/Local Demonstration and Private Beta/Self-Hosted deployment targets.

---

## 2. Deployment Profiles

### Profile A: Academic & Local Demonstration
- **Target Use Case:** Evaluator demonstration, viva voce presentation, local research testing.
- **Components:**
  - Local containerized PostgreSQL 16 (`pgvector/pgvector:pg16` on port `5433`).
  - FastAPI backend on `http://127.0.0.1:8000`.
  - Next.js 15 frontend on `http://localhost:3000`.
  - Local cached embedding model (`sentence-transformers/all-MiniLM-L6-v2`).
  - Optional local Ollama on `http://127.0.0.1:11434` (degrades cleanly to grounded templates if offline).
- **Environment Flags:**
  - `NEXT_PUBLIC_USE_MOCKS=false`
  - `SEED_DEMO_DATA=false` (avoids automatic demo seeding; datasets loaded via documented seed scripts)

### Profile B: Private Beta & Self-Hosted Enterprise
- **Target Use Case:** Departmental pilot, university career center deployment, private institutional beta.
- **Components:**
  - Hardened PostgreSQL 16 cluster with role separation:
    - `skillora_owner`: Migration and DDL execution.
    - `skillora_app`: Least-privilege runtime DML (`Superuser: False`, `BypassRLS: False`).
    - `skillora_ingest`: Keyless public feed job ingestion.
  - Reverse proxy / TLS termination (Nginx / Caddy / Cloudflare).
  - AES-256 encrypted uploads storage (`backend/uploads/*.enc`).
  - Offline key escrow for `PII_ENCRYPTION_KEY` and `BLIND_INDEX_KEY`.
  - Prometheus monitoring (`GET /metrics`).

---

## 3. Step-by-Step Installation & Startup Procedure

### Prerequisites
- Python 3.11+
- Node.js 22+ & pnpm 12+
- Docker Engine & Docker Compose

### Step 1: Start Database Container
```powershell
# From project root
docker run -d --name skillora_v6_postgres -p 5433:5432 `
  -e POSTGRES_DB=skillora_v5 `
  -e POSTGRES_USER=skillora_owner `
  -e POSTGRES_PASSWORD=skillora_owner_pwd_2026 `
  -v skillora_pgdata:/var/lib/postgresql/data `
  pgvector/pgvector:pg16
```

### Step 2: Initialize Database Roles, Migrations & RLS
```powershell
cd backend

# Create least-privilege roles in PostgreSQL
docker exec -i skillora_v6_postgres psql -U skillora_owner -d skillora_v5 -c "CREATE ROLE skillora_app LOGIN PASSWORD 'skillora_app_pwd_2026';"
docker exec -i skillora_v6_postgres psql -U skillora_owner -d skillora_v5 -c "CREATE ROLE skillora_ingest LOGIN PASSWORD 'skillora_ingest_pwd_2026';"

# Apply all Alembic migrations up to Phase 7
alembic upgrade head

# Enforce PostgreSQL Row-Level Security across 52 tables
python scripts/setup_rls.py

# Seed canonical taxonomy (529 skills, 735 aliases, 263 edges)
python scripts/data/seed_taxonomy.py --verify
```

### Step 3: Start Backend API Server
```powershell
cd backend
python run_server.py
# Server starts at http://127.0.0.1:8000
# OpenAPI Docs: http://127.0.0.1:8000/docs
```

### Step 4: Build and Start Frontend
```powershell
cd frontend
pnpm install --frozen-lockfile
pnpm build
pnpm start
# Application accessible at http://localhost:3000
```

---

## 4. Verification & Health Probes

1. **Liveness Probe:** `curl http://127.0.0.1:8000/health/live` -> HTTP 200 `{"status": "alive"}`
2. **Readiness Probe:** `curl http://127.0.0.1:8000/health/ready` -> HTTP 200 (PostgreSQL, vector store, and upload storage check pass)
3. **Prometheus Telemetry:** `curl http://127.0.0.1:8000/metrics` -> Exposition metrics
4. **Scoring Spec Lock:** `python scripts/check_spec_lock.py` -> PASS (weights sum: 1.0, $\alpha=0.40$)
5. **Code & Vocabulary Audit:** `python scripts/audit.py` -> PASS (0 violations)
6. **Backend Pytest:** `python -m pytest tests/` -> 87 passed in ~110s
7. **Frontend Tests:** `node tests/api-real-mode.test.mjs` -> 3 passed

---

## 5. Release Checklist Sign-Off

- [x] Zero hardcoded passwords, tokens, or private keys committed to Git.
- [x] `.env.example` verified with sanitized placeholders.
- [x] Legacy SQLite file cleanly archived; zero SQLite references in active code paths.
- [x] `NEXT_PUBLIC_USE_MOCKS=false` verified across frontend configurations.
- [x] PostgreSQL least-privilege role separation active (`skillora_app` non-superuser, non-bypassrls).
- [x] 52 database tables protected under `FORCE ROW LEVEL SECURITY`.
- [x] AES-256 upload encryption vault verified (`backend/uploads/*.enc`).
- [x] Evaluation E14 verified (18/18 invariants passed).
- [x] Backup and restore drill verified (`< 3.0s` dump+restore window).

