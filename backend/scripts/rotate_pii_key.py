"""
PII Symmetric Key Rotation Script
Rotates encrypted candidate PII columns (email, resume raw_text, outcome comment)
from an old AES-256 symmetric key to a new AES-256 symmetric key using pgcrypto.

Usage:
  OLD_PII_KEY=... NEW_PII_KEY=... DATABASE_URL=postgresql+psycopg://... python scripts/rotate_pii_key.py
  python scripts/rotate_pii_key.py --old-key <OLD_KEY> --new-key <NEW_KEY> --database-url <URL>
"""
import argparse
import os
import sys
from pathlib import Path
from typing import Optional
import psycopg

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))


def _resolve_dsn(database_url: Optional[str]) -> str:
    raw = database_url or os.environ.get("DATABASE_URL") or ""
    if not raw.strip():
        raise RuntimeError(
            "DATABASE_URL is required (pass --database-url or set DATABASE_URL). Refusing hardcoded credentials."
        )
    if raw.startswith("sqlite"):
        raise RuntimeError("SQLite is prohibited; PostgreSQL DSN required.")
    return raw.replace("postgresql+psycopg://", "postgresql://", 1).replace(
        "postgresql+asyncpg://", "postgresql://", 1
    ).replace("postgresql+psycopg2://", "postgresql://", 1)


def rotate_keys(old_key: str, new_key: str, database_url: Optional[str] = None) -> None:
    if not old_key or not new_key:
        raise ValueError("Both old_key and new_key must be non-empty.")
    if old_key == new_key:
        raise ValueError("new_key must differ from old_key.")

    dsn = _resolve_dsn(database_url)
    print("[PII Key Rotation] Initializing batched key rotation sequence...")
    conn = psycopg.connect(dsn, connect_timeout=10)
    conn.autocommit = False
    try:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE users
                SET email = encode(pgp_sym_encrypt(
                    pgp_sym_decrypt(decode(email, 'hex'), %(old)s),
                    %(new)s,
                    'cipher-algo=aes256'
                ), 'hex')
                WHERE email ~ '^[0-9a-fA-F]+$' AND length(email) > 64;
            """, {"old": old_key, "new": new_key})
            users_count = cur.rowcount

            cur.execute("""
                UPDATE resumes
                SET raw_text = encode(pgp_sym_encrypt(
                    pgp_sym_decrypt(decode(raw_text, 'hex'), %(old)s),
                    %(new)s,
                    'cipher-algo=aes256'
                ), 'hex')
                WHERE raw_text ~ '^[0-9a-fA-F]+$' AND length(raw_text) > 64;
            """, {"old": old_key, "new": new_key})
            resumes_count = cur.rowcount

            cur.execute("""
                UPDATE outcomes
                SET comment = encode(pgp_sym_encrypt(
                    pgp_sym_decrypt(decode(comment, 'hex'), %(old)s),
                    %(new)s,
                    'cipher-algo=aes256'
                ), 'hex')
                WHERE comment IS NOT NULL AND comment ~ '^[0-9a-fA-F]+$' AND length(comment) > 64;
            """, {"old": old_key, "new": new_key})
            outcomes_count = cur.rowcount

        conn.commit()
        print(
            f"[PII Key Rotation] SUCCESS: Re-keyed {users_count} users, "
            f"{resumes_count} resumes, {outcomes_count} outcomes."
        )
    except Exception as exc:
        conn.rollback()
        print(f"[PII Key Rotation] FAILED: Rolling back. Error: {exc}")
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Rotate pgcrypto PII encryption key")
    parser.add_argument("--old-key", default=os.environ.get("OLD_PII_KEY"), help="Current active AES-256 key")
    parser.add_argument("--new-key", default=os.environ.get("NEW_PII_KEY"), help="Target AES-256 key")
    parser.add_argument("--database-url", default=None, help="Owner/migrator PostgreSQL DSN")
    args = parser.parse_args()
    if not args.old_key or not args.new_key:
        parser.error("--old-key/--new-key (or OLD_PII_KEY/NEW_PII_KEY env vars) are required.")
    rotate_keys(args.old_key, args.new_key, args.database_url)
