"""In-process sliding-window rate limiter for auth, resume upload, and Copilot endpoints."""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict

from fastapi import HTTPException, Request, status

from app.core.observability import record_rate_limit_block


class SlidingWindowRateLimiter:
    """Thread-safe per-key sliding-window request rate limiter."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: Dict[str, Deque[float]] = defaultdict(deque)

    def check(self, key: str, limit: int, window_seconds: int, bucket_name: str = "default") -> None:
        now = time.monotonic()
        cutoff = now - float(window_seconds)
        with self._lock:
            q = self._buckets[key]
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= limit:
                retry_after = max(1, int(window_seconds - (now - q[0])))
                record_rate_limit_block(bucket_name)
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Rate limit exceeded for {bucket_name}. Retry in {retry_after}s.",
                    headers={"Retry-After": str(retry_after)},
                )
            q.append(now)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


rate_limiter = SlidingWindowRateLimiter()


def client_identity_key(request: Request, suffix: str = "") -> str:
    fwd = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
    ip = fwd or (request.client.host if request.client else "unknown")
    return f"{ip}:{suffix}" if suffix else ip

