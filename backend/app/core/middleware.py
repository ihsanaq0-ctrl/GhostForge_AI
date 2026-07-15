"""Custom middleware for GhostForge AI backend.

Provides:
- RequestIDMiddleware: Injects X-Request-ID headers for request tracing.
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
