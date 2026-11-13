# Skillora Security & Threat Model
**Document Version:** 5.0.0 (Phase 7 Final Release — 2026-11-13)  
**Security Architecture:** Multi-Tiered Defense with PostgreSQL 16 `FORCE ROW LEVEL SECURITY` (`49` RLS Tables), ORM `pgcrypto` AES-256 Column Encryption, AES-256-GCM Upload Storage, AES-256 Encrypted Advisor Notes, HMAC-SHA256 Verifiable Passports, Signed Outbound Webhooks, Encrypted Integration Token Vault, Small-Cell Suppression ($< 5$), Cohort Protection ($n \ge 30$), Sliding-Window Rate Limiting, Magic-Byte Upload Verification, Prompt-Injection Guardrails, and Casbin / Institutional RBAC  
**Detailed STRIDE Threat Model:** See [security/THREAT_MODEL.md](security/THREAT_MODEL.md) and [security/INSTITUTIONAL_THREAT_MODEL.md](security/INSTITUTIONAL_THREAT_MODEL.md).

---

## 1. Threat Model & Encryption Boundaries (Honest Disclosure)
Skillora protects sensitive candidate PII at both column and file storage layers:
- **Database Columns (`app/core/crypto.py`, `PgpEncryptedText` SQLAlchemy TypeDecorator):** Transparently encrypts `User.email`, `Resume.raw_text`, `CareerOutcome.comment`, and `RecruiterReviewNote.note_text` via PostgreSQL `pgcrypto` (`pgp_sym_encrypt` AES-256 hex using `APP_PII_KEY` / `PII_ENCRYPTION_KEY`) paired with separate HMAC-SHA256 blind indexes (`BLIND_INDEX_KEY`). Verified against raw SQL reads (`test_phase4_pii_privacy_outcomes_notifications.py` & `test_crypto_audit.py`).
- **External Integration Secret Vault (`app/core/crypto.py`, `encrypt_vault_secret`):** Transparently encrypts third-party integration secrets, API keys, and webhook shared secrets using AES-256 before persisting to `external_integration_tokens`.
- **Uploaded Resume Files (`app/core/storage.py`, `scripts/encrypt_existing_uploads.py`):** Uploaded resume files are stored at rest as AES-256-GCM encrypted `.enc` blobs (`SLRAENC1` header). All legacy upload files and resume paths were backfilled (`0` plaintext upload files remaining).

### What Encryption Protects Against vs. What It Does Not:
- **Protects Against:** Exfiltrated disk volumes/upload directories, stolen unencrypted SQL dumps/snapshots, and unauthorized read-only DB connections without active app keys.
- **Does NOT Protect Against:** Full runtime compromise of the running FastAPI process (`skillora_app` + loaded env keys) or memory dump attacks. HSM / KMS envelope encryption (e.g., HashiCorp Vault) remains recommended for regulated enterprise hosting.

---

## 2. PostgreSQL Least-Privilege Roles
The database operates under five discrete roles with strict privilege separation:

| Role Name | Superuser? | Login? | Bypass RLS? | Purpose |
|---|---|---|---|---|
| `skillora_owner` | No (`test owner` / container superuser) | Yes | Yes | Schema owner; Alembic migrations only. |
| `skillora_app` | **NO** | Yes | **NO** | Runtime FastAPI user; least-privilege DML under `FORCE ROW LEVEL SECURITY`. |
| `skillora_ingest` | No | Yes | No | Writes public Class A taxonomy and public Class B jobs (`tenant_id IS NULL`). |
| `skillora_definer` | No | **NO** | Yes | Owns `SECURITY DEFINER` pre-auth lookup helpers. |
| `skillora_analytics` | No | Yes | No | Read-only aggregate analytics. |

---

## 3. Pre-Authentication SECURITY DEFINER Functions & Refresh Session Fix
Because `FORCE ROW LEVEL SECURITY` blocks queries before `app.current_tenant` is set, Skillora restricts unauthenticated lookups to narrow `SECURITY DEFINER` helpers owned by `skillora_definer` (`GRANT EXECUTE ... TO skillora_app`, `REVOKE ... FROM PUBLIC`):
- `lookup_user_for_auth(p_email_blind_index TEXT)` -> Login lookup (`users`)
- `lookup_refresh_session_for_auth(p_token_hash TEXT)` -> Refresh token & logout lookup (`refresh_token_sessions`) — added to `scripts/setup_rls.py` & `app/api/v1/auth.py` so browser reloads cleanly refresh HttpOnly sessions under live PostgreSQL RLS
- `lookup_api_key_for_auth(p_prefix VARCHAR)` -> API key authentication (`api_keys`)

---

## 4. Role-Based Access Control (RBAC), Consent Sharing & Ownership Matrix

| Endpoint Group | Candidate | Recruiter | Admin | Unauthenticated |
|---|---|---|---|---|
| `POST /auth/register` | Candidate only (`403` on elevated role) | `403` on self-assign | `403` on self-assign | Candidate signup only |
| `POST /auth/login`, `/refresh`, `/logout`, `/change-password`, `DELETE /auth/me` | Own account; `DELETE /auth/me` cascades data, unlinks `.enc` files & logs blind audit | Own account | Own account | Login/refresh only (`401` on authenticated actions) |
| `POST /auth/password-reset/*`, `/auth/oauth/*` | **501 Disabled** | **501 Disabled** | **501 Disabled** | **501 Disabled** |
| `GET/POST/PATCH/DELETE /resumes/*`, `/tailor`, `/profile`, `/projects/*`, `/roadmaps/*`, `/skills/*/assessment`, `/passport*`, `/chat*`, `/reports*` | Own user & tenant only | Own scope | Own scope | **401 Unauthorized** |
| `GET/POST /shares`, `POST /shares/{id}/revoke` | Own active/revoked consent shares | Allowed for own shares if initiated | Allowed for own | **401 Unauthorized** |
| `GET /recruiter/candidates`, `/recruiter/jobs`, `POST /recruiter/compare`, `POST /recruiter/notes` | **403 Forbidden** | Consented active shares only; **raw resume & candidate email strictly withheld** | **Allowed** | **401 Unauthorized** |
| `GET/POST/PATCH/DELETE /outcomes/*`, `/notifications/*`, `/settings/consents`, `/settings/preferences`, `/settings/api-keys`, `/settings/export` | Own user & tenant only (`ConsentRecord` default OFF) | Own user/tenant | Own + RBAC admin analytics | **401 Unauthorized** |
| `GET /evidence/*`, `/strategy/*`, `/resources/*`, `/portfolio/*`, `/integrations/*` | Own user & tenant only | Scoped to active shares | Scoped | **401 Unauthorized** |
| `GET /admin/*`, `GET /outcomes/admin/analytics`, `/analytics/metrics` | **403 Forbidden** | **403 Forbidden** | **Allowed** (`require_permission("admin", "read")`; emails masked; $k \ge 30$ cohort gate) | **401 Unauthorized** |
| `WS /ws/agents/{run_id}?ticket=...` | Single-use 30s `ws_ticket` bound to `run_id`/`sub`/`tenant_id` | Single-use `ws_ticket` | Single-use `ws_ticket` | **1008 Close** |

---

## 5. Audit Logging, Secrets Hygiene & Key Rotation
- **Append-Only Audit Trigger & Privileges:** `trg_audit_logs_immutable` / `trg_audit_logs_append_only` (`BEFORE UPDATE OR DELETE ON audit_logs`) blocks owner mutations while `REVOKE UPDATE, DELETE, TRUNCATE ON audit_logs FROM skillora_app` blocks app mutations directly.
- **Secret Fail-Closed Policy (`app/core/config.py`):** In `production` and `staging`, startup fails closed if secrets are missing, short (`<16` chars), or placeholder values (`CHANGE_ME`, `placeholder`).
- **Key Rotation (`scripts/rotate_pii_key.py`):** Re-encrypts `PgpEncryptedText` / `pgcrypto` AES-256 hex columns transactionally via owner DSN + `OLD_PII_KEY`/`NEW_PII_KEY` with automatic rollback on failure.

---

## 6. Phase 6 Advanced Cryptographic & Integrity Controls
- **Verifiable Skill Passport v2 (HMAC Integrity):**
  - Generates canonical JSON representation of verified candidate skill claims, project deliverables, and assessment results.
  - Computes SHA-256 hash of canonical payload and signs it using HMAC-SHA256 with application secret key.
  - `POST /portfolio/passport/verify` re-computes and compares signatures in constant time (`hmac.compare_digest`). Any 1-bit alteration of claims or metadata rejects with `400 Invalid Passport Signature`.
- **Signed Outbound Webhooks & Replay Protection:**
  - All outbound webhook event deliveries include `X-Skillora-Signature: sha256=<hex>` computed using the endpoint's configured secret.
  - Requests include `X-Skillora-Timestamp: <iso8601>`. Receivers verify timestamp freshness within $\pm 300$ seconds (5 minutes); stale or future requests are rejected to prevent replay attacks.
- **Proactive AI Guardrails & Action Proposals:**
  - Copilot suggestions that involve candidate mutations (e.g. enrolling in a learning plan, reanalyzing skill gaps) generate a pending proposal record.
  - Actions execute only after explicit user POST confirmation (`/analytics/copilot/proposals/{id}/confirm`).
  - Opted-out candidates are completely excluded from autonomous recommendations.
- **Privacy-Preserving Outcome Aggregation ($k \ge 30$):**
  - Continuous learning analytics on candidate career transitions are strictly gated by $k \ge 30$ unique opted-in candidates. Cohorts below 30 return `insufficient_sample_size=True` with empty statistics.

---

## 7. Phase 7 Multi-Tenant Institutional Security & Privacy Controls

- **Class C Institutional Table Isolation (10 New Tables):**
  - `departments`, `academic_programs`, `cohorts`, `cohort_memberships`, `courses`, `course_skill_mappings`, `advisor_notes`, `institutional_roadmap_templates`, `curriculum_gap_cache`, `institutional_import_logs` all enforce PostgreSQL `FORCE ROW LEVEL SECURITY`.
  - Constrained by `tenant_id = current_setting('app.current_tenant', true)`. Cross-tenant queries return zero rows or fail closed.
  - Connection pool listener `_clear_tenant_guc_on_checkin` resets `app.current_tenant` on checkin.
- **Candidate Consent & Dual-Tenant Access Policies:**
  - Candidate profile access by institutional advisors strictly requires an active record in `institutional_data_shares`.
  - Scoped sharing ensures only granted domains (`skills`, `profile`, `roadmaps`, `analyses`, `evidence_summary`) are visible.
  - Candidate revocation takes effect instantaneously (`revoked_at`), immediately returning HTTP 403 Forbidden on subsequent advisor requests.
- **AES-256 Storage of Confidential Advisor Notes:**
  - `AdvisorNote.note_text` is encrypted at rest using AES-256 symmetric cipher via PostgreSQL `pgcrypto` (`PgpEncryptedText`). Raw database storage contains PGP-armored ciphertext only; transparently decrypted on authorized read.
- **Small-Cell Suppression ($< 5$):**
  - In cohort skill distribution analytics, skills held by fewer than 5 consented students are suppressed from frequencies to prevent statistical re-identification.
- **Placement Outcomes Protection Gate ($n \ge 30$):**
  - Institutional placement and interview analytics require at least 30 active research-consented students before any distribution metrics are reported. When $n < 30$, endpoints return `SAMPLE_SIZE_BELOW_THRESHOLD` with privacy suppression disclosures.
