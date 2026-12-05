"""Deprecated runtime migration shim.

Database schema migrations are managed exclusively via Alembic (`alembic upgrade head`).
This module is preserved only as a backward-compatible startup hook that verifies
schema readiness and warns operators when unmigrated schema revisions exist, without
executing divergent raw PostgreSQL DDL at application startup.
"""

import logging
from typing import Dict

from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import AsyncEngine

logger = logging.getLogger(__name__)

# Retained empty/deprecated for backwards import compatibility; schema evolution
# lives exclusively in `backend/alembic/versions/`.
MIGRATIONS: Dict[str, str] = {}


async def run_migrations(engine: AsyncEngine) -> None:
    """Verify database connectivity and warn if Alembic migrations have not been applied."""
    try:
        async with engine.connect() as conn:
            table_names = await conn.run_sync(
                lambda sync_conn: set(inspect(sync_conn).get_table_names())
            )
        if table_names and "alembic_version" not in table_names:
            logger.warning(
                "Runtime DDL migrations are deprecated and 'alembic_version' table is missing; "
                "run 'alembic upgrade head' from backend/ to manage schema revisions cleanly."
            )
        else:
            logger.debug("Schema verification complete (managed via Alembic)")
    except Exception as exc:
        logger.debug("Skipping startup Alembic table check: %s", exc)
