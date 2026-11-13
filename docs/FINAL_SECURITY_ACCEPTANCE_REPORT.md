# SKILLORA V6 — Final Security & Privacy Acceptance Report (Phase 8 Final)

**Document Version:** 1.0.0 (Phase 8 Sign-Off)  
**Verification Date:** 2026-11-13  
**Auditor:** Principal Cybersecurity Auditor & Database Security Engineer  
**Audit Scope:** Full Application Stack (Auth, RBAC, RLS, Crypto, Upload Vault, Agent Isolation, Consent, Secret Hygiene)  

---

## 1. Executive Summary

SKILLORA V6 implements defense-in-depth security engineered for multi-tenant isolation, cryptographic privacy, and candidate data sovereignty. All critical security acceptance criteria pass with verified automated test suites.

> [!IMPORTANT]
> **Honest Compliance Statement:** This audit verifies internal software security controls and engineering adherence to privacy-by-design principles. It does not constitute formal external ISO/SOC2 or legal regulatory certification.

---

## 2. Threat Model & Security Controls Matrix

| Threat Category | Primary Risk | Mitigation Implemented | Verification Evidence |
|---|---|---|---|
| **Cross-Tenant Data Leakage** | Tenant A reads or mutates Tenant B resources | PostgreSQL 16 `FORCE ROW LEVEL SECURITY` across 52 tables with connection pool checkin clearing | `test_phase7_institutional.py`, `test_rls_audit.py` |
| **Credential & Token Hijacking** | Weak hashes, token replay, credential theft | Argon2id password hashing, single-use 30s WS tickets, refresh token family rotation | `test_auth_rbac.py` (4/4), `test_phase1_security.py` |
| **Unconsented Candidate Inspection** | Recruiters or advisors view candidate profiles | Mandatory `InstitutionalDataShare` / `CandidateShare` with category scoping & instant revocation | Evaluation E14, `test_phase7_institutional.py` |
| **Database Compromise (PII Exfiltration)** | Cleartext emails, names, notes stolen | ORM `PgpEncryptedText` (AES-256) via `pgcrypto` + blind index HMAC-SHA256 searching | `test_crypto_audit.py` (5/5), `test_phase4_pii_privacy_outcomes_notifications.py` |
| **Malicious File Uploads** | Web shells, path traversal, oversized payloads | Magic-byte validation (`%PDF-`, `PK\x03\x04`), 10 MiB limit, AES-256-GCM `.enc` file vault | `test_phase5_maturity_hardening.py` |
| **Prompt Injection & Model Abuse** | Malicious prompt overrides inside resumes or JDs | `prompt_guard.py` input sanitization, strict tool registry permissions | `test_phase6_copilot_agents_outcomes_integrations_feedback.py` |
| **Statistical Re-Identification** | Small cohort queries expose individual identity | Small-Cell Suppression ($< 5$) and minimum outcome cohort protection ($n \ge 30$) | Evaluation E14 |

---

## 3. Detailed Security Domain Audits

### E1. Authentication & Session Management
- **Password Hashing:** Argon2id with memory cost `65536`, time cost `3`, parallelism `4`. Passwords never stored in plaintext.
- **JWT Architecture:** HS256 access tokens with 15-minute expiration; refresh tokens stored hashed in `refresh_token_sessions` with revocation on logout or password change.
- **WebSocket Security:** WebSocket connections require a single-use ticket (`POST /api/v1/auth/ws-ticket`, valid for 30 seconds). Unauthenticated WebSocket connections are rejected.

### E2. Authorization, RBAC & Row-Level Security (RLS)
- **Role Hierarchy:**
  - Candidate: Personal resources only.
  - Recruiter: Casbin-guarded access to consented `CandidateShare` profiles.
  - Institution Admin (`inst_admin`): Scoped to organization tenant.
  - Career Advisor (`career_advisor`): Scoped to active consented students.
  - Platform Admin (`admin`): System maintenance, Prometheus telemetry, audit inspection.
- **Database Role Isolation:**
  - The application connects via `skillora_app` (`Superuser: False`, `BypassRLS: False`).
  - Catalog verification confirmed 52 tables with `FORCE ROW LEVEL SECURITY`.
  - Direct SQL testing confirmed cross-tenant queries return 0 rows.

### E3. Upload & Document Vault Security
- **Magic-Byte Verification:** Verifies initial bytes (`%PDF-` for PDF, `PK\x03\x04` for DOCX, valid UTF-8 for TXT). Spoofed extensions (e.g. `.exe` renamed to `.pdf`) are rejected with HTTP 415.
- **Payload Limits:** Maximum upload size strictly enforced at 10 MiB (`10,485,760 bytes`). Oversized payloads rejected with HTTP 413.
- **Encryption at Rest:** Uploaded resumes are encrypted on ingest using AES-256-GCM (`SLRAENC1` envelope) and stored with `.enc` extensions in `backend/uploads/`.
- **Path Traversal Guards:** File storage names are generated via UUIDv4; user-supplied filenames are never used for disk paths.

### E4. PII Protection & Advisor Guidance Encryption
- **Encrypted Columns:** User phone numbers, recruiter review notes, and institutional advisor notes (`advisor_notes.notes_encrypted`) use `PgpEncryptedText` powered by `pgcrypto` and `PII_ENCRYPTION_KEY`.
- **Ciphertext in Database:** Direct SQL query in Evaluation E14 proved that PostgreSQL storage contains PGP armored ciphertext (`-----BEGIN PGP MESSAGE-----`).
- **Blind Index Searching:** Email lookups utilize HMAC-SHA256 blind indexing (`blind_index_email`) to permit exact-match searches without storing plaintext or exposing encryption keys to indexing structures.

### E5. Agent & LLM Security
- **Prompt Injection Defense:** `prompt_guard.py` cleanses all text inputs from resumes and job descriptions prior to tool execution.
- **Deterministic Tool Calling:** The Career Copilot operates strictly through whitelisted tools registered in `ToolRegistry`. Unregistered tool names or unauthorized tool execution requests are blocked.
- **PII Log Redaction:** Structured logger (`structlog`) automatically redacts sensitive keys: `password`, `token`, `secret`, `email`, `authorization`.

### E6. Candidate Sovereignty & Instant Revocation
- **Explicit Grants:** Candidate grants data shares via `POST /api/v1/institutions/shares` with explicit categories and expiration timestamps.
- **Instant Revocation:** Revoking a share immediately updates status to `revoked`. Subsequent requests by advisors or recruiters immediately return HTTP 403 Forbidden with zero caching lag.

### E7. Secrets Hygiene & Repository Audit
- **Git & Source Scan:** Executed `scripts/audit.py` across entire codebase. Zero hardcoded API keys, passwords, or tokens found.
- **Environment Separation:** `.env.example` contains sanitized placeholders. Production secrets are loaded via environment variables or secret providers (`VaultSecretsProvider` / `EnvSecretsProvider`).

---

## 4. Security Findings & Classification

| Severity | Finding | Affected Component | Impact | Remediation / Verification | Residual Risk |
|---|---|---|---|---|---|
| **Low** | P1-1: RLS Table Count in Documentation | `docs/SECURITY.md` | Minor documentation divergence (documented 49 tables; actual DB has 52 protected tables). | Updated documentation to reflect all 52 tables. | None. Defense-in-depth is stronger than documented. |
| **Low** | P1-2: Scanned PDF OCR Prerequisite | `app/api/v1/resumes.py` | Image-only PDFs raise 422 if optional native Tesseract is uninstalled. | Documented in installation guide; text PDFs and DOCX are 100% supported. | Negligible for digital-native resumes. |
| **Info** | P2-1: Placement Analytics Cold-Start | `institutional_analytics_service.py` | New deployments show `SAMPLE_SIZE_BELOW_THRESHOLD` until 30 students provide consent. | By-design privacy protection to prevent statistical re-identification. | None. Intended behavior. |
| **Info** | P3-1: Frontend Next.js Font Warning | `app/layout.tsx` | Warning emitted during `next build`. | Cosmetic build output; zero impact on runtime security. | None. |

---

## 5. Security Acceptance Conclusion

All mandatory security controls, database RLS policies, candidate consent mechanisms, and cryptographic vaults have been verified. Zero P0 or High severity vulnerabilities exist in the codebase.

