# Qdrant Vector Database Setup

## Overview
Qdrant vector database configuration for semantic search and RAG (Retrieval-Augmented Generation) in GhostForge AI.

## Files

### qdrant-config.yaml
Main Qdrant configuration with:
- HTTP and gRPC server settings
- Storage configuration and WAL settings
- Vector similarity search parameters (HNSW)
- Authentication and API key setup
- CORS settings
- Performance tuning parameters
- Optional TLS configuration

### init-qdrant.sh
Qdrant initialization script that:
- Waits for Qdrant to become available
- Creates vector collections for different purposes
- Initializes collection-specific payloads
- Configures HNSW indexing
- Performs health checks
- Displays initialization summary

## Collections

### conversation_embeddings
Stores embeddings of conversation messages for semantic search within agent conversations.
- Dimensions: 1536 (OpenAI embeddings)
- Distance: Cosine similarity
- Purpose: Find similar conversation passages

### agent_memory
Stores agent memory embeddings with metadata for context retrieval.
- Dimensions: 1536
- Distance: Cosine similarity
- Payloads: agent_id, memory_type, timestamp, relevance_score
- Purpose: Semantic memory retrieval for agents

### knowledge_base
Stores document embeddings from knowledge base sources.
- Dimensions: 1536
- Distance: Cosine similarity
- Payloads: document_id, source, created_at
- Purpose: Document retrieval for RAG

### task_embeddings
Stores embeddings of task descriptions for task similarity and routing.
- Dimensions: 1536
- Distance: Cosine similarity
- Payloads: task_id, agent_id, priority, created_at
- Purpose: Task similarity search and optimal agent selection

## Setup Instructions

### Quick Start
```bash
# 1. Start Qdrant container
docker-compose up -d qdrant

# 2. Initialize collections
chmod +x init-qdrant.sh
./init-qdrant.sh http://localhost:6333 your-api-key

# 3. Verify connection
curl -H "api-key: your-api-key" http://localhost:6333/health
```

### Production Configuration

#### 1. Secure the API Key
```yaml
auth:
  api_key: "your-strong-random-api-key-min-32-chars"
```

#### 2. Enable TLS
```yaml
tls:
  enabled: true
  cert_path: "/etc/qdrant/certs/server.crt"
  key_path: "/etc/qdrant/certs/server.key"
```

#### 3. Set Storage Parameters
```yaml
storage:
  storage_path: "/data/qdrant-storage"
  snapshots_path: "/data/qdrant-snapshots"
  wal:
    wal_capacity_mb: 500
```

#### 4. Configure Performance
```yaml
performance:
  indexing_threads: 8
  search_timeout: 10
  max_query_time_seconds: 60
```

## Vector Operations

### Insert Embeddings
```bash
# Add conversation embedding
curl -X PUT "http://localhost:6333/collections/conversation_embeddings/points?wait=true" \
  -H "api-key: your-api-key" \
  -H "Content-Type: application/json" \
  -d '{
    "points": [
      {
        "id": 1,
        "vector": [0.1, 0.2, ..., 1.5],
        "payload": {
          "conversation_id": "conv-123",
          "message_id": "msg-456"
        }
      }
    ]
  }'
```

### Semantic Search
```bash
# Find similar passages
curl -X POST "http://localhost:6333/collections/conversation_embeddings/points/search" \
  -H "api-key: your-api-key" \
  -H "Content-Type: application/json" \
  -d '{
    "vector": [0.1, 0.2, ..., 1.5],
    "limit": 10,
    "with_payload": true
  }'
```

### Filtered Search
```bash
# Search with metadata filter
curl -X POST "http://localhost:6333/collections/agent_memory/points/search" \
  -H "api-key: your-api-key" \
  -H "Content-Type: application/json" \
  -d '{
    "vector": [0.1, 0.2, ..., 1.5],
    "filter": {
      "must": [
        {
          "key": "agent_id",
          "match": {
            "value": "agent-123"
          }
        }
      ]
    },
    "limit": 10
  }'
```

## Monitoring

### Health Check
```bash
curl http://localhost:6333/health
```

### Collection Info
```bash
curl -H "api-key: your-api-key" \
  http://localhost:6333/collections/conversation_embeddings
```

### Vector Count
```bash
curl -H "api-key: your-api-key" \
  http://localhost:6333/collections/conversation_embeddings/points/count
```

### Performance Metrics
```bash
curl -H "api-key: your-api-key" \
  http://localhost:6333/telemetry
```

## Backup and Recovery

### Create Snapshot
```bash
curl -X POST -H "api-key: your-api-key" \
  http://localhost:6333/collections/conversation_embeddings/snapshots
```

### Download Snapshot
```bash
curl -H "api-key: your-api-key" \
  http://localhost:6333/collections/conversation_embeddings/snapshots/snapshot-name \
  --output snapshot.tar.gz
```

### Restore from Snapshot
```bash
curl -X POST -H "api-key: your-api-key" \
  -F "snapshot=@snapshot.tar.gz" \
  http://localhost:6333/collections/conversation_embeddings/recover
```

## HNSW Indexing

The configuration uses HNSW (Hierarchical Navigable Small World) algorithm for efficient similarity search.

### Parameters
- **m**: Number of connections per node (default: 16)
- **ef_construct**: Size of dynamic list during construction (default: 200)
- **ef**: Size of dynamic list during search (default: 400)

### Tuning
```yaml
hnsw_config:
  m: 16              # Larger = better recall, more memory
  ef_construct: 200  # Larger = better index quality, slower build
  full_scan_threshold: 10000  # Use full scan for small collections
```

## Memory Management

### Payload Indexing
Keep indexed fields minimal to reduce memory usage:
```json
{
  "agent_id": "keyword",
  "timestamp": "integer",
  "source": "keyword"
}
```

### Vector Quantization (Optional)
For large-scale deployments:
```yaml
vectors:
  size: 1536
  distance: "Cosine"
  # quantization:
  #   scalar:
  #     type: "int8"
  #     quantile: 0.99
```

## Troubleshooting

### High Memory Usage
```bash
# Check collection sizes
curl -H "api-key: your-api-key" \
  http://localhost:6333/collections

# Reduce index settings
# Lower m, ef_construct values
```

### Slow Searches
```bash
# Check query performance
# Monitor indexing_threads setting
# Consider increasing ef during search
```

### Connection Issues
```bash
# Verify Qdrant is running
curl http://localhost:6333/health

# Check API key
curl -H "api-key: wrong-key" \
  http://localhost:6333/collections  # Should fail with 401
```

## Best Practices

1. **Batch Inserts**: Insert points in batches of 1000+ for better performance
2. **Payload Optimization**: Only store necessary metadata in payloads
3. **Backup Strategy**: Regular snapshots of critical collections
4. **Index Maintenance**: Periodic optimization of collection structures
5. **API Security**: Use strong API keys and firewall rules
6. **Embedding Consistency**: Always use same embedding model for collection

## Related Documentation
- See `TROUBLESHOOTING.md` for common issues
- See `SETUP_GUIDE.md` for complete infrastructure setup
- See `ARCHITECTURE.md` for system architecture overview
