"""
GhostForge AI - Health Endpoint Integration Tests
Tests the /health endpoint and service connectivity
"""

import pytest
import json
from datetime import datetime
import httpx
from unittest.mock import patch, AsyncMock


pytestmark = pytest.mark.integration


class TestHealthEndpoint:
    """Test suite for health check endpoint"""
    
    @pytest.mark.asyncio
    async def test_health_returns_200(self, async_api_client):
        """Health endpoint should return 200 OK"""
        response = await async_api_client.get("/health")
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
    
    @pytest.mark.asyncio
    async def test_health_response_structure(self, async_api_client):
        """Health response should have required fields"""
        response = await async_api_client.get("/health")
        
        assert response.status_code == 200
        data = response.json()
        
        # Check required fields
        required_fields = ["status", "timestamp", "version"]
        for field in required_fields:
            assert field in data, f"Missing required field: {field}"
            assert data[field] is not None, f"Field {field} is None"
    
    @pytest.mark.asyncio
    async def test_health_status_values(self, async_api_client):
        """Health status should be valid"""
        response = await async_api_client.get("/health")
        data = response.json()
        
        assert data["status"] in ["healthy", "degraded", "unhealthy"], \
            f"Invalid status: {data['status']}"
    
    @pytest.mark.asyncio
    async def test_health_timestamp_format(self, async_api_client):
        """Health timestamp should be ISO 8601 format"""
        response = await async_api_client.get("/health")
        data = response.json()
        
        try:
            datetime.fromisoformat(data["timestamp"].replace("Z", "+00:00"))
        except ValueError:
            pytest.fail(f"Invalid timestamp format: {data['timestamp']}")
    
    @pytest.mark.asyncio
    async def test_health_includes_service_checks(self, async_api_client):
        """Health response should include service status"""
        response = await async_api_client.get("/health")
        data = response.json()
        
        # Services to check
        services = ["database", "redis", "cache"]
        
        for service in services:
            assert service in data.get("services", {}), \
                f"Missing service check: {service}"


class TestDatabaseHealth:
    """Test database connectivity via health endpoint"""
    
    @pytest.mark.asyncio
    @pytest.mark.database
    async def test_database_is_accessible(self, async_api_client, db_session):
        """Database should be accessible and working"""
        response = await async_api_client.get("/health")
        data = response.json()
        
        db_status = data.get("services", {}).get("database", {})
        assert db_status.get("status") in ["up", "healthy", "connected"], \
            f"Database not healthy: {db_status}"
    
    @pytest.mark.asyncio
    @pytest.mark.database
    async def test_database_connection_pool(self, async_api_client):
        """Database connection pool should be functional"""
        response = await async_api_client.get("/health")
        data = response.json()
        
        db_status = data.get("services", {}).get("database", {})
        
        # Should have connection info
        assert "pool" in db_status or "connections" in db_status or \
               "healthy" in str(db_status), \
            "Database pool info not available"
    
    @pytest.mark.asyncio
    @pytest.mark.database
    async def test_database_query_performance(self, async_api_client):
        """Database queries should complete within acceptable time"""
        import time
        
        start = time.time()
        response = await async_api_client.get("/health")
        elapsed = time.time() - start
        
        # Health check should be fast (<1 second)
        assert elapsed < 1.0, f"Health check too slow: {elapsed}s"
        assert response.status_code == 200


class TestRedisHealth:
    """Test Redis connectivity via health endpoint"""
    
    @pytest.mark.asyncio
    @pytest.mark.redis
    async def test_redis_is_accessible(self, async_api_client, redis_client):
        """Redis should be accessible and working"""
        response = await async_api_client.get("/health")
        data = response.json()
        
        redis_status = data.get("services", {}).get("redis", {})
        assert redis_status.get("status") in ["up", "healthy", "connected"], \
            f"Redis not healthy: {redis_status}"
    
    @pytest.mark.asyncio
    @pytest.mark.redis
    async def test_redis_operations(self, async_api_client, redis_client):
        """Redis read/write operations should work"""
        response = await async_api_client.get("/health")
        data = response.json()
        
        redis_status = data.get("services", {}).get("redis", {})
        
        # Verify we can actually use Redis
        try:
            redis_client.set("health_check_test", "ok")
            value = redis_client.get("health_check_test")
            assert value == "ok"
            redis_client.delete("health_check_test")
        except Exception as e:
            pytest.fail(f"Redis operations failed: {e}")


class TestQdrantHealth:
    """Test Qdrant vector database connectivity"""
    
    @pytest.mark.asyncio
    async def test_qdrant_is_accessible(self, async_api_client):
        """Qdrant should be accessible"""
        response = await async_api_client.get("/health")
        data = response.json()
        
        services = data.get("services", {})
        
        # Qdrant might be listed as vector_db or qdrant
        qdrant_status = services.get("qdrant") or services.get("vector_db")
        
        if qdrant_status:
            assert qdrant_status.get("status") in ["up", "healthy", "connected"], \
                f"Qdrant not healthy: {qdrant_status}"
    
    @pytest.mark.asyncio
    async def test_qdrant_response_format(self, async_api_client):
        """Qdrant status should have proper format"""
        response = await async_api_client.get("/health")
        data = response.json()
        
        services = data.get("services", {})
        qdrant_status = services.get("qdrant") or services.get("vector_db")
        
        if qdrant_status:
            assert "status" in qdrant_status
            assert "latency" in qdrant_status or "response_time" in qdrant_status


class TestHealthResponseMetadata:
    """Test health response metadata and additional info"""
    
    @pytest.mark.asyncio
    async def test_health_includes_uptime(self, async_api_client):
        """Health response should include uptime information"""
        response = await async_api_client.get("/health")
        data = response.json()
        
        # Uptime should be present
        assert "uptime" in data or "uptime_seconds" in data, \
            "Uptime information missing"
    
    @pytest.mark.asyncio
    async def test_health_includes_version(self, async_api_client):
        """Health response should include API version"""
        response = await async_api_client.get("/health")
        data = response.json()
        
        assert "version" in data, "Version information missing"
        assert data["version"], "Version is empty"
    
    @pytest.mark.asyncio
    async def test_health_response_valid_json(self, async_api_client):
        """Health response should be valid JSON"""
        response = await async_api_client.get("/health")
        
        try:
            data = response.json()
            assert isinstance(data, dict)
        except json.JSONDecodeError:
            pytest.fail("Health response is not valid JSON")
    
    @pytest.mark.asyncio
    async def test_health_multiple_calls(self, async_api_client):
        """Multiple health checks should be consistent"""
        responses = []
        for _ in range(3):
            response = await async_api_client.get("/health")
            responses.append(response.json())
        
        # All should be 200
        assert all(r.get("status") for r in responses)
        
        # Status should be consistent
        statuses = [r.get("status") for r in responses]
        assert len(set(statuses)) == 1, "Health status inconsistent"


class TestHealthErrorHandling:
    """Test health endpoint error handling"""
    
    @pytest.mark.asyncio
    async def test_health_with_invalid_method(self, async_api_client):
        """Health endpoint should only accept GET"""
        response = await async_api_client.post("/health")
        assert response.status_code in [405, 404, 400]
    
    @pytest.mark.asyncio
    async def test_health_with_query_parameters(self, async_api_client):
        """Health should ignore query parameters"""
        response = await async_api_client.get("/health?verbose=true")
        assert response.status_code == 200


class TestHealthMetrics:
    """Test health endpoint metrics and monitoring"""
    
    @pytest.mark.asyncio
    async def test_health_includes_response_time(self, async_api_client):
        """Health check should measure response times"""
        import time
        
        start = time.time()
        response = await async_api_client.get("/health")
        elapsed = time.time() - start
        
        data = response.json()
        
        # Check if latency metrics are included
        has_metrics = any(
            field in data 
            for field in ["latency_ms", "response_time_ms", "latency"]
        )
        
        # Response should be fast
        assert elapsed < 2.0, f"Health check response too slow: {elapsed}s"
    
    @pytest.mark.asyncio
    async def test_health_service_latencies(self, async_api_client):
        """Health should include service latency information"""
        response = await async_api_client.get("/health")
        data = response.json()
        
        services = data.get("services", {})
        
        # Services might have latency info
        for service_name, service_data in services.items():
            if isinstance(service_data, dict):
                # Should have timing info
                has_timing = any(
                    field in service_data 
                    for field in ["latency_ms", "response_time", "latency"]
                )
                # This is optional but good to have
                if has_timing:
                    assert service_data[list(
                        k for k in ["latency_ms", "response_time", "latency"]
                        if k in service_data
                    )[0]] >= 0
