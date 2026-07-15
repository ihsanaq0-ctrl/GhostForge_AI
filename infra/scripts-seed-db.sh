#!/bin/bash
# ============================================================================
# GhostForge AI - Database Seeding Script
# ============================================================================
# Seeds database with initial test data and configuration
# Usage: ./seed-db.sh [--verbose]
# ============================================================================

set -euo pipefail

# Configuration
VERBOSE="${1:-false}"
SEED_LOG="seed-db-$(date +%Y%m%d_%H%M%S).log"

# Logging functions
log_info() {
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] INFO: $*" | tee -a "$SEED_LOG"
}

log_error() {
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] ERROR: $*" | tee -a "$SEED_LOG" >&2
}

log_success() {
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] SUCCESS: $*" | tee -a "$SEED_LOG"
}

# Verify PostgreSQL connection
log_info "Verifying PostgreSQL connection..."

if ! pg_isready -h localhost -p 5432 > /dev/null 2>&1; then
    log_error "PostgreSQL is not accessible"
    exit 1
fi

log_success "PostgreSQL is accessible"

# ============================================================================
# Seed Users
# ============================================================================
log_info "Seeding test users..."

psql -h localhost -U postgres postgres << 'EOF' >> "$SEED_LOG" 2>&1
INSERT INTO auth.users (username, email, password_hash, is_active)
VALUES
    ('admin', 'admin@ghostforge.local', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LewY5RcmhMYMbPY7q', true),
    ('demo', 'demo@ghostforge.local', '$2b$12$R9h7cIPz0gi.URNNX3kh2OPST9/PgBkqquzi.Ss7KIUgO2t0jWMUm', true),
    ('user1', 'user1@ghostforge.local', '$2b$12$R9h7cIPz0gi.URNNX3kh2OPST9/PgBkqquzi.Ss7KIUgO2t0jWMUm', true),
    ('user2', 'user2@ghostforge.local', '$2b$12$R9h7cIPz0gi.URNNX3kh2OPST9/PgBkqquzi.Ss7KIUgO2t0jWMUm', true)
ON CONFLICT (username) DO NOTHING;
EOF

if [[ $? -eq 0 ]]; then
    USER_COUNT=$(psql -h localhost -U postgres postgres -t -c "SELECT COUNT(*) FROM auth.users;" 2>/dev/null || echo "0")
    log_success "Seeded $USER_COUNT users"
else
    log_error "Failed to seed users"
fi

# ============================================================================
# Seed Agents
# ============================================================================
log_info "Seeding test agents..."

psql -h localhost -U postgres postgres << 'EOF' >> "$SEED_LOG" 2>&1
INSERT INTO agents.agents (name, description, agent_type, status, is_active)
VALUES
    ('Research Agent', 'Specialized in information research and analysis', 'research', 'active', true),
    ('Code Agent', 'Handles code generation and debugging', 'coding', 'active', true),
    ('Analytics Agent', 'Performs data analysis and reporting', 'analytics', 'active', true),
    ('Planning Agent', 'Helps with project planning and organization', 'planning', 'inactive', true),
    ('Monitoring Agent', 'Monitors system health and metrics', 'monitoring', 'active', true)
ON CONFLICT DO NOTHING;
EOF

if [[ $? -eq 0 ]]; then
    AGENT_COUNT=$(psql -h localhost -U postgres postgres -t -c "SELECT COUNT(*) FROM agents.agents;" 2>/dev/null || echo "0")
    log_success "Seeded $AGENT_COUNT agents"
else
    log_error "Failed to seed agents"
fi

# ============================================================================
# Seed Conversations
# ============================================================================
log_info "Seeding test conversations..."

psql -h localhost -U postgres postgres << 'EOF' >> "$SEED_LOG" 2>&1
WITH agent_ids AS (
    SELECT id FROM agents.agents LIMIT 1
),
user_ids AS (
    SELECT id FROM auth.users LIMIT 1
)
INSERT INTO memory.conversations (agent_id, user_id, title)
SELECT 
    agent_ids.id,
    user_ids.id,
    'Test Conversation ' || generate_series(1, 3)
FROM agent_ids, user_ids;
EOF

if [[ $? -eq 0 ]]; then
    CONV_COUNT=$(psql -h localhost -U postgres postgres -t -c "SELECT COUNT(*) FROM memory.conversations;" 2>/dev/null || echo "0")
    log_success "Seeded $CONV_COUNT conversations"
else
    log_error "Failed to seed conversations"
fi

# ============================================================================
# Seed Messages
# ============================================================================
log_info "Seeding test messages..."

psql -h localhost -U postgres postgres << 'EOF' >> "$SEED_LOG" 2>&1
WITH conv_ids AS (
    SELECT id FROM memory.conversations LIMIT 1
)
INSERT INTO memory.messages (conversation_id, role, content)
SELECT
    conv_ids.id,
    CASE WHEN (ROW_NUMBER() OVER (ORDER BY generate_series)) % 2 = 0 THEN 'user' ELSE 'assistant' END,
    'Sample message ' || generate_series(1, 5)
FROM conv_ids, LATERAL generate_series(1, 5);
EOF

if [[ $? -eq 0 ]]; then
    MSG_COUNT=$(psql -h localhost -U postgres postgres -t -c "SELECT COUNT(*) FROM memory.messages;" 2>/dev/null || echo "0")
    log_success "Seeded $MSG_COUNT messages"
else
    log_error "Failed to seed messages"
fi

# ============================================================================
# Seed Tasks
# ============================================================================
log_info "Seeding test tasks..."

psql -h localhost -U postgres postgres << 'EOF' >> "$SEED_LOG" 2>&1
WITH agent_ids AS (
    SELECT id FROM agents.agents LIMIT 1
)
INSERT INTO orchestration.tasks (agent_id, name, description, status, priority, payload)
SELECT
    agent_ids.id,
    'Sample Task ' || generate_series(1, 10),
    'Sample task description for task ' || generate_series(1, 10),
    CASE WHEN (ROW_NUMBER() OVER (ORDER BY generate_series)) % 3 = 0 THEN 'pending'
         WHEN (ROW_NUMBER() OVER (ORDER BY generate_series)) % 3 = 1 THEN 'in_progress'
         ELSE 'completed' END,
    (generate_series(1, 10) % 5),
    jsonb_build_object(
        'task_type', 'sample',
        'parameters', jsonb_build_object('timeout', 3600)
    )
FROM agent_ids;
EOF

if [[ $? -eq 0 ]]; then
    TASK_COUNT=$(psql -h localhost -U postgres postgres -t -c "SELECT COUNT(*) FROM orchestration.tasks;" 2>/dev/null || echo "0")
    log_success "Seeded $TASK_COUNT tasks"
else
    log_error "Failed to seed tasks"
fi

# ============================================================================
# Seed API Keys
# ============================================================================
log_info "Seeding test API keys..."

psql -h localhost -U postgres postgres << 'EOF' >> "$SEED_LOG" 2>&1
WITH user_ids AS (
    SELECT id FROM auth.users WHERE username = 'admin'
)
INSERT INTO auth.api_keys (user_id, key_hash, name)
SELECT
    user_ids.id,
    md5('test-key-' || generate_series(1, 3)),
    'Test Key ' || generate_series(1, 3)
FROM user_ids;
EOF

if [[ $? -eq 0 ]]; then
    KEY_COUNT=$(psql -h localhost -U postgres postgres -t -c "SELECT COUNT(*) FROM auth.api_keys;" 2>/dev/null || echo "0")
    log_success "Seeded $KEY_COUNT API keys"
else
    log_error "Failed to seed API keys"
fi

# ============================================================================
# Display seeded data summary
# ============================================================================
log_info "Generating data summary..."

{
    echo ""
    echo "====================================="
    echo "Database Seeding Complete!"
    echo "====================================="
    echo ""
    echo "Seeded Data Summary:"
    echo "==================="
    echo "Users: $(psql -h localhost -U postgres postgres -t -c "SELECT COUNT(*) FROM auth.users;" 2>/dev/null || echo "0")"
    echo "Sessions: $(psql -h localhost -U postgres postgres -t -c "SELECT COUNT(*) FROM auth.sessions;" 2>/dev/null || echo "0")"
    echo "API Keys: $(psql -h localhost -U postgres postgres -t -c "SELECT COUNT(*) FROM auth.api_keys;" 2>/dev/null || echo "0")"
    echo ""
    echo "Agents: $(psql -h localhost -U postgres postgres -t -c "SELECT COUNT(*) FROM agents.agents;" 2>/dev/null || echo "0")"
    echo ""
    echo "Conversations: $(psql -h localhost -U postgres postgres -t -c "SELECT COUNT(*) FROM memory.conversations;" 2>/dev/null || echo "0")"
    echo "Messages: $(psql -h localhost -U postgres postgres -t -c "SELECT COUNT(*) FROM memory.messages;" 2>/dev/null || echo "0")"
    echo ""
    echo "Tasks: $(psql -h localhost -U postgres postgres -t -c "SELECT COUNT(*) FROM orchestration.tasks;" 2>/dev/null || echo "0")"
    echo ""
    echo "Test Credentials:"
    echo "=================="
    echo "Admin - Username: admin"
    echo "Demo - Username: demo"
    echo "User1 - Username: user1"
    echo "User2 - Username: user2"
    echo ""
    echo "Default password for all test users: password"
    echo ""
} | tee -a "$SEED_LOG"

# ============================================================================
# Verbose Output (if requested)
# ============================================================================
if [[ "$VERBOSE" == "true" ]]; then
    log_info "Detailed data listing:"
    
    echo "Users:" | tee -a "$SEED_LOG"
    psql -h localhost -U postgres postgres -c "SELECT id, username, email, is_active FROM auth.users;" | tee -a "$SEED_LOG"
    
    echo "Agents:" | tee -a "$SEED_LOG"
    psql -h localhost -U postgres postgres -c "SELECT id, name, agent_type, status FROM agents.agents;" | tee -a "$SEED_LOG"
fi

log_success "Database seeding completed"
log_info "Seed log saved to: $SEED_LOG"

exit 0
