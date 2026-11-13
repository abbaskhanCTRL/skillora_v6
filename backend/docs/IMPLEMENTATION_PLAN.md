# SKILLORA V5 - ANTI-HALLUCINATION EXECUTION PLAN & ARCHITECTURAL ROADMAP
**Governing Documents:** `final_sp.txt` (Backend Master Prompt V3) + `info_skillora.txt` + `Skillora Backend Anti-Hallucination Execution Plan.docx`  
**Execution Standard:** 16 Narrow Work Orders, Oracle-First (Test before Code), Spec-Lock, No SQLite, Real PostgreSQL 18.

---

## 1. Operating Rules (Never Relaxed)
- **R1 Slice-Only Context:** Only the relevant sections, `spec/constants.yaml`, and `BUILD_STATUS.md` are referenced per step.
- **R2 Spec-Lock:** Constants and formulas are copied verbatim into `spec/constants.yaml` and loaded by `app/core/config.py`.
- **R3 Verify Before Use:** Every library call, CLI flag, or dependency is verified in the real Python environment before use.
- **R4 Oracle First:** Tests with expected values from the spec or hand calculation are written BEFORE application code.
- **R5 Run and Record:** Every claim requires an executed command, exit code, and artifact path in `eval/results/ledger.json`.
- **R6 Unknown Means Stop:** Silent choices are prohibited. Ambiguities are logged in `spec/decisions.yaml` or `docs/ASSUMPTIONS.md`.
- **R7 Self-Audit:** `scripts/audit.py` scans for TODO/FIXME, SQLite, banned vocabulary (H8), and swallowed exceptions.
- **R8 Builder is not Verifier:** Gates are evaluated against clear acceptance tests.
- **R9 Two-Strike Rule:** Never weaken an assertion or bypass security to pass a test.
- **R10 File-Based Memory:** `BUILD_STATUS.md` and `ledger.json` serve as immutable memory.

---

## 2. The 16 Work Orders

| Step | Work Order Name | Governing Sections | Gate & Primary Proof |
|---|---|---|---|
| **Step 0** | **Recon and Spec-Lock** | `final_sp` 0.1–0.3, 3; `info` 16 | `check_spec_lock.py` exit 0, `audit.py` exit 0. |
| **Step 1** | **Infra & Observability Boot** | `final_sp` 1, 2, Phase 0 | Gate 0: `/health/live`, `/health/ready` accurate, lazy model singletons. |
| **Step 2** | **Schema, Roles, RLS** | Phase 1: 1.1–1.6 | Gate 1a: Migrations from empty DB, Class C `FORCE RLS`, `skillora_app` unprivileged. |
| **Step 3** | **Auth, RBAC, API Keys** | 1.7, 1.8, 1.10 | Gate 1b: Argon2id, JWT rotating refresh with reuse detection, Casbin 3-role matrix. |
| **Step 4** | **Crypto, Audit, Hardening** | 1.9, 1.11–1.14 | Gate 1 PASS: `pgcrypto` AES-256 roundtrip, append-only audit trigger, export/erasure. |
| **Step 5** | **Scoring Core (Pure Functions)** | `final_sp` 3; `info` 6 | Golden Anchor 3.11 ($S_{skill}=47.43$), monotonicity, c=0 ceiling, missing data. |
| **Step 6** | **Ingestion, Taxonomy, Extractor**| 2.1–2.6, 2.8 | Extractor evidence span checks, normalizer exact/alias/fuzzy, OCR diagnostics. |
| **Step 7** | **JD Requirements & Simulation** | 2.7, 2.9, 3.9, 3.10 | Gate 2: End-to-end slice via API/DB, What-If simulation parity ($\Delta R$). |
| **Step 8** | **Retrieval, Market, Resources** | Phase 3 | Gate 3: Hybrid RRF ($K=200, k=60$), Holt 4-quarter forecast backtest, provenance. |
| **Step 9** | **10 AI Agents & Orchestrator** | Phase 4 (First Half); `info` 8 | 10 typed agents, state graph runner, `ValidationAgent` invariant audit. |
| **Step 10**| **Celery, Events, WebSocket** | Phase 4 (Second Half) | Gate 4: Real-broker async tasks, Redis Streams fan-out, WebSocket ticket/replay. |
| **Step 11**| **Product Features (11a, 11b, 11c)**| Phase 5 | Gate 5: 10 REST routers, copilot grounded citations, PDF reports, outcomes flywheel. |
| **Step 12**| **Observability & Deploy** | Phase 6 | Gate 6: Prometheus `/metrics`, Grafana dashboards, Kubernetes manifests. |
| **Step 13**| **Scientific Evals (E1–E11)** | Phase 7 | Gate 7: `make eval` generates `eval/results/*.json`, renders docs. |
| **Step 14**| **Tests, CI, Docs** | Phase 8 | Gate 8: Pytest 100% pass, coverage check, complete rendered manuals. |
| **Step 15**| **Independent Audit & Report** | All Sections | `docs/AUDIT.md`, final verification ledger, final panel report. |
