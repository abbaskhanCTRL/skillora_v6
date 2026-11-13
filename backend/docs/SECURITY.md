# Skillora Security & Threat Model
**Document Version:** 1.0.0 (October 2026)  
**Security Architecture:** Multi-Tiered Defense with PostgreSQL 18 Row-Level Security and Column-Level Encryption

---

## 1. Threat Model & Encryption Boundaries (Honest Disclosure)
Skillora protects sensitive candidate PII (email, raw resume text, user feedback comments) using column-level symmetric encryption via PostgreSQL `pgcrypto` (`AES-256`).

### What PII Encryption Protects Against:
- **Stolen Hard Drives / Media Theft:** If physical disks or EBS/VM snapshots are exfiltrated.
- **Leaked Database Dumps & Backups:** Plain SQL database backups do not expose candidate emails or resume text without the encryption key.
- **Unauthorized Read-Only DB Replicas:** DB connections lacking `app.pii_key` session configuration read only raw `BYTEA` ciphertext.

### What PII Encryption Does NOT Protect Against:
> [!WARNING]
> Column encryption via `pgp_sym_encrypt` does NOT protect against an attacker who has fully compromised the application runtime (`skillora_app`) or achieved SQL injection, because the app sets the session key in the active database connection. Application-layer envelope encryption via HashiCorp Vault is the planned upgrade path for enterprise deployments.

---

## 2. PostgreSQL 18 Least-Privilege Roles
The database operates under five discrete roles with strict privilege separation:

| Role Name | Superuser? | Login? | Bypass RLS? | Purpose |
|---|---|---|---|---|
| `skillora_owner` | No | Yes | Yes | Schema owner; executes Alembic migrations only. |
| `skillora_app` | No | Yes | **NO** | Runtime web app user. Least-privilege DML grants on tenant tables. |
| `skillora_ingest` | No | Yes | No | Writes public Class A reference taxonomy and public jobs. |
| `skillora_definer` | No | **NO** | Yes | Owns SECURITY DEFINER functions for pre-auth lookups. |
| `skillora_analytics` | No | Yes | No | Read-only aggregate analytics; requires $k \ge 5$ anonymity. |

---

## 3. Pre-Authentication SECURITY DEFINER Functions
Because `FORCE ROW LEVEL SECURITY` applies to all standard roles, unauthenticated users (login, password reset, API key validation) cannot query users without an existing tenant context. 

To prevent RLS bypass, Skillora uses `SECURITY DEFINER` functions owned exclusively by `skillora_definer`:
- `lookup_user_for_auth(p_email_blind_index)` -> Returns `(id, tenant_id, password_hash, role, is_active)`
- `lookup_api_key_for_auth(p_key_prefix)` -> Returns `(id, tenant_id, key_digest, scopes, rate_tier)`
- `lookup_reset_token(p_token_digest)` -> Returns `(user_id, tenant_id, expires_at, used_at)`

EXECUTE permission is revoked from `PUBLIC` and granted strictly to `skillora_app`.

---

## 4. Role-Based Access Control (RBAC) Matrix

| Endpoint Group | Candidate | Recruiter | Admin |
|---|---|---|---|
| `POST /auth/login`, `POST /auth/register` | Allowed | Allowed | Allowed |
| `GET /resumes`, `POST /resumes/upload` | Own Resumes Only | Tenant Resumes | All Tenant Resumes |
| `PATCH /resumes/{id}/skills/{sid}/review` | Own Skills | Allowed | Allowed |
| `POST /jobs/paste` | Allowed (Private) | Allowed (Private) | Allowed |
| `POST /agents/run` | Own Profile | Candidate Profiles | Allowed |
| `GET /analyses/{id}` | Own Analyses | Tenant Analyses | Allowed |
| `POST /analyses/{id}/simulate` | Own Analyses | Tenant Analyses | Allowed |
| `GET /reports/{id}/pdf` | Own Reports | Tenant Reports | Allowed |
| `POST /outcomes` | Allowed | Allowed | Allowed |
| `GET /admin/outcomes/analytics` | **403 Forbidden** | **403 Forbidden** | **Allowed** |

---

## 5. Audit Logging (Append-Only Trigger)
The `audit_logs` table records all sensitive administrative and authentication operations. A PostgreSQL database trigger raises an exception on any attempt to execute `UPDATE` or `DELETE` on `audit_logs`, guaranteeing an immutable append-only trail.

