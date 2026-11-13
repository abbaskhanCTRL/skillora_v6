# SKILLORA V6 — Backup, Recovery & Data Retention Runbook

> **Verified Against:** PostgreSQL `16` (`pgvector/pgvector:pg16` container `skillora_v6_postgres` on `127.0.0.1:5433/skillora_v5`)
> **Last Live Backup/Restore Verification:** 2026-11-12 (Dump: `0.58s`, `2.5 MB`; Restore into isolated `skillora_restore_verify`: `1.71s`, exit code `0`, `26` RLS-protected tables, `761` jobs with `vector(384)`, `529` skills, `138` analyses, `234` users verified, temporary DB dropped cleanly).

---

## 1. Automated & Manual Backup Procedures

### A. Containerized PostgreSQL 16 Dump (`pg_dump` custom archive)
Run from the host against `skillora_v6_postgres` without exposing database passwords in command output:
```powershell
$ts = Get-Date -Format "yyyyMMdd_HHmmss"
docker exec -i skillora_v6_postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -F c -b' > "skillora_backup_$ts.dump"
```

### B. Encrypted Upload Artifacts Vault (`backend/uploads/*.enc`)
All uploaded candidate resume files are encrypted at rest with AES-256-GCM (`SLRAENC1` envelope using `PII_ENCRYPTION_KEY`). Back up both the database archive AND `backend/uploads/*.enc` together alongside offline secret escrow for `PII_ENCRYPTION_KEY` and `BLIND_INDEX_KEY`.

---

## 2. Verified Restore Procedure (Clean Drill)

Never restore directly onto production before validating on a temporary verification database:
```powershell
# 1. Create clean scratch verification DB
docker exec -i skillora_v6_postgres sh -c 'psql -U "$POSTGRES_USER" -d postgres -c "DROP DATABASE IF EXISTS skillora_restore_verify;" -c "CREATE DATABASE skillora_restore_verify OWNER skillora_owner;"'

# 2. Stream archive into scratch DB
Get-Content -Raw -Encoding Byte "skillora_backup.dump" | docker exec -i skillora_v6_postgres sh -c 'cat > /tmp/restore.dump && pg_restore -U "$POSTGRES_USER" -d skillora_restore_verify --no-owner --role=skillora_owner /tmp/restore.dump && rm -f /tmp/restore.dump'

# 3. Verify counts, pgvector extension, and RLS table activation
docker exec -i skillora_v6_postgres sh -c 'psql -U "$POSTGRES_USER" -d skillora_restore_verify -c "SELECT count(*) AS jobs FROM jobs;" -c "SELECT count(*) AS rls_tables FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='\''public'\'' AND c.relrowsecurity IS TRUE;"'

# 4. Drop scratch DB when drill passes
docker exec -i skillora_v6_postgres sh -c 'psql -U "$POSTGRES_USER" -d postgres -c "DROP DATABASE IF EXISTS skillora_restore_verify;"'
```

---

## 3. Data Retention & Privacy Deletion Policies

| Data Category | Storage Location | Retention Rule | Deletion / Purge Mechanism |
|---|---|---|---|
| Deleted Account PII & Tokens | `users`, `resumes`, `candidate_profiles`, `refresh_token_sessions`, `outcomes`, `user_feedback` | Immediate purge/revocation on `DELETE /api/v1/auth/me` with explicit confirmation phrase | Hard deletion of user-owned rows + `secure_delete_file` shredding of `.enc` upload artifacts |
| Expired Refresh Sessions & WS Tickets | `refresh_token_sessions` / in-memory WS tickets | Refresh tokens expire at `REFRESH_TOKEN_EXPIRE_DAYS` (default 30d); WS tickets expire in 120s single-use | Revoked/expired token rows ignored on auth lookup; periodic cleanup via maintenance window |
| Agent Run Events & Execution Traces | `agent_runs`, `agent_run_events` | Active retention during user account lifetime | Non-PII summary retained with user account; removed on account deletion |
| Audit Logs | `audit_logs` | Security governance trail (contains resource IDs and action codes, no plaintext passwords/emails) | Retained per institutional audit policy; admin read-only view |
| Candidate Shares & Recruiter Notes | `candidate_shares`, `recruiter_review_notes` | Active until expiry, explicit candidate revocation (`POST /shares/{id}/revoke`), or account deletion | Revoked shares immediately hide candidate data via RLS and service access checks |

---

## 4. Measured Recovery Benchmarks (`2026-11-12` Verification Drill)
- **Dump Time (`761` jobs + `pgvector(384)`, `12,252` requirements, `138` analyses, `234` users):** `0.58s` (`2.5 MB`)
- **Restore Time into fresh DB:** `1.71s` (`pg_restore` exit code `0`)
- **Measured Local RPO/RTO Baseline:** Single-host dump drill establishes `< 3s` database dump+restore execution window for the current corpus size (excluding external offsite transfer or manual operator response time).

