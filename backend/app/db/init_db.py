"""Database initialization utilities."""

import logging

from sqlalchemy import text

from app.db.session import engine
from app.models import Base  # noqa: F401 — ensure all ORM models are registered on Base.metadata

logger = logging.getLogger(__name__)


def init_db() -> None:
    """
    Initialize database by creating all tables.

    This should be called once on application startup or during setup.
    """
    logger.info("Initializing database...")
    Base.metadata.create_all(bind=engine)
    logger.info("✓ Database tables created successfully")


async def check_db_connection() -> bool:
    """
    Check if database connection is available.

    Returns:
        True if connection successful, False otherwise
    """
    try:
        from app.db.session import get_db_connection

        conn = await get_db_connection()
        await conn.execute(text("SELECT 1"))
        logger.info("✓ Database connection successful")
        return True
    except Exception as e:
        logger.error(f"✗ Database connection failed: {str(e)}")
        return False
