"""Async Redis client singleton for GhostForge AI.

Provides a lazily-initialised async Redis connection that is shared
across the application.  The connection is established on first use
and can be torn down gracefully during shutdown.
"""

import logging
import time
from typing import Optional

import redis.asyncio as aioredis

from app.core.config import settings

logger = logging.getLogger(__name__)

_client: Optional[aioredis.Redis] = None
_unavailable_until: float = 0.0


def mark_redis_unavailable(cooldown_seconds: float = 30.0) -> None:
    """Open a short circuit-breaker after a Redis connection/command failure."""
    global _unavailable_until
    _unavailable_until = time.monotonic() + cooldown_seconds


def reset_redis_circuit() -> None:
    """Reset the Redis availability circuit breaker."""
    global _unavailable_until
    _unavailable_until = 0.0


async def get_redis_client() -> Optional[aioredis.Redis]:
    """Return the shared async Redis client, or None if in failure cooldown."""
    global _client
    if time.monotonic() < _unavailable_until:
        return None
    if _client is None:
        logger.info("Creating async Redis connection")
        _client = aioredis.from_url(
            settings.REDIS_URL,
            socket_connect_timeout=settings.REDIS_TIMEOUT,
            socket_timeout=settings.REDIS_TIMEOUT,
            decode_responses=True,
        )
    return _client


async def close_redis() -> None:
    """Close the shared Redis connection if it is open."""
    global _client
    if _client is not None:
        try:
            await _client.aclose()
            logger.info("Redis connection closed")
        except Exception:
            logger.warning("Error closing Redis connection", exc_info=True)
        finally:
            _client = None
