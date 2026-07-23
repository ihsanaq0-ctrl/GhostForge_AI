-- ============================================================================
-- GhostForge AI - PostgreSQL Schema Initialization
-- ============================================================================
-- This script contains additional schema setup for application tables
-- ============================================================================

-- Enable UUID generation
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ============================================================================
-- Application: User Profiles
-- ============================================================================
CREATE TABLE IF NOT EXISTS auth.user_profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL UNIQUE REFERENCES auth.users(id) ON DELETE CASCADE,
    first_name VARCHAR(255),
    last_name VARCHAR(255),
    avatar_url VARCHAR(500),
    bio TEXT,
    preferences JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_user_profiles_user_id ON auth.user_profiles(user_id);

-- ============================================================================
-- Application: API Keys
-- ============================================================================
CREATE TABLE IF NOT EXISTS auth.api_keys (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    key_hash VARCHAR(255) NOT NULL UNIQUE,
    name VARCHAR(255) NOT NULL,
    last_used_at TIMESTAMP WITH TIME ZONE,
    expires_at TIMESTAMP WITH TIME ZONE,
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_api_keys_user_id ON auth.api_keys(user_id);
CREATE INDEX IF NOT EXISTS idx_api_keys_key_hash ON auth.api_keys(key_hash);

-- ============================================================================
-- Vector Embeddings for RAG/Memory
-- ============================================================================
CREATE TABLE IF NOT EXISTS memory.embeddings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id UUID NOT NULL REFERENCES memory.conversations(id) ON DELETE CASCADE,
    message_id UUID REFERENCES memory.messages(id) ON DELETE CASCADE,
    embedding_type VARCHAR(50) DEFAULT 'openai',
    vector_dimension INTEGER,
    metadata JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_embeddings_conversation_id ON memory.embeddings(conversation_id);
CREATE INDEX IF NOT EXISTS idx_embeddings_message_id ON memory.embeddings(message_id);

-- ============================================================================
-- Agent Configurations & Versions
-- ============================================================================
CREATE TABLE IF NOT EXISTS agents.agent_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id UUID NOT NULL REFERENCES agents.agents(id) ON DELETE CASCADE,
    version INTEGER NOT NULL,
    config JSONB NOT NULL,
    description TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    created_by UUID REFERENCES auth.users(id),
    UNIQUE(agent_id, version)
);

CREATE INDEX IF NOT EXISTS idx_agent_versions_agent_id ON agents.agent_versions(agent_id);

-- ============================================================================
-- Task Dependencies
-- ============================================================================
CREATE TABLE IF NOT EXISTS orchestration.task_dependencies (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    task_id UUID NOT NULL REFERENCES orchestration.tasks(id) ON DELETE CASCADE,
    depends_on_task_id UUID NOT NULL REFERENCES orchestration.tasks(id) ON DELETE CASCADE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_task_dependencies_task_id ON orchestration.task_dependencies(task_id);
CREATE INDEX IF NOT EXISTS idx_task_dependencies_depends_on ON orchestration.task_dependencies(depends_on_task_id);

-- ============================================================================
-- Performance views
-- ============================================================================
CREATE OR REPLACE VIEW ghostforge.db_stats AS
SELECT
    'PostgreSQL' AS database_type,
    version() AS version,
    current_database() AS database,
    (SELECT count(*) FROM auth.users) AS total_users,
    (SELECT count(*) FROM agents.agents) AS total_agents,
    (SELECT count(*) FROM orchestration.tasks) AS total_tasks,
    pg_database_size(current_database()) AS database_size;
