"""Constants and enums for GhostForge AI backend."""

from enum import Enum


class Environment(str, Enum):
    """Application environment."""

    LOCAL = "local"
    LAB = "lab"
    STAGING = "staging"
    PRODUCTION = "production"


class ServiceStatus(str, Enum):
    """Service health status."""

    HEALTHY = "healthy"
    UNHEALTHY = "unhealthy"
    DEGRADED = "degraded"
    UNKNOWN = "unknown"


class ErrorCode(str, Enum):
    """Error codes for API responses."""

    DATABASE_ERROR = "DB_001"
    REDIS_ERROR = "REDIS_001"
    QDRANT_ERROR = "QDRANT_001"
    VALIDATION_ERROR = "VAL_001"
    UNAUTHORIZED = "AUTH_001"
    NOT_FOUND = "NOT_FOUND_001"
    INTERNAL_ERROR = "INT_001"


# API response constants
HEALTH_CHECK_TIMEOUT = 5  # seconds
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100
