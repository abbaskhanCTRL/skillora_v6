# SKILLORA V6 — Production Readiness Checklist & Operations Gate Review

> **Honesty Boundary:** Local/single-node engineering verification establishes software correctness and operational repeatability, **not** enterprise multi-region cloud certification or unmeasured SLA guarantees. Every item below reflects verified state on `2026-11-12` vs explicit prerequisites for live public hosting.

---

## 1. Readiness Scorecard (Phase 5 Gates A–J)

| Domain | Verification Artifact / Mechanism | Status on `2026-11-12` | Maturity Level |
|---|---|---|---|
| **Static Hygiene & Spec Lock** | `python scripts/audit.py` + `python scripts/check_spec_lock.py` | **PASS** (`0` violations; 5-D weights `0.35/0.30/0.15/0.10/0.10`, `alpha=0.40`) | `OPERATIONALLY_VERIFIED` |
| **Schema & Vector Indexing** | Alembic `0005_phase5_indexes_governance (head)` downgrade/upgrade verified; `761/761` `Job.embedding` populated (`pgvector(384)` HNSW) | **PASS** (`alembic downgrade 0004 && upgrade head && backfill` exit `0`) | `OPERATIONALLY_VERIFIED` |
| **Multi-Tenant Security & RLS** | PostgreSQL 16 `FORCE ROW LEVEL SECURITY` (`26` RLS policies), least-privilege `skillora_app`, `SECURITY DEFINER` pre-auth helpers, AES-256 PII + `.enc` AES-256-GCM files, magic-byte validation (`10 MiB` cap) | **PASS** (`test_rls_security.py`, `test_crypto_audit.py`, `test_phase1_security.py`, `test_phase5_maturity_hardening.py`) | `OPERATIONALLY_VERIFIED` |
| **AI/ML Agent Control Plane** | Typed `ToolRegistry`, `asyncio.wait_for` stage timeout, bounded transient retries, conditional skip, cooperative `POST /agents/cancel/{run_id}`, `execution_trace`, lineage (`model/taxonomy/prompt/config_hash`) | **PASS** (`test_phase5_maturity_hardening.py` + `test_agents_task_g.py`) | `OPERATIONALLY_VERIFIED` |
| **Copilot Safety & Grounding** | `prompt_guard.py` + `ToolRegistry` + deterministic grounding + unanalyzed abstention (`E12`: `5/5` injection caught, `0/3` false positives) | **PASS** (`E12` & `test_phase3_copilot_reports.py`) | `OPERATIONALLY_VERIFIED` |
| **Performance & Retrieval** | Precomputed `Job.embedding` `<=>` cosine distance in SQL + SQL `GROUP BY` market aggregation (`GET /jobs`: `4.57 -> 32.01 RPS`, p50 `3121.64 -> 342.42 ms`, `0.0%` err) | **PASS** (`eval/load_test.py` `E11`) | `OPERATIONALLY_VERIFIED` |
| **Backup, Restore & Outage Recovery** | `pg_dump -F c -b` (`0.58 s`, `2.5 MB`) -> scratch restore `skillora_restore_verify` (`1.71 s`, `761` jobs+vecs, `26` RLS tables); DB stop/start `/health/ready` `503 -> 200` in `0.5 s` | **PASS** (`docs/BACKUP_AND_RECOVERY.md` drill verified) | `OPERATIONALLY_VERIFIED` |
| **Frontend Quality & CI** | Modularized `screen-market-reports.tsx` + `screen-shared.tsx`, `FeedbackWidget`, `tsc --noEmit` (`0`), `eslint` (`0` errors), `next build`, GitHub Actions `.github/workflows/ci.yml` | **PASS** (Playwright E2E verified locally against live `:3000` + `:8000`) | `HARDENED` / `OPERATIONALLY_VERIFIED` |
| **Real-Human Ground Truth & TLS Hosting** | External reverse proxy (Caddy/Nginx/ALB TLS), HashiCorp Vault / cloud KMS (`VaultSecretsProvider`), human rating in `eval/gold/spot_check.csv`, multi-worker Gunicorn/Uvicorn behind load balancer | **PRE-HOSTING PREREQUISITE** (documented cleanly in [DEPLOYMENT.md](DEPLOYMENT.md) & [LIMITATIONS.md](LIMITATIONS.md)) | `PARTIAL` (External Infra) |

---

## 2. Pre-Launch Operator Checklist (Before Public Traffic)
1. **Secrets & Environment (`ENVIRONMENT=production`):**
   - Generate distinct high-entropy values (`>= 32` chars) for `SECRET_KEY`, `JWT_SECRET`, `PII_ENCRYPTION_KEY`, `BLIND_INDEX_KEY`, and `API_KEY_SALT`; verify `EnvSecretsProvider` is replaced by a secret manager (`VaultSecretsProvider` / cloud secret store).
   - Set `SEED_DEMO_DATA=false` and `SEED_DEMO_ADMIN=false`.
2. **TLS & Edge Reverse Proxy:**
   - Terminate TLS 1.2/1.3 in Nginx, Caddy, or cloud Ingress (`X-Forwarded-For`, WebSocket `Upgrade` / `Connection` headers forwarded for `/ws/agents/{run_id}`).
   - Restrict CORS (`CORS_ORIGINS`) strictly to the deployed production domain(s).
3. **Database & Runtime Capacity (`docker-compose.yml` / Kubernetes):**
   - Run `migrate` job cleanly under `skillora_owner` BEFORE starting `skillora_app` replicas.
   - Configure nightly `pg_dump -F c -b` + offsite encrypted object-storage retention and monthly restore drill per [BACKUP_AND_RECOVERY.md](BACKUP_AND_RECOVERY.md).
   - Note CPU-bound scaling constraint measured on an 8-CPU dev host: `POST /api/v1/jobs/manual` runs synchronous NLP/embedding extraction (`1.38 RPS` / `p95=11.36s` at 8 concurrent requests under single Uvicorn worker). Scale horizontally across multiple Uvicorn/container workers (or offload batch ingestion to async workers) before expecting high concurrent write throughput.
4. **Optional Host Binaries:**
   - Install `tesseract-ocr` if scanned/image-only PDF uploads must be supported (otherwise they fail cleanly with `422 ExtractionError`).
5. **Observability Alerts:**
   - Scrape `/metrics` and monitor `skillora_healthy == 0`, 5xx increments on `skillora_http_requests_total`, and spikes on `skillora_rate_limit_blocks_total` or `skillora_prompt_injection_detected_total`.

