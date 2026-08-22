"""Token-bucket rate limiting, in-process.

Launch topology is a single API instance (App Runner, min/max 1 until load
says otherwise), so process-local buckets are correct today; the seam for a
shared store is this module. Decision logged (DECISION_LOG D10)."""

from __future__ import annotations

import time
from collections import defaultdict, deque

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from ..config import settings

_HITS: dict[tuple[str, str], deque[float]] = defaultdict(deque)


def reset_limits() -> None:
    """Test hook: clear all buckets."""
    _HITS.clear()


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app) -> None:
        super().__init__(app)
        self.hits = _HITS

    def _class_for(self, path: str) -> tuple[str, int] | None:
        s = settings()
        if path.startswith("/api/auth"):
            return "auth", s.auth_rate_limit_per_minute
        if path.startswith("/api/public"):
            return "public", s.rate_limit_per_minute
        if path.startswith("/api/family/export"):
            return "export", 6  # anti-scrape (M1 ADVERSARY): free forever ≠ hammerable
        return None

    async def dispatch(self, request: Request, call_next):
        klass = self._class_for(request.url.path)
        if klass is not None:
            name, limit = klass
            fwd = request.headers.get("x-forwarded-for")
            ip = (fwd.split(",")[0].strip() if fwd
                  else (request.client.host if request.client else "unknown"))
            now = time.monotonic()
            q = self.hits[(ip, name)]
            while q and now - q[0] > 60:
                q.popleft()
            if len(q) >= limit:
                return JSONResponse({"detail": "rate limited"}, status_code=429,
                                    headers={"Retry-After": "60"})
            q.append(now)
        return await call_next(request)
