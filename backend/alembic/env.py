"""Alembic environment configuration - auto-migration support for all Phase 1 models."""

import logging
import sys
from pathlib import Path

from alembic import context
from sqlalchemy import engine_from_config, pool

# Add backend to Python path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.core.config import settings
from app.models import Base  # noqa: F401 — imports all ORM models onto Base.metadata

logger = logging.getLogger("alembic.env")

# Alembic Config object
config = context.config

# Override sqlalchemy.url with our settings unless explicitly overridden by caller/tests
configured_url = (config.get_main_option("sqlalchemy.url") or "").strip()
if not configured_url or configured_url == "postgresql://user:pass@localhost:5432/dbname":
    db_url = (
        settings.DATABASE_URL
        .replace("+asyncpg", "+psycopg2")
        .replace("+aiosqlite", "")
    )
    config.set_main_option("sqlalchemy.url", db_url)
elif "+asyncpg" in configured_url or "+aiosqlite" in configured_url:
    config.set_main_option(
        "sqlalchemy.url",
        configured_url.replace("+asyncpg", "+psycopg2").replace("+aiosqlite", ""),
    )

# Target metadata for auto-generation
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode (emit SQL without connecting)."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations against a live database."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
