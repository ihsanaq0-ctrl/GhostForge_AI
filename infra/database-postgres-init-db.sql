-- ============================================================================
-- GhostForge AI - PostgreSQL Bootstrap Initialization Script
-- ============================================================================
-- Bootstraps extensions and operational health view only.
-- Application tables and schemas in `public` are owned and migrated
-- exclusively by Alembic (`cd backend && alembic upgrade head`).
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

CREATE SCHEMA IF NOT EXISTS ghostforge;

CREATE OR REPLACE VIEW ghostforge.health_check AS
SELECT
    'database' AS component,
    'healthy' AS status,
    CURRENT_TIMESTAMP AS checked_at,
    current_database() AS detail;
