# SKILLORA V6 — Zero-Cost Integration Catalogue & Signed Webhooks Specification

> **Module:** Integrations & Webhook Engine (`app/services/integrations_service.py`, `app/api/v1/integrations.py`)  
> **Version:** 1.0.0 (Phase 6 Final Release)  
> **Status:** Fully Tested (`test_phase6_intelligence.py` PASS, E13 Eval PASS)

---

## 1. Zero-Cost Integration Philosophy

In strict compliance with Absolute Rule 3 (No Paid External APIs), SKILLORA V6 achieves extensive ecosystem connectivity using exclusively **zero-cost, open, keyless, or self-hosted integration mechanisms**.

No feature requires commercial subscriptions, paywalled developer portals, or recurring per-request API fees.

```mermaid
flowchart TD
    subgraph SkilloraCore["Skillora Core System"]
        Vault["Encrypted Secret Vault (AES-256)"]
        WebhookEngine["Signed Webhook Dispatcher"]
        PortfolioParser["Public Repository Parser"]
    end

    subgraph Adapters["Zero-Cost Adapters"]
        A1["Open LMS Adapter (Moodle / LTI)"]
        A2["RSS / Public Job Feeds (Remotive / Arbeitnow)"]
        A3["Public Portfolio & GitHub Adapter"]
    end

    subgraph ExternalEcosystem["External Receivers"]
        E1["Candidate Personal Webhooks"]
        E2["Institutional LMS / Portals"]
        E3["Public Git Repositories"]
    end

    Vault --> WebhookEngine
    WebhookEngine -->|Signed HMAC-SHA256| E1
    WebhookEngine -->|Signed Event Dispatch| E2
    PortfolioParser <-->|Zero-Auth Public HTTP| E3
    SkilloraCore <--> Adapters
```

---

## 2. Integrated Zero-Cost Adapters

| Adapter Name | Protocol / Format | Authentication | Target Assets | Zero-Cost Mechanism |
|---|---|---|---|---|
| **Free LMS Adapter** | REST / Open LTI / JSON-LD | Bearer Token (Local) | Course progress, module completion | Connects to self-hosted Moodle or local Open edX instances |
| **RSS Job Feed Monitor** | XML / RSS 2.0 / JSON Feed | None (Public Keyless) | Remote software engineering job postings | Ingests from Remotive and Arbeitnow public feeds |
| **Public Portfolio Parser** | HTTPS / Git Tree API | Optional Personal Token / Keyless Public | Public repository commits, languages, topics | Queries public GitHub and GitLab metadata endpoints without paid quotas |
| **Open Resources Engine** | Structured Open Directory | None (Public Domain) | Foundational courseware (MIT OCW, Khan, MDN) | Static curated directory with zero API gate |

---

## 3. Cryptographic Secret Vault (`app/core/crypto.py`)

All third-party integration secrets, API keys, and webhook signing keys are encrypted at rest before writing to PostgreSQL:

### 3.1 Encryption Mechanism
- **Algorithm:** AES-256-GCM symmetric encryption using `settings.APP_PII_KEY`.
- **Envelope:** Base64-encoded payload containing a 12-byte initialization vector (IV), ciphertext, and 16-byte authentication tag.
- **Helper Functions:** `encrypt_vault_secret(plaintext: str) -> str` and `decrypt_vault_secret(encrypted_text: str) -> str`.
- **Database Table:** `external_integration_tokens` under PostgreSQL 16 `FORCE ROW LEVEL SECURITY`.

---

## 4. Signed Outbound Webhooks Specification

Skillora delivers outbound HTTP webhook notifications when key career intelligence events occur (e.g. `analysis.completed`, `milestone.achieved`, `evidence.conflict_detected`).

### 4.1 Security Headers
Every outbound delivery includes two mandatory security headers:
1. `X-Skillora-Signature: sha256=<hex_digest>`
   - Formed by computing HMAC-SHA256 over `<timestamp>.<raw_json_body>` using the configured shared secret.
2. `X-Skillora-Timestamp: <iso8601_utc_string>`
   - The exact UTC timestamp when the request was initiated.

### 4.2 Replay Attack Protection
Receiving endpoints MUST verify that:
$$|t_{\text{current}} - t_{\text{request}}| \le 300 \text{ seconds}$$
Requests with timestamps older than 5 minutes or in the future by more than 5 minutes MUST be rejected immediately (`401 Unauthorized`).

### 4.3 Exponential Backoff & Retry Policy
If an external endpoint returns a non-2xx status or times out:
1. Attempt 1: Immediate dispatch ($t = 0$).
2. Attempt 2: Retry after $2^1 \times 1\text{s} = 2\text{s}$.
3. Attempt 3: Retry after $2^2 \times 1\text{s} = 4\text{s}$.
4. If Attempt 3 fails, the delivery is marked as `FAILED` in `webhook_delivery_logs` and quarantined for administrative inspection.

---

## 5. Database Schema

```sql
-- Class C FORCE ROW LEVEL SECURITY table
CREATE TABLE external_integration_tokens (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL,
    user_id UUID NOT NULL,
    provider_name VARCHAR(64) NOT NULL,
    encrypted_secret TEXT NOT NULL,
    scopes JSONB NOT NULL DEFAULT '[]'::jsonb,
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- System Operational Table
CREATE TABLE webhook_delivery_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    endpoint_url TEXT NOT NULL,
    event_type VARCHAR(64) NOT NULL,
    signature_header TEXT NOT NULL,
    payload_digest VARCHAR(64) NOT NULL,
    status_code INT,
    attempt_count INT NOT NULL DEFAULT 1,
    duration_ms FLOAT NOT NULL,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

---

## 6. API Reference

- **`GET /api/v1/integrations/adapters`:**
  - Lists supported zero-cost adapters and configuration parameters.
- **`POST /api/v1/integrations/tokens`:**
  - Saves an encrypted credential or webhook shared secret in the vault.
- **`POST /api/v1/integrations/webhooks/deliver`:**
  - Dispatches a signed webhook payload to a registered endpoint with retry handling.
- **`GET /api/v1/integrations/webhooks/logs`:**
  - Returns historical delivery attempts, latency, and status codes.

