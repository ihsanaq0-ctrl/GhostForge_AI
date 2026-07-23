"""Tests for health check endpoints."""

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root_health() -> None:
    """Test root /health endpoint returns 200."""
    response = client.get("/health")
    assert response.status_code == 200


def test_root_health_response_structure() -> None:
    """Test root /health endpoint response structure."""
    response = client.get("/health")
    data = response.json()

    assert "status" in data
    assert "version" in data
    assert "timestamp" in data
    assert data["status"] in ("healthy", "starting", "degraded")
    assert data["version"] == "1.0.0"


def test_api_v1_health() -> None:
    """Test /api/v1/health endpoint returns 200."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200


def test_api_v1_health_response_structure() -> None:
    """Test /api/v1/health endpoint response structure."""
    response = client.get("/api/v1/health")
    data = response.json()

    assert "status" in data
    assert "version" in data
    assert "timestamp" in data
    assert "services" in data
    assert isinstance(data["services"], dict)


def test_api_v1_health_services_present() -> None:
    """Test /api/v1/health includes all service statuses."""
    response = client.get("/api/v1/health")
    data = response.json()

    services = data["services"]
    assert "database" in services
    assert "redis" in services
    assert "qdrant" in services


def test_api_v1_health_service_status_structure() -> None:
    """Test each service in health check has required fields."""
    response = client.get("/api/v1/health")
    data = response.json()

    for service_name, service_data in data["services"].items():
        assert "status" in service_data, f"Missing status for {service_name}"
        assert service_data["status"] in [
            "healthy",
            "unhealthy",
            "degraded",
        ], f"Invalid status for {service_name}"


@pytest.mark.asyncio
async def test_health_endpoint_response_time() -> None:
    """Test health endpoint responds in reasonable time."""
    import time

    start = time.time()
    response = client.get("/api/v1/health")
    duration = time.time() - start

    assert response.status_code == 200
    # Should complete within 10 seconds (includes 5s timeout per service)
    assert duration < 10, f"Health check took {duration}s"
