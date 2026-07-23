-- ============================================================================
-- GhostForge AI - PostgreSQL Initialization Script
-- ============================================================================
-- This script sets up the initial database structure, extensions, and schemas
-- ============================================================================

-- Create required extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_stat_statements";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ============================================================================
-- Create schemas
-- ============================================================================
CREATE SCHEMA IF NOT EXISTS ghostforge;
CREATE SCHEMA IF NOT EXISTS auth;
CREATE SCHEMA IF NOT EXISTS agents;
CREATE SCHEMA IF NOT EXISTS memory;
CREATE SCHEMA IF NOT EXISTS orchestration;

-- Set search path
ALTER DATABASE postgres SET search_path TO public, ghostforge, auth, agents, memory, orchestration;

-- ============================================================================
-- Create tables: Authentication
-- ============================================================================
CREATE TABLE IF NOT EXISTS auth.users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username VARCHAR(255) NOT NULL UNIQUE,
    email VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    is_active BOOLEAN DEFAULT true,
    last_login TIMESTAMP WITH TIME ZONE
);

CREATE TABLE IF NOT EXISTS auth.sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    token VARCHAR(255) NOT NULL UNIQUE,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    is_active BOOLEAN DEFAULT true
);

CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON auth.sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_sessions_token ON auth.sessions(token);

-- ============================================================================
-- Create tables: Agents
-- ============================================================================
CREATE TABLE IF NOT EXISTS agents.agents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(255) NOT NULL,
    description TEXT,
    agent_type VARCHAR(100) NOT NULL,
    config JSONB,
    status VARCHAR(50) DEFAULT 'inactive',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    created_by UUID REFERENCES auth.users(id),
    is_active BOOLEAN DEFAULT true
);

CREATE TABLE IF NOT EXISTS agents.agent_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id UUID NOT NULL REFERENCES agents.agents(id) ON DELETE CASCADE,
    log_level VARCHAR(20),
    message TEXT,
    metadata JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_agents_status ON agents.agents(status);
CREATE INDEX IF NOT EXISTS idx_agent_logs_agent_id ON agents.agent_logs(agent_id);
CREATE INDEX IF NOT EXISTS idx_agent_logs_created_at ON agents.agent_logs(created_at);

-- ============================================================================
-- Create tables: Memory
-- ============================================================================
CREATE TABLE IF NOT EXISTS memory.conversations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id UUID NOT NULL REFERENCES agents.agents(id) ON DELETE CASCADE,
    user_id UUID REFERENCES auth.users(id),
    title VARCHAR(255),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS memory.messages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id UUID NOT NULL REFERENCES memory.conversations(id) ON DELETE CASCADE,
    role VARCHAR(50) NOT NULL,
    content TEXT NOT NULL,
    metadata JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_conversations_agent_id ON memory.conversations(agent_id);
CREATE INDEX IF NOT EXISTS idx_conversations_user_id ON memory.conversations(user_id);
CREATE INDEX IF NOT EXISTS idx_messages_conversation_id ON memory.messages(conversation_id);

-- ============================================================================
-- Create tables: Orchestration
-- ============================================================================
CREATE TABLE IF NOT EXISTS orchestration.tasks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id UUID NOT NULL REFERENCES agents.agents(id),
    name VARCHAR(255) NOT NULL,
    description TEXT,
    status VARCHAR(50) DEFAULT 'pending',
    priority INTEGER DEFAULT 0,
    retry_count INTEGER DEFAULT 0,
    max_retries INTEGER DEFAULT 3,
    payload JSONB,
    result JSONB,
    error_message TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    started_at TIMESTAMP WITH TIME ZONE,
    completed_at TIMESTAMP WITH TIME ZONE,
    scheduled_for TIMESTAMP WITH TIME ZONE
);

CREATE INDEX IF NOT EXISTS idx_tasks_agent_id ON orchestration.tasks(agent_id);
CREATE INDEX IF NOT EXISTS idx_tasks_status ON orchestration.tasks(status);
CREATE INDEX IF NOT EXISTS idx_tasks_scheduled_for ON orchestration.tasks(scheduled_for);
CREATE INDEX IF NOT EXISTS idx_tasks_created_at ON orchestration.tasks(created_at);

-- ============================================================================
-- Create audit tables
-- ============================================================================
CREATE TABLE IF NOT EXISTS ghostforge.audit_log (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    table_name VARCHAR(255) NOT NULL,
    record_id UUID,
    action VARCHAR(50) NOT NULL,
    user_id UUID REFERENCES auth.users(id),
    old_values JSONB,
    new_values JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_audit_log_table_name ON ghostforge.audit_log(table_name);
CREATE INDEX IF NOT EXISTS idx_audit_log_user_id ON ghostforge.audit_log(user_id);
CREATE INDEX IF NOT EXISTS idx_audit_log_created_at ON ghostforge.audit_log(created_at);

-- ============================================================================
-- Health check views
-- ============================================================================
CREATE OR REPLACE VIEW ghostforge.health_check AS
SELECT
    'database' AS component,
    'healthy' AS status,
    CURRENT_TIMESTAMP AS checked_at,
    current_database() AS detail;

-- ============================================================================
-- Grant permissions
-- ============================================================================
GRANT CONNECT ON DATABASE postgres TO public;
GRANT USAGE ON SCHEMA ghostforge TO public;
GRANT USAGE ON SCHEMA auth TO public;
GRANT USAGE ON SCHEMA agents TO public;
GRANT USAGE ON SCHEMA memory TO public;
GRANT USAGE ON SCHEMA orchestration TO public;

-- ============================================================================
-- Finalize
-- ============================================================================
COMMIT;

-- Insert default admin user (password should be changed in production)
-- Default credentials: admin / change-me-immediately
INSERT INTO auth.users (username, email, password_hash, is_active)
VALUES (
    'admin',
    'admin@ghostforge.local',
    '$2b$12$H5qgKJzqfKwNE8t8tRnXXeJ5H0nKqL5K5L5L5L5L5L5L5L5L5L5L5L5',
    true
)
ON CONFLICT (username) DO NOTHING;
