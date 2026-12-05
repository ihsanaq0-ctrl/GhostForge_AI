#!/bin/bash
# ============================================================================
# GhostForge AI - Qdrant Initialization Script
# ============================================================================
# Initializes the Qdrant vector collection expected by `app.rag.config`
# (`ghostforge_memories`, 384 dimensions for BAAI/bge-small-en-v1.5, Cosine).
# Usage: ./qdrant-init-qdrant.sh [qdrant-url] [api-key]
# ============================================================================

set -euo pipefail

QDRANT_URL="${1:-http://localhost:6333}"
QDRANT_API_KEY="${2:-${QDRANT_API_KEY:-}}"
COLLECTION_NAME="${QDRANT_COLLECTION:-ghostforge_memories}"
VECTOR_DIM="${EMBEDDING_DIMENSION:-384}"

AUTH_ARGS=()
if [[ -n "$QDRANT_API_KEY" ]]; then
    AUTH_ARGS=(-H "api-key: ${QDRANT_API_KEY}")
fi

echo "Checking Qdrant connectivity at ${QDRANT_URL}..."
for i in {1..30}; do
    if curl -s -f "${AUTH_ARGS[@]}" "${QDRANT_URL}/healthz" > /dev/null 2>&1 || \
       curl -s -f "${AUTH_ARGS[@]}" "${QDRANT_URL}/collections" > /dev/null 2>&1; then
        break
    fi
    if [[ $i -eq 30 ]]; then
        echo "ERROR: Qdrant is not accessible after 30 attempts" >&2
        exit 1
    fi
    sleep 2
done

echo "Creating collection '${COLLECTION_NAME}' (size=${VECTOR_DIM}, Cosine)..."
curl -s -f -X PUT "${QDRANT_URL}/collections/${COLLECTION_NAME}" \
  "${AUTH_ARGS[@]}" \
  -H "Content-Type: application/json" \
  -d "{
    \"vectors\": {
      \"size\": ${VECTOR_DIM},
      \"distance\": \"Cosine\"
    },
    \"on_disk_payload\": true
  }" > /dev/null

for field in memory_id organization_id memory_type scope tags; do
    curl -s -f -X PUT "${QDRANT_URL}/collections/${COLLECTION_NAME}/index" \
      "${AUTH_ARGS[@]}" \
      -H "Content-Type: application/json" \
      -d "{\"field_name\": \"${field}\", \"field_schema\": \"keyword\"}" > /dev/null || true
done

echo "Qdrant collection '${COLLECTION_NAME}' ready."
exit 0
