"""Health check endpoints for GhostForge AI."""

import asyncio
import logging
from datetime import datetime
from typing import Any, Dict

import httpx
from fastapi import APIRouter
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
            resp = await client.get(f"{settings.QDRANT_URL}/health")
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


@router.get("/health", response_model=HealthCheckResponseSchema, tags=["health"])
async def health_check() -> Dict[str, Any]:
    """
    Comprehensive health check endpoint.

    Checks connectivity to all critical services:
    - PostgreSQL database
    - Redis cache
    - Qdrant vector database

    Returns:
        HealthCheckResponseSchema with status of all services
    """
    logger.info("Health check requested")

    try:
        # Run all checks concurrently with timeout
        database_status, redis_status, qdrant_status = await asyncio.gather(
            asyncio.wait_for(check_database(), timeout=HEALTH_CHECK_TIMEOUT),
            asyncio.wait_for(check_redis(), timeout=HEALTH_CHECK_TIMEOUT),
            asyncio.wait_for(check_qdrant(), timeout=HEALTH_CHECK_TIMEOUT),
            return_exceptions=False,
        )
    except asyncio.TimeoutError:
        logger.error("Health check timeout")
        return {
            "status": ServiceStatus.DEGRADED,
            "version": "1.0.0",
            "timestamp": datetime.utcnow().isoformat(),
            "services": {
                "database": ServiceStatusSchema(
                    status=ServiceStatus.UNHEALTHY,
                    details="Check timeout",
                ),
                "redis": ServiceStatusSchema(
                    status=ServiceStatus.UNHEALTHY,
                    details="Check timeout",
                ),
                "qdrant": ServiceStatusSchema(
                    status=ServiceStatus.UNHEALTHY,
                    details="Check timeout",
                ),
            },
        }

    # Determine overall status
    all_healthy = all(
        service.status == ServiceStatus.HEALTHY
        for service in [database_status, redis_status, qdrant_status]
    )
    overall_status = (
        ServiceStatus.HEALTHY if all_healthy else ServiceStatus.DEGRADED
    )

    response = {
        "status": overall_status,
        "version": "1.0.0",
        "timestamp": datetime.utcnow().isoformat(),
        "services": {
            "database": database_status,
            "redis": redis_status,
            "qdrant": qdrant_status,
        },
    }

    logger.info(f"Health check completed - Overall status: {overall_status}")
    return response
