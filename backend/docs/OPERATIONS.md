# Skillora Operations, Backup, & Key Rotation Runbook
**Document Version:** 1.0.0 (October 2026)

---

## 1. Database Backup & Restore Procedure

### PostgreSQL Native Backup
To produce an encrypted, tenant-preserving database dump:
```powershell
& "C:\Program Files\PostgreSQL\18\bin\pg_dump.exe" -h 127.0.0.1 -p 5433 -U skillora_owner -d skillora_v5 -F c -b -v -f "skillora_backup_$(Get-Date -Format 'yyyyMMdd_HHmmss').dump"
```

### PostgreSQL Native Restore
```powershell
& "C:\Program Files\PostgreSQL\18\bin\pg_restore.exe" -h 127.0.0.1 -p 5433 -U skillora_owner -d skillora_v5 -v -c "skillora_backup.dump"
```

---

## 2. PII Symmetric Encryption Key Rotation
When rotating `app.pii_key`:
1. Generate a new 256-bit cryptographically secure key:
   ```python
   import secrets; print(secrets.token_hex(32))
   ```
2. Execute the re-encryption rotation script:
   ```powershell
   python scripts/rotate_pii_key.py --old-key <OLD_KEY> --new-key <NEW_KEY>
   ```
3. Update environment secrets in HashiCorp Vault or `.env` and restart service workers.

---

## 3. Prometheus & Telemetry Monitoring
- Liveness Probe: `GET /health/live` (HTTP 200)
- Readiness Probe: `GET /health/ready` (HTTP 200 checks DB, storage, and models)
- Prometheus Telemetry: `GET /metrics`
- Sentry Error Tracking: Integrated in `app/core/exceptions.py`.

