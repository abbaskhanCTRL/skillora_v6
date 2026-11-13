"""Open Integration Platform (Task L): adapter catalog, encrypted PAT vault, user import/export & signed webhooks."""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ml.taxonomy import taxonomy_service
from app.models.models import (
    AuditLog,
    CandidateProfile,
    ExternalIntegrationToken,
    PortfolioArtifact,
    User,
    WebhookDelivery,
    WebhookEndpoint,
)
from app.services.longitudinal_service import record_skill_history_event
from app.services.passport_service import build_skill_passport
from app.services.profile_service import ensure_tenant_rls, get_or_create_profile

INTEGRATION_CATALOG: List[Dict[str, Any]] = [
    {
        "provider": "github_public_api",
        "name": "GitHub Public Portfolio Reader",
        "category": "portfolio",
        "auth_mode": "public_keyless_or_optional_user_pat",
        "cost": "free",
        "status": "active",
        "description": "Imports public repository languages, topics, and descriptions via api.github.com; never touches private repos unless user supplies a PAT.",
    },
    {
        "provider": "remotive_public_jobs",
        "name": "Remotive Public Job Feed",
        "category": "market_data",
        "auth_mode": "none_keyless",
        "cost": "free",
        "status": "active",
        "description": "Free public software remote job postings adapter with source & date provenance.",
    },
    {
        "provider": "arbeitnow_public_jobs",
        "name": "Arbeitnow Public Job API",
        "category": "market_data",
        "auth_mode": "none_keyless",
        "cost": "free",
        "status": "active",
        "description": "Free public EU/remote job postings adapter with explicit regional disclosure.",
    },
    {
        "provider": "user_json_csv_bundle",
        "name": "Schema-Validated User Import / Export",
        "category": "portability",
        "auth_mode": "user_session_rbac",
        "cost": "free",
        "status": "active",
        "description": "Imports candidate-supplied skills/portfolio JSON cleanly marked data_provenance='user_imported'; exports portable Skillora bundle.",
    },
    {
        "provider": "signed_webhooks",
        "name": "HMAC-SHA256 Event Webhooks",
        "category": "automation",
        "auth_mode": "encrypted_hmac_secret",
        "cost": "free",
        "status": "active",
        "description": "Outbound webhooks signed with X-Skillora-Signature: t=<unix>,v1=<hmac_sha256> and tracked in webhook_deliveries.",
    },
]


def _validate_public_http_url(url: str) -> str:
    clean = url.strip()
    parsed = urlparse(clean)
    if parsed.scheme not in ("https", "http") or not parsed.netloc:
        raise ValueError("URL must be a valid http:// or https:// endpoint.")
    host = (parsed.hostname or "").lower()
    if host in ("169.254.169.254", "metadata.google.internal"):
        raise ValueError("Metadata endpoints are blocked for SSRF protection.")
    return clean[:512]


async def create_integration_token(
    db: AsyncSession,
    user: User,
    *,
    provider: str,
    label: str,
    token_plaintext: str,
    scopes: Optional[List[str]] = None,
) -> Dict[str, Any]:
    await ensure_tenant_rls(db, user.tenant_id)
    if len(token_plaintext.strip()) < 6:
        raise ValueError("Credential token appears too short.")
    row = ExternalIntegrationToken(
        tenant_id=user.tenant_id,
        user_id=user.id,
        provider=provider.strip().lower()[:60],
        label=label.strip()[:120],
        encrypted_token=token_plaintext.strip(),
        scopes=[str(s).strip() for s in (scopes or []) if str(s).strip()][:10],
        is_revoked=False,
    )
    db.add(row)
    await db.flush()
    db.add(
        AuditLog(
            tenant_id=user.tenant_id,
            user_id=user.id,
            action="INTEGRATION_TOKEN_STORED",
            resource_type="external_integration_token",
            resource_id=row.id,
        )
    )
    out = {
        "id": row.id,
        "provider": row.provider,
        "label": row.label,
        "scopes": row.scopes or [],
        "is_revoked": row.is_revoked,
        "token_preview": f"{token_plaintext.strip()[:4]}••••••••",
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }
    await db.commit()
    return out


async def list_integration_tokens(db: AsyncSession, user: User) -> List[Dict[str, Any]]:
    await ensure_tenant_rls(db, user.tenant_id)
    rows = (
        await db.execute(
            select(ExternalIntegrationToken)
            .where(ExternalIntegrationToken.tenant_id == user.tenant_id, ExternalIntegrationToken.user_id == user.id)
            .order_by(ExternalIntegrationToken.created_at.desc())
        )
    ).scalars().all()
    return [
        {
            "id": r.id,
            "provider": r.provider,
            "label": r.label,
            "scopes": r.scopes or [],
            "is_revoked": bool(r.is_revoked),
            "token_stored_encrypted": True,
            "revoked_at": r.revoked_at.isoformat() if r.revoked_at else None,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


async def revoke_integration_token(db: AsyncSession, user: User, token_id: str) -> Dict[str, Any]:
    await ensure_tenant_rls(db, user.tenant_id)
    row = (
        await db.execute(
            select(ExternalIntegrationToken).where(
                ExternalIntegrationToken.id == token_id,
                ExternalIntegrationToken.tenant_id == user.tenant_id,
                ExternalIntegrationToken.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if not row:
        raise LookupError("Integration token not found")
    now = datetime.now(timezone.utc)
    row.is_revoked = True
    row.revoked_at = now
    db.add(
        AuditLog(
            tenant_id=user.tenant_id,
            user_id=user.id,
            action="INTEGRATION_TOKEN_REVOKED",
            resource_type="external_integration_token",
            resource_id=row.id,
        )
    )
    await db.commit()
    return {"id": row.id, "is_revoked": True, "revoked_at": now.isoformat()}


async def import_user_portable_data(
    db: AsyncSession,
    user: User,
    *,
    skills: Optional[List[Dict[str, Any]]] = None,
    portfolio: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Validate and import tenant-scoped user-provided skills/portfolio items flagged data_provenance='user_imported'."""
    await ensure_tenant_rls(db, user.tenant_id)
    if not skills and not portfolio:
        raise ValueError("Provide 'skills' or 'portfolio' items to import.")

    profile = await get_or_create_profile(db, user)
    confirmed = list(profile.user_confirmed_skills or [])
    existing_cids = {str(s.get("canonical_skill_id") or "").lower() for s in confirmed if isinstance(s, dict)}
    imported_skills = 0
    for item in (skills or [])[:50]:
        s_name = str(item.get("skill_name") or "").strip()
        if not s_name:
            raise ValueError("Each imported skill entry must specify 'skill_name'.")
        norm = taxonomy_service.normalize_skill(item.get("canonical_skill_id") or s_name)
        cid = norm[0] if norm else s_name.lower()
        display = norm[1] if norm else s_name
        if cid not in existing_cids:
            confirmed.append({
                "canonical_skill_id": cid,
                "skill_name": display,
                "proficiency": item.get("proficiency"),
                "source": "user_imported",
                "notes": "Imported via external user bundle; uncertified self-supplied claim.",
            })
            existing_cids.add(cid)
            await record_skill_history_event(
                db,
                tenant_id=user.tenant_id,
                user_id=user.id,
                skill_name=display,
                canonical_skill_id=cid,
                event_type="skill_imported",
                source_type="user_imported",
                details={"data_provenance": "user_imported"},
            )
            imported_skills += 1
    profile.user_confirmed_skills = confirmed

    imported_portfolio = 0
    for p_item in (portfolio or [])[:20]:
        title = str(p_item.get("title") or "").strip()
        if not title:
            raise ValueError("Each imported portfolio entry must include 'title'.")
        art = PortfolioArtifact(
            tenant_id=user.tenant_id,
            user_id=user.id,
            source_type=str(p_item.get("source_type") or "portfolio_url")[:40],
            title=title[:200],
            url=(str(p_item.get("url"))[:512] if p_item.get("url") else None),
            contribution_role=p_item.get("contribution_role"),
            user_confirmed_contribution=False,
            metadata_json={"data_provenance": "user_imported"},
            inferred_skills=[],
            confirmed_skills=[],
            documentation_excerpt=p_item.get("summary"),
            shared_with_recruiters=False,
        )
        db.add(art)
        imported_portfolio += 1

    db.add(
        AuditLog(
            tenant_id=user.tenant_id,
            user_id=user.id,
            action="USER_PORTABLE_DATA_IMPORTED",
            resource_type="integration_import",
            resource_id=profile.id,
        )
    )
    await db.commit()
    return {
        "imported_skills": imported_skills,
        "imported_portfolio": imported_portfolio,
        "data_provenance": "user_imported",
    }


async def export_user_portable_bundle(db: AsyncSession, user: User) -> Dict[str, Any]:
    await ensure_tenant_rls(db, user.tenant_id)
    passport = await build_skill_passport(db, user)
    return {
        "export_version": "skillora-export-2.0",
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "raw_resume_excluded": True,
        "secrets_excluded": True,
        "passport": passport,
    }


def sign_webhook_payload(secret: str, payload_bytes: bytes, timestamp: int) -> str:
    msg = f"{timestamp}.".encode("utf-8") + payload_bytes
    sig = hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={sig}"


def verify_webhook_signature(secret: str, payload_bytes: bytes, signature_header: str, *, tolerance_seconds: int = 300, now_ts: Optional[int] = None) -> bool:
    try:
        parts = dict(p.split("=", 1) for p in signature_header.split(",") if "=" in p)
        ts = int(parts["t"])
        sig = parts["v1"]
    except Exception:
        return False
    ref = now_ts if now_ts is not None else int(time.time())
    if abs(ref - ts) > tolerance_seconds:
        return False
    expected = hmac.new(secret.encode("utf-8"), f"{ts}.".encode("utf-8") + payload_bytes, hashlib.sha256).hexdigest()
    return hmac.compare_digest(sig, expected)


async def create_webhook_endpoint(
    db: AsyncSession,
    user: User,
    *,
    url: str,
    events: List[str],
) -> Dict[str, Any]:
    await ensure_tenant_rls(db, user.tenant_id)
    clean_url = _validate_public_http_url(url)
    secret = f"whsec_{secrets.token_urlsafe(24)}"
    ep = WebhookEndpoint(
        tenant_id=user.tenant_id,
        user_id=user.id,
        url=clean_url,
        events=[str(e).strip() for e in (events or ["passport.exported", "plan.milestone_completed"])][:20],
        encrypted_secret=secret,
        is_active=True,
        secret_version=1,
    )
    db.add(ep)
    await db.flush()
    db.add(
        AuditLog(
            tenant_id=user.tenant_id,
            user_id=user.id,
            action="WEBHOOK_ENDPOINT_CREATED",
            resource_type="webhook_endpoint",
            resource_id=ep.id,
        )
    )
    out = {
        "id": ep.id,
        "url": ep.url,
        "events": ep.events or [],
        "is_active": ep.is_active,
        "secret_version": ep.secret_version,
        "signing_secret": secret,  # Returned only at creation/rotation
        "created_at": ep.created_at.isoformat() if ep.created_at else None,
    }
    await db.commit()
    return out


async def list_webhooks_and_deliveries(db: AsyncSession, user: User) -> Dict[str, Any]:
    await ensure_tenant_rls(db, user.tenant_id)
    eps = (
        await db.execute(
            select(WebhookEndpoint)
            .where(WebhookEndpoint.tenant_id == user.tenant_id, WebhookEndpoint.user_id == user.id)
            .order_by(WebhookEndpoint.created_at.desc())
        )
    ).scalars().all()
    dels = (
        await db.execute(
            select(WebhookDelivery)
            .where(WebhookDelivery.tenant_id == user.tenant_id, WebhookDelivery.user_id == user.id)
            .order_by(WebhookDelivery.created_at.desc())
            .limit(30)
        )
    ).scalars().all()
    return {
        "endpoints": [
            {
                "id": e.id,
                "url": e.url,
                "events": e.events or [],
                "is_active": bool(e.is_active),
                "secret_version": int(e.secret_version or 1),
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in eps
        ],
        "deliveries": [
            {
                "id": d.id,
                "endpoint_id": d.endpoint_id,
                "delivery_id": d.delivery_id,
                "event_type": d.event_type,
                "signature_header": d.signature_header,
                "status": d.status,
                "attempts": int(d.attempts or 1),
                "response_code": d.response_code,
                "created_at": d.created_at.isoformat() if d.created_at else None,
            }
            for d in dels
        ],
    }


async def rotate_webhook_secret(db: AsyncSession, user: User, endpoint_id: str) -> Dict[str, Any]:
    await ensure_tenant_rls(db, user.tenant_id)
    ep = (
        await db.execute(
            select(WebhookEndpoint).where(
                WebhookEndpoint.id == endpoint_id,
                WebhookEndpoint.tenant_id == user.tenant_id,
                WebhookEndpoint.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if not ep:
        raise LookupError("Webhook endpoint not found")
    new_sec = f"whsec_{secrets.token_urlsafe(24)}"
    ep.encrypted_secret = new_sec
    ep.secret_version = int(ep.secret_version or 1) + 1
    ep.updated_at = datetime.now(timezone.utc)
    out = {"id": ep.id, "secret_version": ep.secret_version, "signing_secret": new_sec}
    await db.commit()
    return out


async def dispatch_webhook_event(
    db: AsyncSession,
    user: User,
    endpoint_id: str,
    *,
    event_type: str,
    payload: Optional[Dict[str, Any]] = None,
    deliver_http: bool = False,
) -> Dict[str, Any]:
    """Create replay-protected, HMAC-signed webhook delivery and optionally POST with timeout."""
    await ensure_tenant_rls(db, user.tenant_id)
    ep = (
        await db.execute(
            select(WebhookEndpoint).where(
                WebhookEndpoint.id == endpoint_id,
                WebhookEndpoint.tenant_id == user.tenant_id,
                WebhookEndpoint.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if not ep:
        raise LookupError("Webhook endpoint not found")
    if not ep.is_active:
        raise ValueError("Webhook endpoint is disabled")

    delivery_id = f"del_{uuid.uuid4().hex[:20]}"
    ts = int(time.time())
    body = {
        "delivery_id": delivery_id,
        "event_type": event_type,
        "timestamp": ts,
        "data": payload or {"sample": True},
    }
    raw_bytes = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    sig_hdr = sign_webhook_payload(str(ep.encrypted_secret), raw_bytes, ts)

    status_out = "recorded"
    resp_code = None
    if deliver_http:
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                r = await client.post(
                    ep.url,
                    content=raw_bytes,
                    headers={
                        "Content-Type": "application/json",
                        "X-Skillora-Signature": sig_hdr,
                        "X-Skillora-Delivery": delivery_id,
                    },
                )
                resp_code = r.status_code
                status_out = "delivered" if r.status_code < 400 else "failed_retrying"
        except Exception:
            status_out = "failed_retrying"

    deliv = WebhookDelivery(
        tenant_id=user.tenant_id,
        user_id=user.id,
        endpoint_id=ep.id,
        delivery_id=delivery_id,
        event_type=event_type,
        payload_json=body,
        signature_header=sig_hdr,
        status=status_out,
        attempts=1,
        response_code=resp_code,
    )
    db.add(deliv)
    await db.flush()
    out = {
        "id": deliv.id,
        "delivery_id": delivery_id,
        "event_type": event_type,
        "signature_header": sig_hdr,
        "payload_json": body,
        "status": status_out,
        "response_code": resp_code,
    }
    await db.commit()
    return out
