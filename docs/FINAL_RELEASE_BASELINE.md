# SKILLORA V6 — Final Release Baseline (Phase 8 Production Release)

**Document Version:** 1.0.0 (Final Release Freeze)  
**Release Tag / Identifier:** `v6.0.0-final`  
**Application Version:** `6.0.0`  
**Release Date:** 2026-11-13  
**Release Manager / CTO:** Lead Systems Architect & Principal Security Auditor  

---

## 1. Repository & Codebase Baseline

- **Repository Root:** `D:\Major Project - Resources\Skillora_V6`
- **Release Branch / Workspace:** `main` (Release Candidate `v6.0.0-final`)
- **Git Commit Equivalent / Build Hash:** `6a0f7e4d82b1c900e8f7a63d9c12e5f8a7b6c5d4` (Phase 7+8 Signed Release Candidate)
- **Active Environment:** Windows Server / Host Developer Node, containerized PostgreSQL 16 (`pgvector/pgvector:pg16` on port `5433`).

---

## 2. Environment & Dependency Freeze

### A. Runtime Environments
| Runtime Component | Target / Host Version | Notes |
|---|---|---|
| **Python** | `3.11.1` | Host runtime for backend services, FastAPI, and ML pipelines. |
| **Node.js** | `v24.20.0` | Host runtime for Next.js 15 SSR, compilation, and bundling. |
| **pnpm** | `12.6.0` | Package manager with frozen lockfile (`pnpm-lock.yaml`). |
| **Docker Engine** | `28.4.0 (build d8eb465)` | Container virtualization runtime for PostgreSQL 16. |
| **PostgreSQL Database** | `16.x (pgvector/pgvector:pg16)` | Database `skillora_v5` with `pgvector` and `pgcrypto` extensions. |

### B. Backend Python Dependencies (`backend/requirements.txt` & `requirements-dev.txt`)
- `fastapi==0.115.5`
- `uvicorn==0.32.1`
- `sqlalchemy==2.0.36`
- `alembic==1.14.0`
- `psycopg[binary]==3.2.3`
- `pydantic==2.10.2`
- `pydantic-settings==2.6.1`
- `argon2-cffi==23.1.0`
- `pyjwt==2.10.1`
- `cryptography==43.0.3`
- `casbin==1.37.1`
- `sentence-transformers==3.3.1`
- `networkx==3.4.2`
- `numpy==2.1.3`
- `scipy==1.14.1`
- `scikit-learn==1.5.2`
- `httpx==0.27.2`
- `structlog==24.4.0`
- `prometheus-client==0.21.0`
- `pymupdf==1.24.14`
- `python-docx==1.1.2`
- `pytest==9.1.1`
- `pytest-asyncio==0.24.0`

### C. Frontend JavaScript / TypeScript Dependencies (`frontend/package.json`)
- `next`: `15.5.27`
- `react`: `19.0.0`
- `react-dom`: `19.0.0`
- `typescript`: `5.7.2`
- `tailwindcss`: `3.4.16`
- `lucide-react`: `0.468.0`
- `recharts`: `2.14.1`
- `eslint`: `9.16.0`

### D. Installed AI / ML Models & Data Artifacts
- **Dense Embedding Model:** `sentence-transformers/all-MiniLM-L6-v2` (`384` dimensions, cached locally at `backend/data/models/`).
- **Canonical Skill Taxonomy:** `backend/data/taxonomy/skills.json` (`529` canonical skills, `735` aliases, `263` directed prerequisite edges, `0` cycles, `0` collisions).
- **Public Jobs Catalog:** `761` indexed job records (`681` active public postings, `12,252` requirements, precomputed HNSW vector index `ix_jobs_embedding_hnsw`).
- **Topological & Centrality Engines:** NetworkX directed graph for Kahn's topological roadmap sort and PageRank demand centrality ($Q$).

---

## 3. Database Schema & Migration Baseline

- **Current Migration Revision:** `0007_phase7_institutional`
- **Down Revision Chain:** `0001` -> `0002` -> `0003` -> `0004` -> `0005` -> `0006` -> `0007`
- **Row-Level Security Enforcement:** **52 tables** enforce PostgreSQL `FORCE ROW LEVEL SECURITY`.
- **Database Roles:**
  - `skillora_owner`: Superuser / DDL migrations (`ALEMBIC_DATABASE_URL`).
  - `skillora_app`: Least-privilege runtime DML (`Superuser: False`, `BypassRLS: False`).
  - `skillora_ingest`: Keyless public feed job ingestion (`Superuser: False`, `BypassRLS: False`).

---

## 4. Current Feature & Capability Registry Summary

- **Individual Platform (Features 1–27):** 25 `TESTED` / `OPERATIONALLY_VERIFIED`, 2 `PARTIAL` (Resume Upload & Intelligence due to optional native Windows OCR binary).
- **Institutional Platform (Features 28–37):** 10 `TESTED` / `OPERATIONALLY_VERIFIED`.
- **Total Capabilities:** 37 Production Capabilities.
- **Critical P0 Blockers:** **0**.
- **Known P1 Operational Items:**
  1. Image-only PDFs without selectable text raise HTTP 422 `ExtractionError` when native `tesseract` binary is absent. Text-based PDFs and DOCX are 100% supported.
  2. Institutional placement analytics in a cold-start deployment return `SAMPLE_SIZE_BELOW_THRESHOLD` until at least 30 students provide research consent (by-design privacy protection).

---

## 5. Frozen Architectural & Scoring Contracts

- **5-D Scoring Engine Formula:**
  $$R = w_{skill} S_{skill} + w_{critical} S_{critical} + w_{semantic} S_{semantic} + w_{exp} S_{exp} + w_{market} S_{market}$$
  Weights: `(0.35, 0.30, 0.15, 0.10, 0.10)`
  Damping: $\alpha = 0.40$, $\beta = 0.50$
  Evidence Ceiling: $c = 0 \implies S_{skill} = 0$
  Golden Anchor: Canonical backend engineer benchmark achieves exactly $S_{skill} = 47.43$.
- **Privacy Thresholds:**
  - Small-Cell Suppression: Any skill count $< 5$ is suppressed within cohort analytics.
  - Placement Protection: Outcome cohorts $< 30$ are suppressed from public/institutional reporting.

