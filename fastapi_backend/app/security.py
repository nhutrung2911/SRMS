import time
from collections import defaultdict, deque
from threading import Lock
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from app.config import settings
from app.tenant import reset_tenant_context


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Thread-safe in-memory sliding-window rate limiter protecting auth, AI, and import endpoints
    against brute-force, credential stuffing, and DoS abuse.
    Extracts client IP strictly from trusted proxy hops and periodically prunes stale buckets.
    """

    def __init__(self, app, cleanup_interval_seconds: int = 60, max_buckets: int = 2000):
        super().__init__(app)
        self._lock = Lock()
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._bucket_windows: dict[str, int] = {}
        self._cleanup_interval = cleanup_interval_seconds
        self._max_buckets = max_buckets
        self._last_cleanup = time.monotonic()

    def _get_rule(self, path: str) -> tuple[str, int, int]:
        # Returns (bucket_group, max_requests, window_seconds)
        if path in ("/api/login", "/api/register", "/api/demo-login", "/api/auth/google"):
            return ("auth", 20, 60)
        if path.startswith("/api/copilot") or path.startswith("/api/imports"):
            return ("heavy", 30, 60)
        return ("general", 180, 60)

    def _client_ip(self, request: Request) -> str:
        direct_ip = request.client.host if request.client else "unknown"
        hops = settings.TRUSTED_PROXY_HOPS
        if hops <= 0:
            return direct_ip

        trusted_proxies = settings.TRUSTED_PROXIES
        if trusted_proxies and direct_ip not in trusted_proxies:
            return direct_ip

        forwarded = request.headers.get("x-forwarded-for")
        if not forwarded:
            return direct_ip

        chain = [p.strip() for p in forwarded.split(",") if p.strip()]
        if not chain:
            return direct_ip

        # Right-most untrusted hop: e.g. for "spoofed, real_client, proxy1" with hops=1 -> real_client
        idx = max(0, len(chain) - hops)
        return chain[idx]

    def cleanup_stale_buckets(self, now: float | None = None) -> int:
        """Removes expired timestamps and deletes empty bucket keys to bound memory usage."""
        now_ts = now if now is not None else time.monotonic()
        removed = 0
        with self._lock:
            stale_keys = []
            for key, q in self._buckets.items():
                win = self._bucket_windows.get(key, 60)
                cutoff = now_ts - win
                while q and q[0] < cutoff:
                    q.popleft()
                if not q:
                    stale_keys.append(key)
            for key in stale_keys:
                self._buckets.pop(key, None)
                self._bucket_windows.pop(key, None)
                removed += 1
            self._last_cleanup = now_ts
        return removed

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if not path.startswith("/api/"):
            return await call_next(request)

        group, limit, window = self._get_rule(path)
        ip = self._client_ip(request)
        key = f"{group}:{ip}"
        now = time.monotonic()

        if (now - self._last_cleanup) >= self._cleanup_interval or len(self._buckets) > self._max_buckets:
            self.cleanup_stale_buckets(now)

        with self._lock:
            q = self._buckets[key]
            self._bucket_windows[key] = window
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
    """Injects OWASP-recommended HTTP security headers and resets tenant context per request."""

    async def dispatch(self, request: Request, call_next):
        reset_tenant_context()
        try:
            response = await call_next(request)
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["X-XSS-Protection"] = "1; mode=block"
            response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
            response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
            if settings.IS_PRODUCTION:
                response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
            return response
        finally:
            reset_tenant_context()
