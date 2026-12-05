-- ============================================================================
-- GhostForge AI - PostgreSQL Schema Note
-- ============================================================================
-- Legacy UUID-keyed multi-schema DDL has been retired to avoid conflicts with
-- the application ORM models (`public` schema, integer primary keys).
-- Run Alembic migrations instead:
--   cd backend && alembic upgrade head
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE SCHEMA IF NOT EXISTS ghostforge;
