# Skillora Deployment & Infrastructure Guide
**Document Version:** 1.0.0 (October 2026)

---

## 1. Local Native & Docker Deployment Options

### Option A: Local Native Services (Windows/Linux)
1. **PostgreSQL 18:** Running on port `5433` (or `5432`). Ensure `pgcrypto` and `pg_trgm` extensions are enabled:
   ```powershell
   python scripts/setup_postgres.py
   python scripts/setup_rls.py
   ```
2. **FastAPI Application:**
   ```powershell
   python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
3. **Next.js 15 Frontend:**
   ```powershell
   cd ../frontend
   pnpm dev
   ```

---

### Option B: Docker Compose Multi-Container Stack
Build and boot the full production stack:
```bash
docker compose -f docker-compose.prod.yml up -d --build
```
Services included:
- `api` (FastAPI, 2 replicas)
- `postgres` (pgvector / PostgreSQL 16+ with RLS)
- `redis` (Cache & Event Stream broker)
- `celery_worker` (Async pipeline execution)
- `nginx` (Reverse proxy with WebSocket & TLS upgrade)

---

## 2. Kubernetes Manifests (`k8s/`)
The Kubernetes manifests in `k8s/` provide declarative production deployment specs:
- `k8s/deployment.yaml`: Horizontal scaling for FastAPI backend with readiness/liveness probes.
- `k8s/service.yaml`: ClusterIP service routing traffic on port 8000.
- `k8s/ingress.yaml`: Ingress controller configuration with TLS and WebSocket annotations.
- `k8s/configmap.yaml` & `k8s/secrets.yaml`: Environment and credential configuration.
- `k8s/hpa.yaml`: Horizontal Pod Autoscaler based on CPU and memory thresholds.
- `k8s/pdb.yaml`: Pod Disruption Budget ensuring minimum 1 available replica during upgrades.

