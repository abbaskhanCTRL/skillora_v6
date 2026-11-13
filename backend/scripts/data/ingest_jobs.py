"""CLI for repeatable, idempotent free job ingestion into PostgreSQL.

Supports persisted local historical CSV (`local_csv`), persisted sample JSON (`sample_json`),
and optional free public APIs (`remotive`, `arbeitnow`). Never fabricates salaries or defaults.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parents[2]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import settings
from app.services.job_ingestion import (
    ArbeitnowFeedAdapter,
    LocalCsvJobAdapter,
    LocalSampleJsonAdapter,
    RemotiveFeedAdapter,
    persist_ingested_jobs,
)


def _resolve_ingest_dsn() -> str:
    dsn = (
        os.environ.get("INGEST_DATABASE_URL")
        or os.environ.get("ALEMBIC_DATABASE_URL")
        or settings.DATABASE_URL
    )
    if dsn.startswith("postgresql://"):
        dsn = dsn.replace("postgresql://", "postgresql+psycopg://", 1)
    return dsn


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest free real/local job postings into PostgreSQL.")
    parser.add_argument(
        "--source",
        choices=["local_csv", "sample_json", "all-local", "remotive", "arbeitnow", "all"],
        default="all-local",
        help="Ingestion source adapter(s) to run.",
    )
    parser.add_argument("--limit", type=int, default=250, help="Max postings per source (0 = unlimited).")
    parser.add_argument("--dry-run", action="store_true", help="Fetch and normalize without writing to DB.")
    args = parser.parse_args()

    limit = args.limit if args.limit and args.limit > 0 else None
    payloads = []
    source_counts = {}
    warnings = []

    if args.source in ("local_csv", "all-local", "all"):
        rows = LocalCsvJobAdapter().fetch(limit=limit)
        source_counts["local_csv"] = len(rows)
        payloads.extend(rows)

    if args.source in ("sample_json", "all-local", "all"):
        rows = LocalSampleJsonAdapter().fetch(limit=limit)
        source_counts["sample_json"] = len(rows)
        payloads.extend(rows)

    if args.source in ("remotive", "all"):
        try:
            rows = RemotiveFeedAdapter().fetch(limit=limit or 50)
            source_counts["remotive"] = len(rows)
            payloads.extend(rows)
        except Exception as exc:
            warnings.append(f"remotive skipped: {exc}")

    if args.source in ("arbeitnow", "all"):
        try:
            rows = ArbeitnowFeedAdapter().fetch(limit=limit or 50)
            source_counts["arbeitnow"] = len(rows)
            payloads.extend(rows)
        except Exception as exc:
            warnings.append(f"arbeitnow skipped: {exc}")

    if args.dry_run:
        print(json.dumps({"dry_run": True, "source_counts": source_counts, "total": len(payloads), "warnings": warnings}, indent=2))
        return 0

    engine = create_engine(_resolve_ingest_dsn(), pool_pre_ping=True)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    try:
        with SessionLocal() as db:
            summary = persist_ingested_jobs(db, payloads)
    finally:
        engine.dispose()

    print(json.dumps({"source_counts": source_counts, "persist": summary, "warnings": warnings}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

