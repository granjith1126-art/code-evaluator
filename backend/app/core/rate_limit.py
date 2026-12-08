import time
from collections import defaultdict
from fastapi import Request, status
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse


class RateLimiterMiddleware(BaseHTTPMiddleware):
    """
    In-memory sliding-window rate limiter middleware with security headers.
    Limits burst abuse on expensive evaluation and AI execution endpoints.
    """

    def __init__(self, app, submission_limit_per_min: int = 30, ai_limit_per_min: int = 15):
        super().__init__(app)
        self.submission_limit = submission_limit_per_min
        self.ai_limit = ai_limit_per_min
        self.submission_requests = defaultdict(list)
        self.ai_requests = defaultdict(list)

    def _is_rate_limited(self, store: defaultdict, client_ip: str, limit: int, window: int = 60) -> bool:
        now = time.time()
        request_times = store[client_ip]
        valid_times = [t for t in request_times if now - t < window]
        if valid_times:
            store[client_ip] = valid_times
        else:
            store.pop(client_ip, None)

        if len(valid_times) >= limit:
            return True

        valid_times.append(now)
        store[client_ip] = valid_times

        # Periodic bound check to prevent unbounded memory growth
        if len(store) > 5000:
            stale_ips = [ip for ip, ts in store.items() if not ts or now - ts[-1] >= window]
            for ip in stale_ips:
                store.pop(ip, None)
        return False

    async def dispatch(self, request: Request, call_next):
        client_ip = request.client.host if request.client else "127.0.0.1"
        path = request.url.path

        if request.method == "POST" and (
            path.startswith("/api/v1/submissions")
            or path.startswith("/api/v1/quick-evaluation")
        ):
            if self._is_rate_limited(self.submission_requests, client_ip, self.submission_limit):
                return JSONResponse(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    content={"detail": "Rate limit exceeded: maximum 30 executions per minute. Please try again shortly."},
                )

        if request.method == "POST" and path.startswith("/api/v1/evaluations"):
            if self._is_rate_limited(self.ai_requests, client_ip, self.ai_limit):
                return JSONResponse(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    content={"detail": "Rate limit exceeded: maximum 15 AI evaluations per minute. Please wait before retrying."},
                )

        response = await call_next(request)

        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"

        return response
