"""Database dependencies for FastAPI.

This module re-exports the ``get_db`` dependency from
:mod:`app.db.session` which is the canonical async engine
(with pool_pre_ping enabled).

Keeping this alias avoids breaking existing imports across the
codebase while consolidating down to one engine definition.
"""

from app.db.session import engine, async_engine, AsyncSessionLocal, get_db

__all__ = ["engine", "async_engine", "AsyncSessionLocal", "get_db"]
