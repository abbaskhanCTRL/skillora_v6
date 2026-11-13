"""Observability, Prometheus telemetry counters, X-Request-ID correlation, PII log redaction & safe 500 handlers."""
from __future__ import annotations

import re
import threading
import time
import uuid
from collections import Counter
from typing import Any, Dict

import structlog
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

logger = structlog.get_logger(__name__)

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_BEARER_RE = re.compile(r"Bearer\s+[A-Za-z0-9\-._~+/]+=*", re.I)
_SENSITIVE_KEYS = frozenset(
    {"password", "token", "access_token", "refresh_token", "secret", "api_key", "authorization", "cookie", "email", "raw_text"}
)

_lock = threading.Lock()
_http_requests_total: Counter[tuple[str, str, int]] = Counter()
_http_duration_sum_s: float = 0.0
_agent_runs_total: Counter[str] = Counter()
_upload_rejections_total: Counter[str] = Counter()
_rate_limit_blocks_total: Counter[str] = Counter()


def redact_pii_text(text: str) -> str:
    if not text:
        return text
    cleaned = _BEARER_RE.sub("Bearer ***", text)
    cleaned = _EMAIL_RE.sub("***@***", cleaned)
    return cleaned


def sanitize_log_dict(payload: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for k, v in payload.items():
        if str(k).lower() in _SENSITIVE_KEYS:
            out[k] = "***REDACTED***"
        elif isinstance(v, str):
            out[k] = redact_pii_text(v)[:240]
        elif isinstance(v, dict):
            out[k] = sanitize_log_dict(v)
        else:
            out[k] = v
    return out


def record_http_request(method: str, path_group: str, status_code: int, duration_s: float) -> None:
    global _http_duration_sum_s
    with _lock:
        _http_requests_total[(method.upper(), path_group, int(status_code))] += 1
        _http_duration_sum_s += max(0.0, float(duration_s))


def record_agent_run(status: str) -> None:
    with _lock:
        _agent_runs_total[str(status or "unknown")] += 1


def record_upload_rejection(reason: str) -> None:
    with _lock:
        _upload_rejections_total[str(reason or "invalid")] += 1


def record_rate_limit_block(bucket: str) -> None:
    with _lock:
        _rate_limit_blocks_total[str(bucket or "default")] += 1


def render_extra_prometheus_lines() -> list[str]:
    lines: list[str] = [
        "# HELP skillora_http_requests_total Total HTTP requests handled by FastAPI",
        "# TYPE skillora_http_requests_total counter",
    ]
    with _lock:
        for (method, path, code), cnt in sorted(_http_requests_total.items()):
            lines.append(
                f'skillora_http_requests_total{{method="{method}",path="{path}",status="{code}"}} {cnt}'
            )
        lines.extend([
            "# HELP skillora_http_request_duration_seconds_sum Cumulative HTTP request duration in seconds",
            "# TYPE skillora_http_request_duration_seconds_sum counter",
            f"skillora_http_request_duration_seconds_sum {_http_duration_sum_s:.4f}",
            "# HELP skillora_agent_runs_total Multi-agent pipeline terminal counts by status",
            "# TYPE skillora_agent_runs_total counter",
        ])
        for st, cnt in sorted(_agent_runs_total.items()):
            lines.append(f'skillora_agent_runs_total{{status="{st}"}} {cnt}')
        lines.extend([
            "# HELP skillora_upload_rejections_total Rejected file uploads by reason",
            "# TYPE skillora_upload_rejections_total counter",
        ])
        for rsn, cnt in sorted(_upload_rejections_total.items()):
            lines.append(f'skillora_upload_rejections_total{{reason="{rsn}"}} {cnt}')
        lines.extend([
            "# HELP skillora_rate_limit_blocks_total Requests blocked by sliding-window rate limits",
            "# TYPE skillora_rate_limit_blocks_total counter",
        ])
        for bkt, cnt in sorted(_rate_limit_blocks_total.items()):
            lines.append(f'skillora_rate_limit_blocks_total{{bucket="{bkt}"}} {cnt}')
    return lines


def _normalize_path_group(path: str) -> str:
    parts = [p for p in (path or "/").split("/") if p]
    if not parts:
        return "/"
    return "/" + "/".join(parts[:3])


class RequestTelemetryMiddleware(BaseHTTPMiddleware):
    """Attaches X-Request-ID and emits non-PII structured latency/status telemetry."""

    async def dispatch(self, request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = req_id
        t0 = time.perf_counter()
        response = await call_next(request)
        duration_s = time.perf_counter() - t0
        response.headers["X-Request-ID"] = req_id
        record_http_request(request.method, _normalize_path_group(request.url.path), response.status_code, duration_s)
        if not request.url.path.startswith("/health"):
            logger.info(
                "http_request",
                request_id=req_id,
                method=request.method,
                path=request.url.path,
                status_code=response.status_code,
                duration_ms=round(duration_s * 1000.0, 2),
            )
        return response


def register_exception_handlers(app: FastAPI) -> None:
    """Global sanitized unhandled exception handler returning structured error JSON."""

    @app.exception_handler(Exception)
    async def _unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        req_id = getattr(request.state, "request_id", None) or str(uuid.uuid4())
        logger.error(
            "unhandled_server_exception",
            request_id=req_id,
            path=request.url.path,
            exc_type=exc.__class__.__name__,
            error=redact_pii_text(str(exc))[:240],
        )
        return JSONResponse(
            status_code=500,
            content={
                "detail": "An internal error occurred while processing the request.",
                "request_id": req_id,
            },
            headers={"X-Request-ID": req_id},
        )

