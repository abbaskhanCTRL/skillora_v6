import os
import time
from fastapi import APIRouter, Response, status
from app.core.config import settings
from app.core.database import check_database_readiness
from app.core.observability import render_extra_prometheus_lines

router = APIRouter(tags=["Health"])

_START_TIME = time.time()

@router.get("/health/live")
async def health_live():
    return {
        "status": "alive",
        "app": settings.APP_NAME,
        "version": settings.VERSION,
        "uptime_seconds": round(time.time() - _START_TIME, 2),
    }

@router.get("/health/ready")
async def health_ready(response: Response):
    checks = {
        "database": "unknown",
        "storage": "unknown",
        "model": "all-MiniLM-L6-v2 (lazy_ready)",
        "scoring_version": settings.SCORING_VERSION,
    }
    healthy = True

    # 1. Bounded active database ping (sanitized, prohibit SQLite fallback)
    db_ok, db_msg = await check_database_readiness(timeout_seconds=settings.DB_CONNECT_TIMEOUT)
    if db_ok:
        checks["database"] = "connected"
    else:
        checks["database"] = f"disconnected: {db_msg}"
        healthy = False

    # 2. Real storage directory check
    upload_dir = os.path.join(settings.BACKEND_DIR, "uploads")
    if os.path.exists(upload_dir) and os.access(upload_dir, os.W_OK):
        checks["storage"] = "ready"
    else:
        checks["storage"] = "unwritable"
        healthy = False

    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "status": "unhealthy",
            "checks": checks,
        }

    return {
        "status": "ready",
        "checks": checks,
    }

@router.get("/metrics")
async def prometheus_metrics():
    """Prometheus exposition metrics."""
    uptime = time.time() - _START_TIME
    db_ok, _ = await check_database_readiness(timeout_seconds=min(2, settings.DB_CONNECT_TIMEOUT))
    health_val = 1 if db_ok else 0
    lines = [
        "# HELP skillora_uptime_seconds Process uptime in seconds",
        "# TYPE skillora_uptime_seconds counter",
        f"skillora_uptime_seconds {uptime:.2f}",
        "# HELP skillora_scoring_version Current scoring engine version",
        "# TYPE skillora_scoring_version gauge",
        f'skillora_scoring_version{{version="{settings.SCORING_VERSION}"}} 1',
        "# HELP skillora_healthy Boolean indicator of database health",
        "# TYPE skillora_healthy gauge",
        f"skillora_healthy {health_val}",
    ]
    lines.extend(render_extra_prometheus_lines())
    return Response(content="\n".join(lines) + "\n", media_type="text/plain; version=0.0.4")
