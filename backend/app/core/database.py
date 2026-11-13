import os
import sys
import asyncio

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from typing import AsyncGenerator, Generator, Optional, Tuple
import re
from urllib.parse import urlparse
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from app.core.config import settings

Base = declarative_base()

# Master Prompt Section 1: PostgreSQL 16+ with psycopg v3 (postgresql+psycopg://)
# SQLite is strictly PROHIBITED everywhere.
db_url = settings.DATABASE_URL
if db_url.strip().lower().startswith("sqlite") or not db_url.strip().lower().startswith("postgresql"):  # prohibit SQLite
    raise RuntimeError("Invalid DATABASE_URL: PostgreSQL is required; SQLite is prohibited.")

if "psycopg2" in db_url:
    normalized_url = db_url.replace("postgresql+psycopg2://", "postgresql+psycopg://", 1)
elif "asyncpg" in db_url:
    normalized_url = db_url.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)
elif db_url.startswith("postgresql://"):
    normalized_url = db_url.replace("postgresql://", "postgresql+psycopg://", 1)
else:
    normalized_url = db_url

async_db_url = normalized_url
sync_db_url = normalized_url

sync_connect_args = {"connect_timeout": settings.DB_CONNECT_TIMEOUT}
async_connect_args = {
    "prepare_threshold": None,
    "connect_timeout": settings.DB_CONNECT_TIMEOUT,
}

sync_engine = create_engine(
    sync_db_url,
    connect_args=sync_connect_args,
    pool_size=settings.DB_POOL_SIZE,
    max_overflow=settings.DB_MAX_OVERFLOW,
    pool_timeout=settings.DB_CONNECT_TIMEOUT,
    pool_recycle=300,
    pool_pre_ping=True,
)
async_engine = create_async_engine(
    async_db_url,
    connect_args=async_connect_args,
    pool_size=settings.DB_POOL_SIZE,
    max_overflow=settings.DB_MAX_OVERFLOW,
    pool_timeout=settings.DB_CONNECT_TIMEOUT,
    pool_recycle=300,
    pool_pre_ping=True,
)

def _clear_tenant_guc_on_checkin(dbapi_conn, connection_record) -> None:
    """Guarantee pooled connections never retain app.current_tenant across requests."""
    try:
        cur = dbapi_conn.cursor()
        try:
            cur.execute("SELECT set_config('app.current_tenant', '', false)")
        finally:
            cur.close()
        if not dbapi_conn.autocommit:
            dbapi_conn.commit()
    except Exception:
        try:
            dbapi_conn.rollback()
        except Exception as rb_exc:
            import structlog
            structlog.get_logger().debug("pool_checkin_rollback_ignored", error=str(rb_exc))


event.listen(sync_engine, "checkin", _clear_tenant_guc_on_checkin)


SyncSessionLocal = sessionmaker(
    bind=sync_engine,
    autocommit=False,
    autoflush=False,
)

AsyncSessionLocal = async_sessionmaker(
    bind=async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)

def get_db_sync() -> Generator[Session, None, None]:
    """Synchronous session generator."""
    db = SyncSessionLocal()
    try:
        yield db
    finally:
        db.close()

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI async dependency yielding AsyncSession and always scrubbing app.current_tenant on teardown."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            try:
                await session.execute(text("SELECT set_config('app.current_tenant', '', false)"))
                await session.commit()
            except Exception as cleanup_exc:
                try:
                    await session.rollback()
                except Exception as rb_exc:
                    import structlog
                    structlog.get_logger().debug("session_cleanup_rollback_ignored", error=str(rb_exc))
            await session.close()

def set_tenant_context(session: Session, tenant_id: str) -> None:
    """Set transaction-scoped tenant for multi-tenant isolation."""
    try:
        session.execute(
            text("SELECT set_config('app.current_tenant', :tid, true)"),
            {"tid": str(tenant_id)},
        )
    except Exception as exc:
        import structlog
        structlog.get_logger().warning("set_tenant_context_failed", tenant_id=tenant_id, error=str(exc))


def sanitize_db_error(exc: BaseException) -> str:
    """Redact credentials and connection URIs before returning/logging DB readiness errors."""
    msg = str(exc) or exc.__class__.__name__
    try:
        parsed = urlparse(settings.DATABASE_URL.replace("+psycopg", ""))
        if parsed.password:
            msg = msg.replace(parsed.password, "***")
    except ValueError:
        pass
    msg = re.sub(r"postgresql(?:\+\w+)?://[^\s'\"]+", "postgresql://***", msg, flags=re.I)
    lower = msg.lower()
    if "password authentication failed" in lower or "fe_sendauth" in lower:
        return "PostgreSQL authentication failed for configured role"
    if "timeout" in lower or "timed out" in lower:
        return "PostgreSQL connection timed out"
    if "connection refused" in lower or "could not connect" in lower:
        return "PostgreSQL server unreachable"
    return msg.splitlines()[0][:200]


async def check_database_readiness(timeout_seconds: Optional[float] = None) -> Tuple[bool, str]:
    """Bounded async readiness probe (prohibits SQLite fallback and never leaks DSNs)."""
    timeout = float(timeout_seconds or settings.DB_CONNECT_TIMEOUT)
    try:
        async def _probe():
            async with async_engine.connect() as conn:
                await conn.execute(text("SELECT 1"))

        await asyncio.wait_for(_probe(), timeout=timeout)
        return True, "connected"
    except asyncio.TimeoutError:
        return False, f"PostgreSQL connection timed out after {timeout:.0f}s"
    except Exception as exc:
        return False, sanitize_db_error(exc)

