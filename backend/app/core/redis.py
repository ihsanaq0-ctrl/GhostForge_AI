"""Async Redis client singleton for GhostForge AI.

Provides a lazily-initialised async Redis connection that is shared
across the application.  The connection is established on first use
and can be torn down gracefully during shutdown.
"""

import logging
from typing import Optional

import redis.asyncio as aioredis

from app.core.config import settings

logger = logging.getLogger(__name__)

_client: Optional[aioredis.Redis] = None


async def get_redis_client() -> aioredis.Redis:
    """Return the shared async Redis client, creating it if needed.

    The client is configured from ``settings.REDIS_URL`` with a short
    connection timeout so that failures surface quickly.
    """
    global _client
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
