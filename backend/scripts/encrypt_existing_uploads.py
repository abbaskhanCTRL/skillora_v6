"""One-time / idempotent backfill to encrypt any pre-Phase-4 plaintext files in backend/uploads/."""

import asyncio
import hashlib
import os
import sys
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.core.pii import _FILE_MAGIC, decrypt_file_bytes, secure_delete_file, write_encrypted_file


async def main() -> None:
    uploads_dir = Path(settings.BACKEND_DIR) / "uploads"
    if not uploads_dir.exists():
        print("uploads directory does not exist; nothing to migrate")
        return

    env = dotenv_values(Path(settings.BACKEND_DIR) / ".env")
    pg_password = os.environ.get("POSTGRES_PASSWORD") or env.get("POSTGRES_PASSWORD", "")
    db_url = os.environ.get("ALEMBIC_DATABASE_URL") or (
        f"postgresql+asyncpg://skillora_owner:{pg_password}@127.0.0.1:5433/skillora_v5"
    )
    if db_url.startswith("postgresql://"):
        db_url = db_url.replace("postgresql://", "postgresql+asyncpg://", 1)

    engine = create_async_engine(db_url, echo=False)
    encrypted_count = 0
    db_updated = 0

    try:
        async with engine.begin() as conn:
            res = await conn.execute(text("SELECT id, file_path FROM resumes"))
            rows = res.fetchall()
            path_to_ids: dict[str, list[str]] = {}
            for rid, fpath in rows:
                if fpath:
                    path_to_ids.setdefault(os.path.normpath(str(fpath)), []).append(str(rid))

            for file_path in sorted(uploads_dir.iterdir()):
                if not file_path.is_file() or file_path.name.startswith("."):
                    continue
                if file_path.name.endswith(".enc"):
                    continue

                raw_bytes = file_path.read_bytes()
                if raw_bytes.startswith(_FILE_MAGIC):
                    continue

                enc_path = Path(f"{file_path}.enc")
                write_encrypted_file(str(enc_path), raw_bytes)
                decrypted = decrypt_file_bytes(enc_path.read_bytes())
                if hashlib.sha256(decrypted).hexdigest() != hashlib.sha256(raw_bytes).hexdigest():
                    raise RuntimeError(f"Round-trip verification failed for {file_path.name}")

                norm_old = os.path.normpath(str(file_path))
                for rid in path_to_ids.get(norm_old, []):
                    await conn.execute(
                        text("UPDATE resumes SET file_path = :new_path WHERE id = :rid"),
                        {"new_path": str(enc_path), "rid": rid},
                    )
                    db_updated += 1

                secure_delete_file(str(file_path))
                encrypted_count += 1

            # Also update any DB paths pointing to old unencrypted names whose .enc already existed
            for old_norm, rids in path_to_ids.items():
                if not old_norm.endswith(".enc") and Path(f"{old_norm}.enc").exists():
                    for rid in rids:
                        await conn.execute(
                            text("UPDATE resumes SET file_path = :new_path WHERE id = :rid"),
                            {"new_path": f"{old_norm}.enc", "rid": rid},
                        )
                        db_updated += 1
    finally:
        await engine.dispose()

    remaining_plain = [
        p.name for p in uploads_dir.iterdir()
        if p.is_file() and not p.name.startswith(".") and not p.name.endswith(".enc")
    ]
    print(
        f"Encrypted {encrypted_count} legacy upload files; updated {db_updated} resume DB paths; "
        f"remaining plaintext files: {len(remaining_plain)}"
    )


if __name__ == "__main__":
    asyncio.run(main())
