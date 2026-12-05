"""Health check endpoints for GhostForge AI API v1."""

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, Dict

import httpx
from fastapi import APIRouter, HTTPException
from redis.asyncio import Redis as AsyncRedis
from sqlalchemy import text

from app.core.constants import ServiceStatus, HEALTH_CHECK_TIMEOUT
from app.schemas.health import HealthCheckResponseSchema, ServiceStatusSchema

logger = logging.getLogger(__name__)

router = APIRouter()


async def check_database() -> ServiceStatusSchema:
    """
    Check database connectivity via a lightweight SELECT 1 query.

    Returns:
        ServiceStatusSchema with database status
    """
    try:
        from app.db.session import async_engine

        async with async_engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        logger.debug("✓ Database health check passed")
        return ServiceStatusSchema(
            status=ServiceStatus.HEALTHY,
            details="PostgreSQL connected",
        )
    except Exception as e:
        logger.error(f"✗ Database health check failed: {str(e)}")
        return ServiceStatusSchema(
            status=ServiceStatus.UNHEALTHY,
            details=f"Connection failed: {str(e)}",
        )


async def check_redis() -> ServiceStatusSchema:
    """
    Check Redis connectivity via PING.

    Creates a short-lived connection for the check so this does not
    depend on the application's Redis client being wired yet.

    Returns:
        ServiceStatusSchema with Redis status
    """
    try:
        from app.core.config import settings

        client: AsyncRedis | None = None
        try:
            client = AsyncRedis.from_url(
                settings.REDIS_URL,
                socket_connect_timeout=HEALTH_CHECK_TIMEOUT,
                socket_timeout=HEALTH_CHECK_TIMEOUT,
            )
            await client.ping()
            logger.debug("✓ Redis health check passed")
            return ServiceStatusSchema(
                status=ServiceStatus.HEALTHY,
                details="Redis connected",
            )
        finally:
            if client is not None:
                await client.aclose()
    except Exception as e:
        logger.error(f"✗ Redis health check failed: {str(e)}")
        return ServiceStatusSchema(
            status=ServiceStatus.UNHEALTHY,
            details=f"Connection failed: {str(e)}",
        )


async def check_qdrant() -> ServiceStatusSchema:
    """
    Check Qdrant (vector database) connectivity via its REST health endpoint.

    Returns:
        ServiceStatusSchema with Qdrant status
    """
    try:
        from app.core.config import settings

        async with httpx.AsyncClient(timeout=HEALTH_CHECK_TIMEOUT) as client:
            resp = await client.get(f"{settings.QDRANT_URL}/healthz")
            resp.raise_for_status()
        logger.debug("✓ Qdrant health check passed")
        return ServiceStatusSchema(
            status=ServiceStatus.HEALTHY,
            details="Qdrant connected",
        )
    except Exception as e:
        logger.error(f"✗ Qdrant health check failed: {str(e)}")
        return ServiceStatusSchema(
            status=ServiceStatus.UNHEALTHY,
            details=f"Connection failed: {str(e)}",
        )


@router.get("/", response_model=HealthCheckResponseSchema)
async def health_check() -> HealthCheckResponseSchema:
    """
    Comprehensive health check for GhostForge AI backend.

    Checks:
    - Application status
    - Database connectivity
    - Redis connectivity
    - Qdrant connectivity

    Returns:
        HealthCheckResponseSchema with overall and per-service status
    """
    try:
        # Perform all checks concurrently with timeout
        database_task = asyncio.create_task(check_database())
        redis_task = asyncio.create_task(check_redis())
        qdrant_task = asyncio.create_task(check_qdrant())

        # Wait for all checks with timeout
        done, pending = await asyncio.wait(
            [database_task, redis_task, qdrant_task],
            timeout=HEALTH_CHECK_TIMEOUT,
        )

        # Cancel any pending tasks
        for task in pending:
            task.cancel()

        # Collect results
        database_status = database_task.result() if database_task.done() else ServiceStatusSchema(
            status=ServiceStatus.UNKNOWN,
            details="Health check timed out",
        )
        redis_status = redis_task.result() if redis_task.done() else ServiceStatusSchema(
            status=ServiceStatus.UNKNOWN,
            details="Health check timed out",
        )
        qdrant_status = qdrant_task.result() if qdrant_task.done() else ServiceStatusSchema(
            status=ServiceStatus.UNKNOWN,
            details="Health check timed out",
        )

        # Determine overall status
        all_healthy = all(
            status.status == ServiceStatus.HEALTHY
            for status in [database_status, redis_status, qdrant_status]
        )
        overall_status = ServiceStatus.HEALTHY if all_healthy else ServiceStatus.UNHEALTHY

        return HealthCheckResponseSchema(
            status=overall_status.value,
            version="1.0.0",
            timestamp=datetime.now(timezone.utc).isoformat(),
            services={
                "database": database_status,
                "redis": redis_status,
                "qdrant": qdrant_status,
            },
        )

    except Exception as e:
        logger.error(f"✗ Health check failed: {str(e)}")
        return HealthCheckResponseSchema(
            status=ServiceStatus.UNHEALTHY.value,
            version="1.0.0",
            timestamp=datetime.now(timezone.utc).isoformat(),
            services={},
        )


@router.get("/liveness")
async def liveness() -> Dict[str, Any]:
    """
    Kubernetes liveness probe endpoint.

    Returns 200 if the application is running.

    Returns:
        Simple status response
    """
    return {"status": "alive", "timestamp": datetime.now(timezone.utc).isoformat()}


@router.get("/readiness")
async def readiness() -> Dict[str, Any]:
    """
    Kubernetes readiness probe endpoint.

    Returns 200 only if all dependencies are ready.

    Returns:
        Status response with dependency readiness
    """
    health_response = await health_check()
    if health_response.status != ServiceStatus.HEALTHY:
        raise HTTPException(status_code=503, detail="Service not ready")
    return {"status": "ready", "timestamp": datetime.now(timezone.utc).isoformat()}
