"""Database migration utilities — applies schema changes to existing tables.

This is a lightweight alternative to Alembic. Each migration is a
function that applies ALTER TABLE statements to add missing columns.
Migrations are idempotent: they check if a column exists before adding it.
"""

import logging
from typing import Dict

from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

logger = logging.getLogger(__name__)

# ── Migration definitions ───────────────────────────────────────────────
# Each entry is (migration_name, sql_template_for_postgres)
# sql_template should use IF NOT EXISTS / safe patterns when possible.

MIGRATIONS: Dict[str, str] = {
    "v1_add_mfa_fields": """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='users' AND column_name='mfa_enabled'
            ) THEN
                ALTER TABLE users ADD COLUMN mfa_enabled BOOLEAN NOT NULL DEFAULT false;
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='users' AND column_name='mfa_secret'
            ) THEN
                ALTER TABLE users ADD COLUMN mfa_secret VARCHAR(255);
            END IF;
        END $$;
    """,
    "v2_add_password_reset_fields": """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='users' AND column_name='password_reset_token'
            ) THEN
                ALTER TABLE users ADD COLUMN password_reset_token VARCHAR(255);
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='users' AND column_name='password_reset_expires'
            ) THEN
                ALTER TABLE users ADD COLUMN password_reset_expires TIMESTAMPTZ;
            END IF;
        END $$;
    """,
    "v3_fix_locked_until_type": """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='users' AND column_name='locked_until'
                AND data_type = 'character varying'
            ) THEN
                ALTER TABLE users ALTER COLUMN locked_until TYPE TIMESTAMPTZ
                    USING locked_until::TIMESTAMPTZ;
            END IF;
        END $$;
    """,
}


# ── Migration runner ────────────────────────────────────────────────────


async def run_migrations(engine: AsyncEngine) -> None:
    """Run all pending migrations against the database.

    Tracks which migrations have been applied in a ``_migrations`` table.
    Safe to call on every startup — only new migrations are applied.
    """
    # Ensure the migration tracking table exists
    async with engine.connect() as conn:
        await conn.execute(
            text("""
                CREATE TABLE IF NOT EXISTS _migrations (
                    name VARCHAR(255) PRIMARY KEY,
                    applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)
        )
        await conn.commit()

    for name, sql in MIGRATIONS.items():
        # Check if already applied
        async with engine.connect() as conn:
            result = await conn.execute(
                text("SELECT 1 FROM _migrations WHERE name = :name"),
                {"name": name},
            )
            already_applied = result.scalar() is not None

        if already_applied:
            logger.debug(f"Migration '{name}' already applied — skipping")
            continue

        # Apply
        logger.info(f"Applying migration: {name}...")
        try:
            async with engine.connect() as conn:
                await conn.execute(text(sql))
                await conn.execute(
                    text("INSERT INTO _migrations (name) VALUES (:name)"),
                    {"name": name},
                )
                await conn.commit()
            logger.info(f"✓ Migration '{name}' applied successfully")
        except Exception as e:
            logger.error(f"✗ Migration '{name}' failed: {e}")
            raise
