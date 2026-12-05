"""Shared rate limiter instance for GhostForge AI.

Extracted so both main.py and endpoint files can import the same instance
for @limiter.limit(...) decorators. Uses Redis storage with automatic
in-memory fallback when configured outside local/test single-node runs.
"""

from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.config import settings

_use_redis = bool(
    getattr(settings, "REDIS_URL", None)
    and getattr(settings, "ENVIRONMENT", "local") not in ("local", "test")
)

# Single shared limiter — default 60/min global fallback
limiter = Limiter(
    key_func=get_remote_address,
    default_limits=["60/minute"],
    storage_uri=settings.REDIS_URL if _use_redis else None,
    storage_options={"socket_connect_timeout": 1, "socket_timeout": 1}
    if _use_redis
    else {},
    in_memory_fallback_enabled=True,
)
