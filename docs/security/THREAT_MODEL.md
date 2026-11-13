# SKILLORA V6 — Security Threat Model (STRIDE)

> **Version:** 1.0 (Phase 5 Security Architecture Review — 2026-11-12)
> **Scope:** Next.js 15 Frontend, FastAPI API Gateway, PostgreSQL 16 + pgvector + pgcrypto (`skillora_app` runtime role), AES-256-GCM Upload Vault (`SLRAENC1`), 10-Agent Orchestrator, and Career Copilot / Optional Ollama Synthesis.

---

## 1. Trust Boundaries & Assets

| Trust Boundary | Mechanism | Critical Assets Protected |
|---|---|---|
| Browser Client <-> FastAPI API (`:8000`) | CORS allowlist, JWT Bearer (`HS256`), Argon2id auth, CSRF-safe header auth, sliding-window rate limits | Access/refresh tokens, user session, password credentials |
| FastAPI Request <-> PostgreSQL 16 (`:5433`) | Least-privilege role `skillora_app` (non-owner, `NOBYPASSRLS`), transaction-scoped `set_config('app.current_tenant', ..., true)` (`is_local=true`), `SECURITY DEFINER` auth lookups (`lookup_*_for_auth`) | Tenant isolation (`FORCE ROW LEVEL SECURITY` on all 23 Class C user tables + dual-tenant `candidate_shares`) |
| Uploaded File Bytes <-> Extractor & Disk Vault | Size cap (`MAX_UPLOAD_BYTES = 10 MiB`), magic-byte content sniffing, extension whitelist (`.pdf`, `.docx`, `.txt`, `.md`), temp cleanup + AES-256-GCM `.enc` disk storage | Candidate resumes, host filesystem, memory safety against malformed uploads |
| Untrusted User Text / JDs <-> Career Copilot / Optional Ollama | Input length bounds, prompt-injection sanitization/stripping, read-only user-owned tool boundary, strict `allowed_ids` citation verification | Private cross-tenant records, scoring constants, grounded answers |
| Candidate Share <-> Recruiter Workspace | Explicit `CandidateShare` active consent check, immediate revocation, Casbin RBAC, explicit `raw_resume_excluded=True` | Candidate email, raw resume text, unshared analyses |

---

## 2. STRIDE Analysis & Mitigations

### S — Spoofing Identity
- **Threats:** Credential stuffing / brute-force login, forged JWTs, cross-tenant user lookup via login timing, unauthorized WebSocket stream attachment.
- **Controls:** Argon2id password hashing; HMAC-SHA256 email blind index (`lookup_user_for_auth` `SECURITY DEFINER`); single-use short-TTL WS tickets (`consume_ws_ticket` bound to `run_id`, `user_id`, `tenant_id`); sliding-window rate limiting on `/auth/login`, `/auth/register`, and `/auth/refresh`; public registration locked to `role="candidate"` (`403` on elevated signup role).

### T — Tampering with Data
- **Threats:** Manipulating 5-D scoring weights, client-forged compatibility scores, polyglot/malicious file uploads pretending to be PDF/DOCX, or automated user-feedback poisoning global skill taxonomy.
- **Controls:** Spec-locked weights (`check_spec_lock.py`, `spec/constants.yaml`, immutable persisted `Analysis` snapshots with `config_hash`); magic-byte signature validation (`%PDF-`, `PK\x03\x04` for OOXML `.docx`, valid UTF-8 text checks for `.txt`/`.md`) and 10 MiB size cap; `UserFeedback` persists with `review_status="pending_review"` and never mutates global `skills`.

### R — Repudiation
- **Threats:** Unattributable destructive deletes, consent changes, share grants/revocations, or admin reviews.
- **Controls:** Append-style `AuditLog` entries on login, resume upload, manual JD analysis, password change, account deletion, share grant/revoke, and admin actions; request-ID (`X-Request-ID`) propagation and structured `structlog` telemetry.

### I — Information Disclosure (PII & Cross-Tenant Leakage)
- **Threats:** SQL injection or ORM bug exposing another tenant's rows; pooled connection retaining `app.current_tenant` across requests; unencrypted disk uploads or plaintext DB dumps leaking candidate email/resumes; stack traces or logs printing JWTs, passwords, emails, or DB DSNs.
- **Controls:** PostgreSQL `FORCE ROW LEVEL SECURITY` verified under `skillora_app` (`test_rls_security.py`); transaction-scoped `set_config(..., true)` eliminating pool bleed; `PgpEncryptedText` AES-256 pgcrypto column encryption (`User.email`, `Resume.raw_text`, `CareerOutcome.comment`, `CandidateShare.notes`, `UserFeedback.comment`); AES-256-GCM `.enc` upload encryption; PII log redaction filter + sanitized `sanitize_db_error` + generic 500 JSON error handler (`request_id` only).

### D — Denial of Service (DoS)
- **Threats:** Oversized file upload exhausting memory; 400-job CPU embedding storms stalling `GET /jobs` under concurrent load; unbounded list queries (`audit_logs`, `outcomes`); long-running Ollama/agent calls hanging threads.
- **Controls:** `10 MiB` upload size cap before extraction; `pgvector(384)` stored job embeddings + SQL aggregation + `asyncio.to_thread` query encoding; bounded `limit` caps on list endpoints; bounded per-agent `asyncio.wait_for` timeouts, cooperative cancellation (`POST /agents/cancel/{run_id}`), and rate limiting on expensive endpoints.

### E — Elevation of Privilege & Prompt Injection
- **Threats:** Candidate calling `/admin/*` or `/recruiter/*` routes; recruiter accessing unshared candidate profiles; prompt injection embedded inside resume/JD/chat query trying to override Copilot instructions or exfiltrate unauthorized IDs.
- **Controls:** Casbin RBAC (`require_permission`) enforced server-side on all recruiter/admin routes (`401`/`403` verified); `prompt_guard` sanitizes control/injection patterns and separates untrusted context delimiters before optional Ollama synthesis; strict `allowed_ids` citation filter drops any non-user-owned `record_id`.

