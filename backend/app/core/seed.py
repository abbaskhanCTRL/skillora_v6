import os
import structlog
from sqlalchemy import text
from app.core.config import settings
from app.core.database import sync_engine
from app.core.pii import get_pii_encryption_key
from app.core.security import hash_password, compute_blind_index

logger = structlog.get_logger(__name__)

DEMO_ACCOUNT_TEMPLATES = [
    {
        "tenant_id": "tenant-demo-01",
        "tenant_name": "[SYNTHETIC DEMO] Alex Morgan Workspace",
        "user_id": "user-demo-01",
        "email": "demo@skillora.ai",
        "password_env": "DEMO_CANDIDATE_PASSWORD",
        "role": "candidate",
    },
    {
        "tenant_id": "tenant-recruiter-01",
        "tenant_name": "[SYNTHETIC DEMO] Talent Acquisition Team",
        "user_id": "user-recruiter-01",
        "email": "recruiter@skillora.ai",
        "password_env": "DEMO_RECRUITER_PASSWORD",
        "role": "recruiter",
    },
    {
        "tenant_id": "tenant-admin-01",
        "tenant_name": "[SYNTHETIC DEMO] Skillora Administration",
        "user_id": "user-admin-01",
        "email": "admin@skillora.ai",
        "password_env": "DEMO_ADMIN_PASSWORD",
        "role": "admin",
    },
]


def seed_demo_accounts() -> None:
    """
    Opt-in synthetic demo data seeding.
    Disabled by default (`SEED_DEMO_DATA=false`). Never runs in production and never
    creates admin accounts unless `SEED_DEMO_ADMIN=true` and `DEMO_ADMIN_PASSWORD` are set.
    """
    if not settings.SEED_DEMO_DATA:
        logger.info("seed_demo_accounts_disabled", reason="SEED_DEMO_DATA is false")
        return

    if settings.ENVIRONMENT.lower() not in {"development", "dev", "local", "test"}:
        logger.warning(
            "seed_demo_accounts_blocked_non_dev",
            environment=settings.ENVIRONMENT,
        )
        return

    try:
        with sync_engine.begin() as conn:
            for acc in DEMO_ACCOUNT_TEMPLATES:
                if acc["role"] == "admin" and not settings.SEED_DEMO_ADMIN:
                    logger.info("seed_demo_admin_skipped", reason="SEED_DEMO_ADMIN is false")
                    continue

                raw_pwd = os.environ.get(acc["password_env"])
                if not raw_pwd:
                    logger.warning(
                        "seed_demo_account_skipped_no_password",
                        role=acc["role"],
                        required_env=acc["password_env"],
                        synthetic=True,
                    )
                    continue

                bidx = compute_blind_index(acc["email"])
                res = conn.execute(
                    text("SELECT id FROM users WHERE email_blind_index = :idx"),
                    {"idx": bidx}
                )
                if not res.fetchone():
                    conn.execute(
                        text("INSERT INTO tenants (id, name, created_at) VALUES (:tid, :tname, NOW()) ON CONFLICT (id) DO NOTHING"),
                        {"tid": acc["tenant_id"], "tname": acc["tenant_name"]}
                    )
                    conn.execute(
                        text("SELECT set_config('app.current_tenant', :tid, true)"),
                        {"tid": acc["tenant_id"]}
                    )
                    pwd_hash = hash_password(raw_pwd)
                    pii_key = get_pii_encryption_key()
                    conn.execute(
                        text("""
                            INSERT INTO users (id, tenant_id, email, email_blind_index, password_hash, role, is_active, created_at)
                            VALUES (
                                :uid,
                                :tid,
                                encode(pgp_sym_encrypt(:email, :pii_key, 'cipher-algo=aes256'), 'hex'),
                                :bidx,
                                :pwd,
                                :role,
                                true,
                                NOW()
                            )
                            ON CONFLICT (id) DO NOTHING
                        """),
                        {
                            "uid": acc["user_id"],
                            "tid": acc["tenant_id"],
                            "email": acc["email"],
                            "pii_key": pii_key,
                            "bidx": bidx,
                            "pwd": pwd_hash,
                            "role": acc["role"],
                        }
                    )
                    logger.info(
                        "seeded_synthetic_demo_account",
                        user_id=acc["user_id"],
                        role=acc["role"],
                        synthetic=True,
                    )
    except Exception as exc:
        logger.error("seed_demo_accounts_failed", reason=exc.__class__.__name__)
