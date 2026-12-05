"""Redis-backed caching utility for frequently-called endpoints.

Provides a simple async cache-aside pattern with TTL support.
Caches are invalidated on write operations via explicit key deletion.

Usage:
    from app.core.cache import cache_get, cache_set, cache_delete, cached

    # Decorator approach
    @cached(ttl_seconds=300)
    async def get_expensive_data(db, param):
        ...

    # Direct approach
    data = await cache_get("my_key")
    if not data:
        data = await compute_expensive()
        await cache_set("my_key", data, ttl_seconds=300)
"""

import json
import logging
import time
from typing import Any, Callable, Optional, TypeVar
from functools import wraps

from app.core.config import settings

logger = logging.getLogger(__name__)

T = TypeVar("T")

# Lazy-init Redis client + fast-fail circuit breaker when Redis is down
_redis_client = None
_redis_unavailable_until: float = 0.0
_REDIS_BACKOFF_SECONDS: float = 30.0


async def _get_client():
    """Get or create Redis client for caching (fast-fails during backoff)."""
    global _redis_client, _redis_unavailable_until
    if time.monotonic() < _redis_unavailable_until:
        return None
    if _redis_client is None:
        try:
            from redis.asyncio import Redis as AsyncRedis
            _redis_client = AsyncRedis.from_url(
                settings.REDIS_URL,
                socket_connect_timeout=0.5,
                socket_timeout=0.5,
                decode_responses=True,
            )
            await _redis_client.ping()
            logger.debug("Cache: Redis connected")
        except Exception as e:
            _redis_unavailable_until = time.monotonic() + _REDIS_BACKOFF_SECONDS
            logger.warning(f"Cache: Redis unavailable ({e}) — using pass-through")
            _redis_client = None
    return _redis_client


async def cache_get(key: str) -> Optional[Any]:
    """Get a value from the cache.

    Args:
        key: Cache key (will be prefixed with "ghostforge:")

    Returns:
        Cached value (deserialized from JSON), or None if not found.
    """
    try:
        client = await _get_client()
        if client is None:
            return None
        data = await client.get(f"ghostforge:{key}")
        if data is None:
            return None
        value = json.loads(data)
        # Legacy poisoned entries stored the repr() of response models as a
        # plain string. Detect and discard them so callers recompute.
        if isinstance(value, str) and "=" in value and "{" in value:
            await client.delete(f"ghostforge:{key}")
            logger.warning(f"Cache: discarded poisoned entry for {key}")
            return None
        return value
    except Exception as e:
        logger.debug(f"Cache get failed for {key}: {e}")
        return None


async def cache_set(key: str, value: Any, ttl_seconds: int = 300) -> bool:
    """Set a value in the cache.

    Args:
        key: Cache key (will be prefixed with "ghostforge:")
        value: Value to cache (will be JSON-serialized)
        ttl_seconds: Time-to-live in seconds (default: 5 minutes)

    Returns:
        True if set successfully, False otherwise.
    """
    try:
        client = await _get_client()
        if client is None:
            return False
        # Pydantic models are not JSON-serializable; with default=str they
        # silently serialize to their repr() string, which then fails
        # response_model validation on cache hit (500s). Convert properly.
        stored = value
        if hasattr(value, "model_dump"):
            try:
                stored = value.model_dump(mode="json")
            except Exception:
                stored = value
        elif hasattr(value, "dict"):
            try:
                stored = value.dict()
            except Exception:
                stored = value
        serialized = json.dumps(stored, default=str)
        await client.setex(f"ghostforge:{key}", ttl_seconds, serialized)
        return True
    except Exception as e:
        logger.debug(f"Cache set failed for {key}: {e}")
        return False


async def cache_delete(key: str) -> bool:
    """Delete a key from the cache.

    Args:
        key: Cache key (will be prefixed with "ghostforge:")

    Returns:
        True if deleted, False otherwise.
    """
    try:
        client = await _get_client()
        if client is None:
            return False
        await client.delete(f"ghostforge:{key}")
        return True
    except Exception as e:
        logger.debug(f"Cache delete failed for {key}: {e}")
        return False


async def cache_delete_pattern(pattern: str) -> int:
    """Delete all keys matching a pattern.

    Args:
        pattern: Glob pattern to match (e.g., "stats:*")

    Returns:
        Number of keys deleted.
    """
    try:
        client = await _get_client()
        if client is None:
            return 0
        keys = await client.keys(f"ghostforge:{pattern}")
        if keys:
            return await client.delete(*keys)
        return 0
    except Exception as e:
        logger.debug(f"Cache delete pattern failed for {pattern}: {e}")
        return 0


def cached(ttl_seconds: int = 300, key_prefix: str = ""):
    """Decorator that caches the result of an async function.

    The cache key is derived from the function name and arguments.
    Only caches when all positional arguments are hashable.

    Args:
        ttl_seconds: Cache TTL in seconds (default: 5 minutes)
        key_prefix: Optional prefix for the cache key

    Usage:
        @cached(ttl_seconds=60)
        async def get_stats(db, org_id: int):
            ...
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> Any:
            # Build cache key from function name + args
            key_parts = [key_prefix or func.__name__]
            for a in args:
                if hasattr(a, '__class__') and a.__class__.__name__ in ('AsyncSession', 'Request'):
                    continue  # Skip DB sessions and request objects
                key_parts.append(str(a))
            for k, v in sorted(kwargs.items()):
                if k in ('db', 'request', 'session'):
                    continue
                key_parts.append(f"{k}={v}")
            cache_key = ":".join(key_parts)

            # Try cache
            cached_value = await cache_get(cache_key)
            if cached_value is not None:
                return cached_value

            # Compute and cache
            result = await func(*args, **kwargs)
            await cache_set(cache_key, result, ttl_seconds=ttl_seconds)
            return result

        return wrapper
    return decorator
