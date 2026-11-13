# SKILLORA V6 — Final Technical Project Handover & System Compendium

**Document Version:** 1.0.0 (Final Handover & Release Sign-Off)  
**Handover Date:** 2026-11-13  
**Audience:** System Maintainers, Evaluators, Engineering Teams, Future Product Owners  
**Target Release:** SKILLORA V6 (`v6.0.0-final`)  

---

## 1. Project Overview & Identity

**SKILLORA — An Explainable Multi-Agent Career Intelligence System for Skill Gap Analysis.**

SKILLORA is a decision-support and career-development platform serving two connected environments:
1. **Candidate Intelligence Environment:** Provides resume analysis, canonical skill extraction, hybrid matching, five-dimensional compatibility indicators, explainable skill gaps, multi-horizon roadmaps, practice validation, verifiable skill passports, and an evidence-grounded Career Copilot.
2. **Institutional Career Intelligence Environment:** Enables universities, colleges, and training departments to manage academic cohorts, analyze curriculum-to-market alignment against live job requirements, provide privacy-preserving cohort competency analytics ($< 5$ small-cell suppression), equip career advisors with AES-256 encrypted guidance notes, and monitor placement outcomes ($n \ge 30$).

> [!IMPORTANT]
> **Responsible-Use Boundary Statement:**
> SKILLORA is explicitly an educational and career decision-support system. It is **NOT** a hiring probability predictor, automated candidate rejection tool, student grading platform, or admissions filtering mechanism.

---

## 2. Technical Architecture Summary

### A. Multi-Tiered Architecture
- **Presentation Tier:** Next.js 15.5.27 (App Router), React 19, Tailwind CSS, Recharts, Lucide icons.
- **Application & Orchestration Tier:** FastAPI 0.115.5 (Python 3.11), 10-Agent Async Orchestrator (`app/agents/orchestrator.py`), Casbin RBAC, sliding-window rate limiter.
- **AI & Analytics Tier:** `sentence-transformers/all-MiniLM-L6-v2` dense vector embeddings (384-d), NetworkX DAG topological sorting & PageRank centrality, Holt linear trend forecasting, greedy Knapsack scenario optimization.
- **Persistence Tier:** Containerized PostgreSQL 16 with `pgvector` and `pgcrypto` extensions; **52 tables** enforce `FORCE ROW LEVEL SECURITY`.
- **Cryptographic Storage:** AES-256-GCM `.enc` file vault for uploaded documents (`backend/uploads/`); ORM `PgpEncryptedText` for confidential advisor notes and user PII.

---

## 3. Five-Dimensional Scoring Mathematics & Provenance

Candidate compatibility is evaluated across five explainable dimensions:
$$R = 0.35 S_{skill} + 0.30 S_{critical} + 0.15 S_{semantic} + 0.10 S_{exp} + 0.10 S_{market}$$

- **Skill Compatibility ($S_{skill}$):** Evaluates canonical skill coverage with damping $\alpha = 0.40$ and semantic multiplier $\beta = 0.50$.
- **Critical Requirement Coverage ($S_{critical}$):** Evaluates evidence coverage for core/critical skills (market frequency $\ge 60\%$).
- **Semantic Alignment ($S_{semantic}$):** Evaluates dense profile-to-job and skill-to-requirement cosine alignment.
- **Experience Alignment ($S_{exp}$):** Evaluates verified years of direct domain experience.
- **Market Alignment ($S_{market}$):** Integrates live job requirement frequencies from the database.
- **Invariants:**
  - Zero-Evidence Ceiling: $c = 0 \implies S_{skill} = 0$.
  - Missing-Dimension Renormalization: Dynamically rescales available weights when optional data is absent.
  - Golden Benchmark Anchor: Verified Backend Engineer benchmark achieves exactly $S_{skill} = 47.43$.

---

## 4. Institutional Intelligence & Privacy Architecture

- **Multi-Tenant Row-Level Security:** 10 Class C institutional tables enforce `institution_id = current_setting('app.current_tenant', true)::uuid`. Session connection pools safely reset GUC context to `''` on checkin.
- **Candidate Sovereignty:** Access to candidate information requires an active, unexpired `InstitutionalDataShare`. Revocation takes immediate effect with zero cache lag.
- **Curriculum Intelligence:** Course syllabus AI extraction maps topics to the 529-skill taxonomy with verbatim citations. A human-in-the-loop review queue enables faculty oversight.
- **Live Market Gap Analyzer:** Curriculum skills are benchmarked directly against active PostgreSQL job postings for target roles, identifying critical gaps, prerequisites, surplus, and actionable recommendations.
- **Privacy Thresholds:**
  - Small-Cell Suppression: Cohort skill counts $< 5$ are suppressed to prevent student re-identification.
  - Outcome Protection: Placement and salary statistics require $n \ge 30$ consented students to prevent statistical deanonymization.

---

## 5. Operations & Maintenance Reference

### A. Core Operational Commands
- Start Database: `docker start skillora_v6_postgres`
- Start Backend: `cd backend; python run_server.py`
- Start Frontend: `cd frontend; pnpm start`
- Execute Backup Drill: `python scratch/backup_drill.py`
- Run Full Backend Verification: `cd backend; python -m pytest tests/`
- Run Code & Vocabulary Audit: `cd backend; python scripts/audit.py`
- Run Scoring Spec-Lock Check: `cd backend; python scripts/check_spec_lock.py`
- Run Institutional Eval E14: `cd backend; python eval/phase7_institutional_eval.py`

### B. Secrets & Key Rotation Runbook
- `PII_ENCRYPTION_KEY`: 256-bit symmetric key for `PgpEncryptedText` columns and upload `.enc` files. Rotated via `python scripts/rotate_pii_key.py --old-key <OLD> --new-key <NEW>`.
- `BLIND_INDEX_KEY`: 256-bit key for HMAC-SHA256 blind indexing of emails.
- `JWT_SECRET`: Application signing secret for authentication tokens.

---

## 6. Document Sitemap & Technical Compendium

All 24 final project documents are maintained in `docs/`:

1. [FINAL_BUILD_CONTEXT.md](file:///D:/Major%20Project%20-%20Resources/Skillora_V6/docs/FINAL_BUILD_CONTEXT.md) — Master architectural context and build history.
2. [FINAL_RELEASE_BASELINE.md](file:///D:/Major%20Project%20-%20Resources/Skillora_V6/docs/FINAL_RELEASE_BASELINE.md) — Release candidate versions, dependencies, and environment baseline.
3. [IMPLEMENTATION_STATUS_FINAL.md](file:///D:/Major%20Project%20-%20Resources/Skillora_V6/docs/IMPLEMENTATION_STATUS_FINAL.md) — Complete 37-capability implementation register.
4. [INSTITUTIONAL_RELEASE_VERIFICATION.md](file:///D:/Major%20Project%20-%20Resources/Skillora_V6/docs/INSTITUTIONAL_RELEASE_VERIFICATION.md) — Institutional platform sign-off and isolation test matrix.
5. [FINAL_AI_ML_VALIDATION_REPORT.md](file:///D:/Major%20Project%20-%20Resources/Skillora_V6/docs/FINAL_AI_ML_VALIDATION_REPORT.md) — Independent scoring lock, taxonomy, and ML evaluation.
6. [FINAL_SECURITY_ACCEPTANCE_REPORT.md](file:///D:/Major%20Project%20-%20Resources/Skillora_V6/docs/FINAL_SECURITY_ACCEPTANCE_REPORT.md) — Comprehensive security audit, RLS verification, and threat model.
7. [FINAL_BACKUP_AND_RECOVERY_VERIFICATION.md](file:///D:/Major%20Project%20-%20Resources/Skillora_V6/docs/FINAL_BACKUP_AND_RECOVERY_VERIFICATION.md) — Live PostgreSQL backup and restore drill results.
8. [FINAL_PERFORMANCE_AND_RELIABILITY_REPORT.md](file:///D:/Major%20Project%20-%20Resources/Skillora_V6/docs/FINAL_PERFORMANCE_AND_RELIABILITY_REPORT.md) — Latency, throughput, vector search benchmarks, and resilience.
9. [FINAL_USER_ACCEPTANCE_REPORT.md](file:///D:/Major%20Project%20-%20Resources/Skillora_V6/docs/FINAL_USER_ACCEPTANCE_REPORT.md) — End-to-end user journeys and zero-mock verification.
10. [FINAL_API_CONTRACT_REPORT.md](file:///D:/Major%20Project%20-%20Resources/Skillora_V6/docs/FINAL_API_CONTRACT_REPORT.md) — 212 API paths, 255 operations, and OpenAPI 3.1.0 contract verification.
11. [FINAL_RELEASE_RUNBOOK.md](file:///D:/Major%20Project%20-%20Resources/Skillora_V6/docs/FINAL_RELEASE_RUNBOOK.md) — Deployment instructions for academic and self-hosted environments.
12. [FINAL_RELEASE_DECISION.md](file:///D:/Major%20Project%20-%20Resources/Skillora_V6/docs/FINAL_RELEASE_DECISION.md) — Official release decision and sign-off rationale.
13. [FINAL_PROJECT_HANDOVER.md](file:///D:/Major%20Project%20-%20Resources/Skillora_V6/docs/FINAL_PROJECT_HANDOVER.md) — Complete technical compendium and maintenance handover.
14. [ARCHITECTURE.md](file:///D:/Major%20Project%20-%20Resources/Skillora_V6/docs/ARCHITECTURE.md) — Comprehensive system architecture (v3.0.0).
15. [SECURITY.md](file:///D:/Major%20Project%20-%20Resources/Skillora_V6/docs/SECURITY.md) — Security policies, encryption, and RLS tables.
16. [SCORING.md](file:///D:/Major%20Project%20-%20Resources/Skillora_V6/docs/SCORING.md) — Complete mathematical scoring specification.
17. [API.md](file:///D:/Major%20Project%20-%20Resources/Skillora_V6/docs/API.md) — Complete REST and WebSocket endpoint documentation.
18. [EVALUATION.md](file:///D:/Major%20Project%20-%20Resources/Skillora_V6/docs/EVALUATION.md) — Unified evaluation report across E1 through E14.
19. [TEST_EVIDENCE.md](file:///D:/Major%20Project%20-%20Resources/Skillora_V6/docs/TEST_EVIDENCE.md) — Detailed automated test breakdown and execution logs.
20. [DATA_SHEET.md](file:///D:/Major%20Project%20-%20Resources/Skillora_V6/docs/DATA_SHEET.md) — Dataset provenance, taxonomy lineage, and job market assets.
21. [LIMITATIONS.md](file:///D:/Major%20Project%20-%20Resources/Skillora_V6/docs/LIMITATIONS.md) — Complete register of system boundaries and known limitations.
22. [DEPLOYMENT.md](file:///D:/Major%20Project%20-%20Resources/Skillora_V6/docs/DEPLOYMENT.md) — Multi-environment deployment runbook.
23. [OPERATIONS.md](file:///D:/Major%20Project%20-%20Resources/Skillora_V6/docs/OPERATIONS.md) — Operational monitoring, health probes, and key rotation.
24. [PRODUCT_ROADMAP.md](file:///D:/Major%20Project%20-%20Resources/Skillora_V6/docs/PRODUCT_ROADMAP.md) — Completed milestones and future enterprise horizons.

