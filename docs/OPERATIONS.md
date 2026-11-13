# Skillora Operations, Backup, & Key Rotation Runbook
**Document Version:** 4.0.0 (Phase 7 Multi-Tenant Institutional Operations — 2026-11-13)

---

## 1. Database Backup & Restore Procedure

Skillora V6 runs on containerized PostgreSQL 16 (`pgvector/pgvector:pg16`, container `skillora_v6_postgres`, port `5433`, database `skillora_v5`) using role separation (`skillora_owner` for migrations/RLS scripts, `skillora_app` for runtime queries, `skillora_ingest` for catalog seeding).

See [BACKUP_AND_RECOVERY.md](./BACKUP_AND_RECOVERY.md) for the live-verified `pg_dump` / `pg_restore` commands, scratch verification drill (`0.58s` dump, `1.71s` restore), and retention policies.

---

## 2. PII Symmetric Encryption Key Rotation & Upload Storage
When rotating `PII_ENCRYPTION_KEY`:
1. Generate a new 256-bit cryptographically secure key:
   ```python
   import secrets; print(secrets.token_hex(32))
   ```
2. Execute the re-encryption rotation script (handles ORM `PgpEncryptedText` columns across encrypted tables including `advisor_notes`):
   ```powershell
   python scripts/rotate_pii_key.py --old-key <OLD_KEY> --new-key <NEW_KEY>
   ```
3. To verify/backfill AES-256-GCM encrypted `.enc` uploaded resume artifacts (`SLRAENC1` envelope):
   ```powershell
   python scripts/encrypt_existing_uploads.py
   ```
4. Update environment secrets securely and restart API processes cleanly.

---

## 3. Observability, Health Probes & Request Correlation
- **Liveness Probe:** `GET /health/live` (HTTP 200)
- **Readiness Probe:** `GET /health/ready` (HTTP 200 when PostgreSQL 16, writable upload vault, and model state check pass; HTTP 503 otherwise)
- **Prometheus Telemetry:** `GET /metrics` (`skillora_uptime_seconds`, `skillora_healthy`, `skillora_http_requests_total`, `skillora_http_request_duration_seconds_sum`, `skillora_agent_runs_total`, `skillora_upload_rejections_total`, `skillora_scoring_version`)
- **Request Tracing & Error Handling:** `app/core/observability.py` assigns `X-Request-ID` headers, redacts sensitive keys (`password`, `token`, `secret`, `email`, `authorization`) in structured `structlog` logs, and returns sanitized JSON error responses on unhandled failures.

---

## 4. Phase 6 Webhook, Secret Vault & Evidence Operations

- **Outbound Webhook Delivery & Retries:**
  - Outbound webhooks dispatch asynchronously via `IntegrationsService.deliver_webhook()`.
  - Deliveries log to `webhook_delivery_logs` with HTTP status, latency, request timestamp, and HMAC signature.
  - Failures retry with exponential backoff ($2^{\text{attempt}} \times 1\text{s}$) up to 3 maximum attempts before flagging as permanently failed.
- **HMAC Secret Management & Verifiable Passports:**
  - Passport verification uses constant-time HMAC-SHA256 (`hmac.compare_digest`) derived from `settings.SECRET_KEY`.
  - When rotating application secrets, existing share links in `passport_share_links` can be re-signed via batch script or re-exported by candidates.
- **Evidence Graph Freshness Monitoring:**
  - Automated jobs check for claims with decayed weight $w(t) < 0.50$ (half-life exceeded, $\Delta t > 730$ days), prompting candidates via notifications to confirm or refresh project evidence.

---

## 5. Phase 7 Multi-Tenant Institutional Operations & Privacy Maintenance

- **Academic Cohort Lifecycle & Rollovers:**
  - Annual cohort graduation transitions cohorts from `active` to `archived` status without mutating student records.
  - Archived cohorts preserve historical curriculum alignments and aggregate metrics as immutable audit trails.
- **Advisor Notes Encryption Key Management:**
  - Confidential student advising notes stored in `advisor_notes.notes_encrypted` use ORM `PgpEncryptedText` powered by `pgcrypto` and `PII_ENCRYPTION_KEY`.
  - Key rotation via `scripts/rotate_pii_key.py` seamlessly handles `advisor_notes` alongside user and profile PII.
- **Multi-Tenant RLS Hygiene & Tenant Clearing Audits:**
  - PostgreSQL connection pool checkin hooks strictly execute `SELECT set_config('app.current_tenant', '', false)` to prevent connection pooling cross-tenant bleed.
  - Whenever new tables are migrated, administrators execute `python scripts/setup_rls.py` to ensure `FORCE ROW LEVEL SECURITY` is asserted across all 49 isolated tables.
- **Small-Cell Suppression Auditing:**
  - All cohort skill aggregations must return `suppressed: true` for skill counts $< 5$.
  - Placement outcome analytics enforce an absolute threshold of $n \ge 30$ consented students per cell before rendering salary or placement percentiles.
- **Consent Expiration & Revocation Sweeps:**
  - Student data shares in `institutional_data_shares` automatically expire past `expires_at`.
  - Expired shares are excluded from all real-time queries; students retain the sovereign right to revoke consent instantly via `POST /api/v1/institutions/shares/{share_id}/revoke`.
