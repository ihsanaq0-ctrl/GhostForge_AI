"""Status and system information endpoints for GhostForge AI API v1."""

import logging
from datetime import datetime, timezone
from typing import Any, Dict

from fastapi import APIRouter

from app.core.config import settings

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/")
async def get_status() -> Dict[str, Any]:
    """
    Get API v1 status and metadata.

    Returns:
        Status information including version, environment, and available endpoints
    """
    return {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
        "api_version": "v1",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "endpoints": {
            "health": "/api/v1/health",
            "status": "/api/v1/status",
            "docs": "/docs" if settings.DEBUG else None,
        },
    }


@router.get("/info")
async def get_info() -> Dict[str, Any]:
    """
    Get detailed API information.

    Returns:
        Detailed information about the API and its capabilities
    """
    return {
        "application": {
            "name": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "environment": settings.ENVIRONMENT,
        },
        "api": {
            "version": "v1",
            "base_url": f"{settings.API_V1_STR}",
            "debug_mode": settings.DEBUG,
        },
        "database": {
            "type": "PostgreSQL",
            "pool_size": settings.DB_POOL_SIZE,
        },
        "cache": {
            "type": "Redis",
        },
        "vector_db": {
            "type": "Qdrant",
        },
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/version")
async def get_version() -> Dict[str, str]:
    """
    Get API version information.

    Returns:
        Version details
    """
    return {
        "api_version": "v1",
        "app_version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
    }
