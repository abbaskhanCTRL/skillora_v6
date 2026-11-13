# Skillora Deployment & Infrastructure Guide
**Document Version:** 4.0.0 (Phase 7 Final Release — 2026-11-13)  
**Related Guides:** [BACKUP_AND_RECOVERY.md](BACKUP_AND_RECOVERY.md) | [OPERATIONS.md](OPERATIONS.md) | [PRODUCTION_READINESS.md](PRODUCTION_READINESS.md) | [INSTITUTIONAL_PRODUCT_SPEC.md](INSTITUTIONAL_PRODUCT_SPEC.md)

---

## 1. Local Native & Docker Deployment Options

### Option A: Local Native Services (Windows/Linux)
1. **PostgreSQL 16/18 Provisioning (Owner Required):**
   Ensure PostgreSQL is running (e.g., containerized `pgvector/pgvector:pg16` on `127.0.0.1:5433` or local service on `5432`) with database `skillora_v5`, role `skillora_owner`, non-superuser role `skillora_app` (`NOSUPERUSER NOCREATEDB NOCREATEROLE`), and extensions (`pgcrypto`, `pg_trgm`, `vector`). Using your local superuser credentials in env vars:
   ```powershell
   $env:PGHOST="127.0.0.1"; $env:PGPORT="5433"; $env:PGUSER="postgres"; $env:PGPASSWORD="<PG_SUPERUSER_PASSWORD>"
   $env:DB_OWNER_PASSWORD="<STRONG_OWNER_PASSWORD>"
   $env:DB_APP_PASSWORD="<STRONG_APP_PASSWORD>"
   $env:DB_INGEST_PASSWORD="<STRONG_INGEST_PASSWORD>"
   $env:DB_ANALYTICS_PASSWORD="<STRONG_ANALYTICS_PASSWORD>"
   cd backend
   python scripts/setup_postgres.py
   ```
   Configure `backend/.env` from `backend/.env.example` with:
   - `DATABASE_URL` pointing to the active host/port (`127.0.0.1:5433` or `5432`)
   - Random `SECRET_KEY`, `JWT_SECRET`, `PII_ENCRYPTION_KEY`, `BLIND_INDEX_KEY`, `API_KEY_SALT`
   - `SEED_DEMO_DATA=false` and `SEED_DEMO_ADMIN=false` (recommended default)
2. **Backend Dependencies, Alembic Migrations & Storage Encryption:**
   ```powershell
   cd backend
   pip install -r requirements.txt        # or requirements-dev.txt for pytest/evals
   python -m alembic upgrade head         # upgrades through 0007_phase7_institutional
   python scripts/setup_rls.py            # installs RLS policies (52 tables) & SECURITY DEFINER lookup helpers
   python scripts/backfill_job_embeddings.py  # populates pgvector(384) Job.embedding column
   python scripts/encrypt_existing_uploads.py  # backfill for legacy plaintext uploads
   ```
3. **FastAPI Application:**
   On Windows (required by `psycopg` async `SelectorEventLoop`), launch via `run_server.py`:
   ```powershell
   python run_server.py
   ```
   On Linux / containers:
   ```bash
   python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```
   Startup uses a bounded `DB_CONNECT_TIMEOUT` (default `5s`); if PostgreSQL is unreachable, HTTP `/health/live` still responds `200` while `/health/ready` reports `503` without exposing credentials.
4. **Next.js 15 Frontend:**
   Set `frontend/.env.local` (`NEXT_PUBLIC_USE_MOCKS=false`, `NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1`, `NEXT_PUBLIC_WS_URL=ws://localhost:8000`):
   ```powershell
   cd frontend
   pnpm install --frozen-lockfile
   pnpm dev          # or production: pnpm build; pnpm start (next start -H 0.0.0.0 -p 3000)
   ```

---

### Option B: Docker Compose Multi-Container Stack
The root `docker-compose.yml` enforces strict least-privilege separation:
- `postgres` (`pgvector/pgvector:pg16`, port `5433` on host)
- `migrate` (runs `alembic upgrade head`, `setup_rls.py`, and `backfill_job_embeddings.py` under `skillora_owner`, then exits cleanly before `backend` starts)
- `backend` (FastAPI API runtime connecting strictly as `skillora_app` after `migrate` completes)
- `frontend` (Next.js 15 built with `NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1`)
- `redis` (under `profiles: ["optional"]` — start with `--profile optional` only if an external cache/broker is needed)

---

## 2. Kubernetes Manifests (`backend/k8s/manifests.yaml`)
Production declarative manifests live in `backend/k8s/manifests.yaml` (`Namespace`, `ConfigMap`, `Deployment` for `skillora-backend` & `skillora-frontend`, `Service`, `Ingress` with WebSocket annotations, `HorizontalPodAutoscaler`, `PodDisruptionBudget`, and `Job` for Alembic migrations). All sensitive environment variables (`DATABASE_URL`, `SECRET_KEY`, `JWT_SECRET`, `PII_ENCRYPTION_KEY`, `BLIND_INDEX_KEY`, `API_KEY_SALT`) use `valueFrom.secretKeyRef` referencing Kubernetes `Secret` `skillora-secrets`.

---

## 3. Optional OCR Engine Deployment (Scanned Image-Only PDFs)

SKILLORA natively processes selectable PDFs, DOCX, TXT, and Markdown files with zero external dependencies. For environments requiring optical character recognition on scanned/image-only PDFs, the host system requires the Tesseract OCR engine.

### Graceful Degradation:
- The core API starts and functions 100% normally without Tesseract.
- Text-selectable PDFs and DOCX files extract with 100% fidelity.
- If an uploaded PDF contains only scanned bitmap images and Tesseract is unavailable, the API cleanly returns `HTTP 422 Unprocessable Entity` with an explicit message advising the candidate to upload a text-based document or paste text directly.

### Installation Instructions:
1. **Windows Development Setup:**
   ```powershell
   winget install UB-Mannheim.TesseractOCR
   # Add to System PATH if not automatically added:
   [Environment]::SetEnvironmentVariable("Path", $env:Path + ";C:\Program Files\Tesseract-OCR", "Machine")
   ```
2. **Debian / Ubuntu Linux Setup:**
   ```bash
   sudo apt-get update && sudo apt-get install -y tesseract-ocr
   ```
3. **Docker Container Setup:**
   In `backend/Dockerfile`, add:
   ```dockerfile
   RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr && rm -rf /var/lib/apt/lists/*
   ```
4. **Verification Command:**
   ```bash
   tesseract --version
   ```

