"""
GhostForge AI - Integration Test Configuration
Provides fixtures for database, Redis, and FastAPI client testing
"""

import os
import asyncio
import pytest
from typing import Generator, AsyncGenerator
from datetime import datetime
import logging

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import (
    create_async_engine,
    AsyncSession,
    async_sessionmaker,
)
from sqlalchemy.pool import NullPool
import redis
from fastapi.testclient import TestClient
import httpx

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# ============================================================================
# Database Fixtures
# ============================================================================

@pytest.fixture(scope="session")
def event_loop():
    """Create event loop for async tests"""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="session")
def database_url() -> str:
    """Get test database URL from environment or use default"""
    test_db_url = os.getenv(
        "TEST_DATABASE_URL",
        "postgresql+asyncpg://postgres:postgres@localhost:5432/ghostforge_test"
    )
    return test_db_url


@pytest.fixture(scope="session")
async def engine(database_url: str):
    """Create test database engine"""
    # Use NullPool to avoid connection pooling issues in tests
    engine = create_async_engine(
        database_url,
        echo=os.getenv("SQL_ECHO", "false").lower() == "true",
        poolclass=NullPool,
        connect_args={
            "timeout": 30,
            "command_timeout": 30,
        }
    )
    
    logger.info(f"Connecting to test database: {database_url}")
    
    # Test connection
    async with engine.begin() as conn:
        await conn.execute(sa.text("SELECT 1"))
    
    yield engine
    
    await engine.dispose()


@pytest.fixture(scope="session")
def session_factory(engine):
    """Create session factory for tests"""
    return async_sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )


@pytest.fixture
async def db_session(session_factory) -> AsyncGenerator[AsyncSession, None]:
    """
    Provide a database session for individual tests
    Automatically rolls back after test completion
    """
    async with session_factory() as session:
        async with session.begin():
            try:
                yield session
            finally:
                # Rollback to clean up
                await session.rollback()


@pytest.fixture
async def clean_database(engine):
    """
    Clean database before and after test
    Useful for integration tests that need a clean state
    """
    # Clean before test
    async with engine.begin() as conn:
        # Get all tables
        tables = await conn.run_sync(
            lambda sync_conn: sa.inspect(sync_conn).get_table_names()
        )
        
        # Truncate all tables
        for table in tables:
            await conn.execute(sa.text(f"TRUNCATE TABLE {table} CASCADE"))
    
    yield
    
    # Clean after test
    async with engine.begin() as conn:
        tables = await conn.run_sync(
            lambda sync_conn: sa.inspect(sync_conn).get_table_names()
        )
        for table in tables:
            await conn.execute(sa.text(f"TRUNCATE TABLE {table} CASCADE"))


# ============================================================================
# Redis Fixtures
# ============================================================================

@pytest.fixture(scope="session")
def redis_url() -> str:
    """Get test Redis URL from environment or use default"""
    return os.getenv("TEST_REDIS_URL", "redis://localhost:6379/1")


@pytest.fixture(scope="session")
def redis_client(redis_url: str):
    """Create Redis client for tests"""
    logger.info(f"Connecting to test Redis: {redis_url}")
    
    # Parse Redis URL
    import urllib.parse
    parsed = urllib.parse.urlparse(redis_url)
    
    try:
        client = redis.Redis(
            host=parsed.hostname or "localhost",
            port=parsed.port or 6379,
            db=int(parsed.path.strip("/") or "1"),
            decode_responses=True,
            socket_connect_timeout=10,
        )
        
        # Test connection
        client.ping()
        logger.info("Redis connection successful")
        
    except Exception as e:
        logger.warning(f"Redis connection failed: {e}")
        pytest.skip("Redis not available")
    
    yield client
    
    # Cleanup
    try:
        client.flushdb()
        client.close()
    except Exception as e:
        logger.error(f"Redis cleanup error: {e}")


@pytest.fixture
def redis_clean(redis_client):
    """
    Provide clean Redis database for test
    Clears cache before and after
    """
    redis_client.flushdb()
    yield redis_client
    redis_client.flushdb()


# ============================================================================
# FastAPI Client Fixtures
# ============================================================================

@pytest.fixture
def api_client() -> TestClient:
    """
    Provide FastAPI test client
    Configure as needed for your backend
    """
    # Import backend app here to avoid circular imports
    try:
        from backend.app.main import app
        return TestClient(app)
    except ImportError:
        pytest.skip("Backend app not available")


@pytest.fixture
async def async_api_client() -> AsyncGenerator:
    """
    Provide async FastAPI test client (httpx)
    Use for testing async endpoints
    """
    try:
        from backend.app.main import app
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            yield client
    except ImportError:
        pytest.skip("Backend app not available")


# ============================================================================
# Markers and Hooks
# ============================================================================

def pytest_configure(config):
    """Register custom pytest markers"""
    config.addinivalue_line(
        "markers",
        "integration: Integration tests requiring external services"
    )
    config.addinivalue_line(
        "markers",
        "database: Tests requiring database access"
    )
    config.addinivalue_line(
        "markers",
        "redis: Tests requiring Redis access"
    )
    config.addinivalue_line(
        "markers",
        "slow: Slow running tests"
    )


@pytest.fixture(autouse=True)
def reset_environment():
    """Reset environment between tests"""
    original_env = os.environ.copy()
    yield
    # Restore original environment
    os.environ.clear()
    os.environ.update(original_env)


# ============================================================================
# Utility Fixtures
# ============================================================================

@pytest.fixture
def timestamp():
    """Provide current timestamp"""
    return datetime.utcnow()


@pytest.fixture
def sample_data():
    """Provide sample data for tests"""
    return {
        "user": {
            "email": "test@example.com",
            "username": "testuser",
            "full_name": "Test User",
        },
        "item": {
            "name": "Test Item",
            "description": "A test item for testing",
        },
    }


@pytest.fixture(scope="session", autouse=True)
def test_session_setup():
    """Setup for entire test session"""
    logger.info("Starting test session")
    
    # Verify environment
    required_envs = ["DATABASE_URL", "REDIS_URL"]
    missing = [env for env in required_envs if not os.getenv(env)]
    
    if missing:
        logger.warning(f"Missing environment variables: {missing}")
    
    yield
    
    logger.info("Ending test session")


# ============================================================================
# pytest-asyncio Configuration
# ============================================================================

pytest_plugins = ("pytest_asyncio",)
