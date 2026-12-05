"""Health check response schemas."""

from typing import Dict, Optional

from pydantic import BaseModel, ConfigDict, Field


class ServiceStatusSchema(BaseModel):
    """Service status information."""

    status: str = Field(description="Service status: healthy, degraded, unhealthy")
    details: Optional[str] = Field(default=None, description="Additional details")


class HealthCheckResponseSchema(BaseModel):
    """Health check response schema."""

    status: str = Field(description="Overall status")
    version: str = Field(description="API version")
    timestamp: str = Field(description="Timestamp of check")
    services: Dict[str, ServiceStatusSchema] = Field(
        description="Status of each service"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "status": "healthy",
                "version": "1.0.0",
                "timestamp": "2024-01-01T00:00:00",
                "services": {
                    "database": {
                        "status": "healthy",
                        "details": "PostgreSQL connected",
                    },
                    "redis": {"status": "healthy", "details": "Redis connected"},
                    "qdrant": {"status": "healthy", "details": "Qdrant connected"},
                },
            }
        }
    )
