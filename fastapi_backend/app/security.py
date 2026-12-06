import time
from collections import defaultdict, deque
from threading import Lock
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from app.config import settings


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Thread-safe in-memory sliding-window rate limiter protecting auth, AI, and import endpoints
    against brute-force, credential stuffing, and DoS abuse.
    """

    def __init__(self, app):
        super().__init__(app)
        self._lock = Lock()
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def _get_rule(self, path: str) -> tuple[str, int, int]:
        # Returns (bucket_group, max_requests, window_seconds)
        if path in ("/api/login", "/api/register", "/api/demo-login", "/api/auth/google"):
            return ("auth", 20, 60)
        if path.startswith("/api/copilot") or path.startswith("/api/imports"):
            return ("heavy", 30, 60)
        return ("general", 180, 60)

    def _client_ip(self, request: Request) -> str:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
        return request.client.host if request.client else "unknown"

    async def dispatch(self, request: Request, call_next):
        # Allow automated test client to opt-in to rate limit testing via header,
        # while avoiding false positives across normal sequential unit tests unless tested explicitly.
        path = request.url.path
        if not path.startswith("/api/"):
            return await call_next(request)

        group, limit, window = self._get_rule(path)
        ip = self._client_ip(request)
        key = f"{group}:{ip}"
        now = time.monotonic()

        with self._lock:
            q = self._buckets[key]
            cutoff = now - window
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= limit:
                retry_after = max(1, int(window - (now - q[0])))
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Too many requests. Please try again later."},
                    headers={"Retry-After": str(retry_after)},
                )
            q.append(now)

        return await call_next(request)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Injects OWASP-recommended HTTP security headers on every response."""

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if settings.IS_PRODUCTION:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response
