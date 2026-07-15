#!/bin/bash
# ============================================================================
# GhostForge AI - Qdrant Initialization Script
# ============================================================================
# Sets up Qdrant vector database with collections and health checks
# Usage: ./init-qdrant.sh [qdrant-url] [api-key]
# ============================================================================

set -euo pipefail

# Configuration
QDRANT_URL="${1:-http://localhost:6333}"
QDRANT_API_KEY="${2:-qdrant-api-key-change-me}"
LOG_FILE="qdrant-init-$(date +%Y%m%d_%H%M%S).log"

# Logging functions
log_info() {
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] INFO: $*" | tee -a "$LOG_FILE"
}

log_error() {
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] ERROR: $*" | tee -a "$LOG_FILE" >&2
}

log_success() {
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] SUCCESS: $*" | tee -a "$LOG_FILE"
}

# Trap errors
trap 'log_error "Qdrant initialization failed"; exit 1' ERR

log_info "Starting Qdrant initialization"
log_info "Qdrant URL: $QDRANT_URL"

# Check if Qdrant is accessible
log_info "Checking Qdrant connectivity..."
for i in {1..30}; do
    if curl -s -f "${QDRANT_URL}/health" > /dev/null 2>&1; then
        log_success "Qdrant is accessible"
        break
    fi
    if [[ $i -eq 30 ]]; then
        log_error "Qdrant is not accessible after 30 attempts"
        exit 1
    fi
    log_info "Attempt $i/30: Waiting for Qdrant..."
    sleep 2
done

# Get Qdrant version
log_info "Retrieving Qdrant version..."
VERSION=$(curl -s -H "api-key: ${QDRANT_API_KEY}" "${QDRANT_URL}/config/version" | jq -r '.title // "unknown"' 2>/dev/null || echo "unknown")
log_success "Qdrant version: $VERSION"

# Create embedding collection for agent conversations
log_info "Creating conversation embeddings collection..."
curl -s -X PUT "${QDRANT_URL}/collections/conversation_embeddings" \
  -H "api-key: ${QDRANT_API_KEY}" \
  -H "Content-Type: application/json" \
  -d '{
    "vectors": {
      "size": 1536,
      "distance": "Cosine"
    },
    "optimizers_config": {
      "default_segment_number": 5,
      "min_segment_number": 3,
      "max_segment_number": 10,
      "indexing_threshold": 20000,
      "flush_interval_sec": 30,
      "max_optimization_threads": 4
    },
    "replication_factor": 1,
    "write_consistency_factor": 1,
    "on_disk_payload": false,
    "hnsw_config": {
      "m": 16,
      "ef_construct": 200,
      "full_scan_threshold": 10000,
      "max_indexing_threads": 0,
      "on_disk": false
    }
  }' >> "$LOG_FILE" 2>&1 || log_error "Failed to create conversation embeddings collection"

log_success "Conversation embeddings collection created"

# Create agent memory collection
log_info "Creating agent memory collection..."
curl -s -X PUT "${QDRANT_URL}/collections/agent_memory" \
  -H "api-key: ${QDRANT_API_KEY}" \
  -H "Content-Type: application/json" \
  -d '{
    "vectors": {
      "size": 1536,
      "distance": "Cosine"
    },
    "payload_schema": {
      "agent_id": {"type": "keyword"},
      "memory_type": {"type": "keyword"},
      "timestamp": {"type": "integer"},
      "relevance_score": {"type": "float"}
    }
  }' >> "$LOG_FILE" 2>&1 || log_error "Failed to create agent memory collection"

log_success "Agent memory collection created"

# Create knowledge base collection
log_info "Creating knowledge base collection..."
curl -s -X PUT "${QDRANT_URL}/collections/knowledge_base" \
  -H "api-key: ${QDRANT_API_KEY}" \
  -H "Content-Type: application/json" \
  -d '{
    "vectors": {
      "size": 1536,
      "distance": "Cosine"
    },
    "payload_schema": {
      "document_id": {"type": "keyword"},
      "source": {"type": "keyword"},
      "created_at": {"type": "integer"}
    }
  }' >> "$LOG_FILE" 2>&1 || log_error "Failed to create knowledge base collection"

log_success "Knowledge base collection created"

# Create task embeddings collection
log_info "Creating task embeddings collection..."
curl -s -X PUT "${QDRANT_URL}/collections/task_embeddings" \
  -H "api-key: ${QDRANT_API_KEY}" \
  -H "Content-Type: application/json" \
  -d '{
    "vectors": {
      "size": 1536,
      "distance": "Cosine"
    },
    "payload_schema": {
      "task_id": {"type": "keyword"},
      "agent_id": {"type": "keyword"},
      "priority": {"type": "integer"},
      "created_at": {"type": "integer"}
    }
  }' >> "$LOG_FILE" 2>&1 || log_error "Failed to create task embeddings collection"

log_success "Task embeddings collection created"

# Verify collections
log_info "Verifying collections..."
COLLECTIONS=$(curl -s -H "api-key: ${QDRANT_API_KEY}" "${QDRANT_URL}/collections" | jq '.result.collections | length' 2>/dev/null || echo "0")
log_success "Collections created: $COLLECTIONS"

# Health check
log_info "Running health checks..."
HEALTH=$(curl -s "${QDRANT_URL}/health" | jq '.status' 2>/dev/null || echo "unknown")
log_success "Qdrant health status: $HEALTH"

# Display initialization summary
{
    echo ""
    echo "Qdrant Initialization Summary"
    echo "============================="
    echo "URL: $QDRANT_URL"
    echo "Version: $VERSION"
    echo "Collections: $COLLECTIONS"
    echo "Status: $HEALTH"
    echo ""
    echo "Collections:"
    echo "  - conversation_embeddings (1536 dimensions, Cosine distance)"
    echo "  - agent_memory (1536 dimensions, Cosine distance)"
    echo "  - knowledge_base (1536 dimensions, Cosine distance)"
    echo "  - task_embeddings (1536 dimensions, Cosine distance)"
    echo ""
    echo "API Endpoint: $QDRANT_URL"
    echo "API Key: ${QDRANT_API_KEY:0:10}..."
    echo ""
} | tee -a "$LOG_FILE"

log_success "Qdrant initialization complete"
exit 0
