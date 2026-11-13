"""
Backfills pgvector(384) embeddings on existing Job records using local all-MiniLM-L6-v2.
Run using owner credentials (`ALEMBIC_DATABASE_URL` or owner `DATABASE_URL`) so public/all rows can be updated safely.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker, selectinload

from app.ml.embeddings import embedding_mode, get_text_embeddings_batch
from app.models.models import Job


def backfill_embeddings(batch_size: int = 64) -> int:
    dsn = os.environ.get("ALEMBIC_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not dsn:
        from app.core.config import settings
        dsn = settings.DATABASE_URL
    if dsn.startswith("postgresql://"):
        dsn = dsn.replace("postgresql://", "postgresql+psycopg://", 1)

    engine = create_engine(dsn)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    updated = 0
    mode = embedding_mode()
    print(f"[Backfill] Using embedding mode: {mode}")

    with SessionLocal() as db:
        jobs = (
            db.execute(
                select(Job)
                .where(Job.embedding.is_(None))
                .options(selectinload(Job.requirements))
            )
            .scalars()
            .all()
        )
        print(f"[Backfill] Found {len(jobs)} jobs missing vector(384) embeddings.")
        for start in range(0, len(jobs), batch_size):
            chunk = jobs[start : start + batch_size]
            texts = [
                f"{j.title} {j.company or ''} {' '.join(r.skill_name for r in j.requirements)} {(j.description or '')[:500]}"
                for j in chunk
            ]
            vecs, used_mode = get_text_embeddings_batch(texts)
            mode = used_mode
            for j, vec in zip(chunk, vecs):
                j.embedding = vec
                updated += 1
            db.commit()
        print(f"[Backfill] Updated {updated} job embeddings (mode={mode}).")

    engine.dispose()
    return updated


if __name__ == "__main__":
    backfill_embeddings()

