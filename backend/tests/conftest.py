"""Pytest fixtures for integration tests."""

import pytest
from httpx import AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

from app.main import app
from app.core.config import settings
from app.models import Base, User, Organization, Role, Permission
from app.core.security import password_manager, jwt_manager

# ── SQLite compatibility for PostgreSQL-specific types ──────────────────
# When running tests with SQLite (in-memory), columns that use PostgreSQL-
# specific types (UUID, ARRAY, JSONB) need to be handled transparently.
# We register sqlalchemy.ext.compiler @compiles handlers so the SQLite
# dialect knows how to render these PostgreSQL types.

from sqlalchemy import types as sa_types
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.dialects.postgresql import UUID as PgUUID, ARRAY as PgARRAY, JSONB as PgJSONB


@compiles(PgUUID, "sqlite")
def _compile_pg_uuid_sqlite(element, compiler, **kw):
    return "VARCHAR(36)"


@compiles(PgARRAY, "sqlite")
def _compile_pg_array_sqlite(element, compiler, **kw):
    return "TEXT"


@compiles(PgJSONB, "sqlite")
def _compile_pg_jsonb_sqlite(element, compiler, **kw):
    return "JSON"


# Database fixtures

@pytest.fixture(autouse=True)
def _reset_rate_limiter_storage():
    """Ensure slowapi rate-limit counters reset cleanly between tests."""
    from app.core.limiter import limiter

    try:
        limiter._storage.reset()
    except Exception:
        pass
    yield


@pytest.fixture(scope="session")
def event_loop():
    """Create event loop for async tests."""
    import asyncio
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="function")
async def test_engine():
    """Create test database engine."""
    # Use in-memory SQLite for testing
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        echo=False,
    )

    # Create all tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield engine

    # Clean up
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.fixture(scope="function")
async def db(test_engine) -> AsyncSession:
    """Create database session for tests."""
    async_session = async_sessionmaker(
        test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    async with async_session() as session:
        yield session


# HTTP client fixtures

@pytest.fixture(scope="function")
async def client(db: AsyncSession) -> AsyncClient:
    """Create HTTP client for testing."""
    # Override get_db dependency to use test database
    from app.dependencies.database import get_db

    async def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    async with AsyncClient(app=app, base_url="http://test") as client:
        yield client

    app.dependency_overrides.clear()


# User fixtures

@pytest.fixture(scope="function")
async def test_user(db: AsyncSession) -> User:
    """Create a test user."""
    from app.repositories import UserRepository

    user_repo = UserRepository(db)
    user = await user_repo.create({
        "email": "testuser@example.com",
        "username": "testuser",
        "full_name": "Test User",
        "password_hash": password_manager.hash_password("testpassword123"),
        "is_active": True,
        "is_verified": True,
        "is_superuser": False,
        "mfa_enabled": False,
    })

    return user


@pytest.fixture(scope="function")
async def test_organization(db: AsyncSession) -> Organization:
    """Create a test organization."""
    from app.repositories import OrganizationRepository

    org_repo = OrganizationRepository(db)
    org = await org_repo.create({
        "name": "Test Organization",
        "slug": "test-org",
        "description": "Test organization for testing",
        "max_users": 100,
        "max_teams": 50,
        "max_projects": 100,
    })

    return org


@pytest.fixture(scope="function")
async def test_role(db: AsyncSession) -> Role:
    """Create a test role."""
    from app.repositories import RoleRepository

    role_repo = RoleRepository(db)
    role = await role_repo.create({
        "name": "Test Role",
        "description": "Test role for testing",
    })

    return role


# Token fixtures

@pytest.fixture(scope="function")
def access_token(test_user: User) -> str:
    """Create an access token for test user."""
    token = jwt_manager.create_access_token(
        data={
            "sub": str(test_user.id),
            "email": test_user.email,
            "username": test_user.username,
            "is_superuser": test_user.is_superuser,
        }
    )
    return token


@pytest.fixture(scope="function")
def refresh_token(test_user: User) -> str:
    """Create a refresh token for test user."""
    token = jwt_manager.create_refresh_token(
        data={"sub": str(test_user.id)}
    )
    return token


# Alert fixtures

@pytest.fixture(scope="function")
async def test_alerts(db: AsyncSession):
    """Create test alerts for alert endpoint testing."""
    from app.models import Alert, AlertSeverity, AlertStatus
    from app.repositories import AlertRepository

    alert_repo = AlertRepository(db)

    alerts = []
    severities = [AlertSeverity.CRITICAL, AlertSeverity.HIGH, AlertSeverity.MEDIUM]
    statuses = [AlertStatus.NEW, AlertStatus.INVESTIGATING, AlertStatus.DISMISSED]

    for i, severity in enumerate(severities):
        alert = await alert_repo.create({
            "alert_hash": f"hash_{i}",
            "source": "wazuh" if i % 2 == 0 else "velociraptor",
            "source_id": f"evt_{i}",
            "severity": severity,
            "status": statuses[i],
            "title": f"Test Alert {i}",
            "description": f"Test alert description {i}",
            "event_data": {
                "host": f"workstation-{i:02d}",
                "process_name": "powershell.exe" if i % 2 == 0 else "cmd.exe",
            },
            "mitre_tactics": ["Execution"],
            "mitre_techniques": ["T1059.001"],
            "confidence": 50 + (i * 10),
            "event_timestamp": "2026-06-29T10:00:00Z",
            "is_false_positive": False,
        })
        alerts.append(alert)

    return alerts
