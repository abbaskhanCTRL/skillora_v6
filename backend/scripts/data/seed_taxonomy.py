"""Repeatable CLI to validate, seed, and verify Skillora taxonomy data in PostgreSQL."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings  # noqa: E402
from app.ml.taxonomy import (  # noqa: E402
    DEFAULT_TAXONOMY_PATH,
    seed_taxonomy_sync,
    verify_taxonomy_sync,
)


def _normalize_sync_dsn(raw: str) -> str:
    if raw.startswith("postgresql://"):
        return raw.replace("postgresql://", "postgresql+psycopg://", 1)
    if "asyncpg" in raw:
        return raw.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)
    return raw


def main() -> int:
    ap = argparse.ArgumentParser(description="Seed and verify Skillora canonical skill taxonomy in PostgreSQL.")
    ap.add_argument("--taxonomy", default=str(DEFAULT_TAXONOMY_PATH), help="Path to skills.json")
    ap.add_argument("--verify", action="store_true", help="Verify only without mutating PostgreSQL")
    ap.add_argument("--no-prune", action="store_true", help="Keep extra rows not present in skills.json")
    args = ap.parse_args()

    dsn = _normalize_sync_dsn(
        os.environ.get("ALEMBIC_DATABASE_URL")
        or os.environ.get("DATABASE_URL")
        or settings.DATABASE_URL
    )
    engine = create_engine(dsn, pool_pre_ping=True, connect_args={"connect_timeout": settings.DB_CONNECT_TIMEOUT})
    SessionLocal = sessionmaker(bind=engine)
    tax_path = Path(args.taxonomy)

    with SessionLocal() as session:
        if args.verify:
            result = verify_taxonomy_sync(session, taxonomy_path=tax_path)
            print(json.dumps(result, indent=2))
            return 0 if result["verified"] else 1

        seed_res = seed_taxonomy_sync(session, taxonomy_path=tax_path, prune=not args.no_prune)
        verify_res = verify_taxonomy_sync(session, taxonomy_path=tax_path)
        print(json.dumps({"seed": seed_res, "verify": verify_res}, indent=2))
        return 0 if verify_res["verified"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

