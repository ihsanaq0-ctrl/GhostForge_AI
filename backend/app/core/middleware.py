"""Custom middleware for GhostForge AI backend.

Provides:
- RequestIDMiddleware: Injects X-Request-ID headers for request tracing.
- SecurityHeadersMiddleware: Adds security headers (CSP, HSTS, etc.)
- RateLimitMiddleware: Sliding-window in-memory rate limiter (also in rate_limiter.py).
"""

import uuid
from typing import Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware


class RequestIDMiddleware(BaseHTTPMiddleware):
    """Inject X-Request-ID header for request tracing.

    If the incoming request already carries an X-Request-ID header it is
    preserved; otherwise a new UUID is generated. The same ID is set on
    the response so callers can correlate requests across services.
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Generate or propagate a request ID and attach it to the response."""
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Add security-related HTTP headers to every response.

    Follows OWASP Secure Headers Project recommendations for a
    cybersecurity SaaS platform.
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        response = await call_next(request)

        # Prevent browsers from MIME-sniffing (bypasses Content-Type)
        response.headers["X-Content-Type-Options"] = "nosniff"

        # Prevent clickjacking by disallowing embedding in frames
        response.headers["X-Frame-Options"] = "DENY"

        # Enable browser XSS filter (legacy — modern browsers use CSP instead)
        response.headers["X-XSS-Protection"] = "1; mode=block"

        # Referrer policy — only send origin for cross-origin requests
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"

        # Content Security Policy — environment-aware
        from app.core.config import settings

        # Dev: relaxed for Next.js dev experience (inline scripts/styles, WebSocket)
        # Prod: stricter, no unsafe-inline/eval scripts
        if settings.ENVIRONMENT in ("local", "development", "test"):
            csp = (
                "default-src 'self'; "
                "script-src 'self' 'unsafe-inline' 'unsafe-eval'; "
                "style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data: blob:; "
                "font-src 'self' data:; "
                "connect-src 'self' ws: wss:; "
                "frame-ancestors 'none'; "
            )
        else:
            csp = (
                "default-src 'self'; "
                "script-src 'self'; "
                "style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data: blob:; "
                "font-src 'self'; "
                "connect-src 'self'; "
                "frame-ancestors 'none'; "
            )
        response.headers["Content-Security-Policy"] = csp

        # HSTS
        if settings.ENVIRONMENT not in ("local", "development"):
            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains; preload"
            )

        # Prevent serving cached pages after logout
        response.headers["Cache-Control"] = "no-store"

        # Permissions Policy — restrict browser features
        response.headers["Permissions-Policy"] = (
            "camera=(), microphone=(), geolocation=(), interest-cohort=()"
        )

        return response
