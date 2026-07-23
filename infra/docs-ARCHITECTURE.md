# GhostForge AI - Infrastructure Architecture

## System Overview

GhostForge AI uses a microservices-based architecture with containerized components for scalability, reliability, and ease of deployment.

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────┐
│                      GhostForge AI                          │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐    │
│  │  Frontend    │  │   API Layer  │  │  Agent Core  │    │
│  │  (React)     │  │  (FastAPI)   │  │ (Python)     │    │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘    │
│         │                 │                 │             │
│         └─────────────────┼─────────────────┘             │
│                           │                               │
│         ┌─────────────────┼─────────────────┐             │
│         │                 │                 │             │
│    ┌────▼────┐      ┌────▼────┐     ┌─────▼─────┐       │
│    │PostgreSQL│      │  Redis  │     │  Qdrant   │       │
│    │(Primary  │      │(Cache & │     │(Vector DB)│       │
│    │Database) │      │Sessions)│     │           │       │
│    └──────────┘      └─────────┘     └───────────┘       │
│         │                                                 │
│    ┌────▼─────────────────────────────────────────────┐  │
│    │       Monitoring & Observability Layer           │  │
│    │  ┌─────────┐  ┌────────┐  ┌──────────────┐      │  │
│    │  │Prometheus│ │ Grafana│  │ AlertManager │      │  │
│    │  └─────────┘  └────────┘  └──────────────┘      │  │
│    └─────────────────────────────────────────────────┘  │
│                                                         │
└─────────────────────────────────────────────────────────┘
```

## Component Architecture

### 1. Data Layer

#### PostgreSQL (Primary Database)
- **Purpose**: Primary relational database
- **Port**: 5432
- **Schemas**:
  - `auth`: User authentication and sessions
  - `agents`: Agent definitions and configuration
  - `memory`: Conversation and message storage
  - `orchestration`: Task queuing and scheduling
  - `ghostforge`: Core system tables and audit logs

**Tables**:
```
auth.users
├── username, email, password_hash
├── created_at, updated_at
└── is_active, last_login

auth.sessions
├── user_id, token
├── expires_at, created_at
└── is_active

agents.agents
├── name, description, agent_type
├── config (JSONB)
└── status, created_at

memory.conversations
├── agent_id, user_id, title
└── created_at, updated_at

memory.messages
├── conversation_id
├── role, content, metadata
└── created_at

orchestration.tasks
├── agent_id, name, description
├── status, priority
├── payload, result, error_message
└── created_at, started_at, completed_at
```

#### Redis (Cache & Sessions)
- **Purpose**: Caching and session management
- **Port**: 6379
- **Features**:
  - Session storage with TTL
  - Conversation cache
  - Rate limiting
  - Task queue
  - Configuration cache

**Data Structures**:
```
user:session:{user_id}           → Session data (TTL: 1hr)
conversation:{conv_id}:cache     → Conversation data
agent:config:{agent_id}          → Agent config (TTL: 24hr)
task:queue                       → Task queue (FIFO)
user:requests:{user_id}:{hour}   → Rate limit counter
```

#### Qdrant (Vector Database)
- **Purpose**: Vector embeddings and semantic search
- **Port**: 6333
- **Collections**:
  - `conversation_embeddings`: Message embeddings
  - `agent_memory`: Agent memory embeddings
  - `knowledge_base`: Document embeddings
  - `task_embeddings`: Task embeddings

**Vector Configuration**:
- Dimensions: 1536 (OpenAI embeddings)
- Distance Metric: Cosine similarity
- Indexing: HNSW (Hierarchical Navigable Small World)

### 2. Application Layer

#### API Server
- **Framework**: FastAPI/Flask
- **Port**: 5000
- **Responsibilities**:
  - Request routing
  - Authentication/Authorization
  - Business logic
  - Data validation
  - Error handling

#### Agent Core
- **Framework**: Python async
- **Port**: 5001
- **Responsibilities**:
  - Agent orchestration
  - Task execution
  - Memory management
  - Tool integration

#### Frontend
- **Framework**: React
- **Port**: 3000
- **Responsibilities**:
  - User interface
  - API interaction
  - Real-time updates

### 3. Infrastructure & Observability Layer

#### Monitoring Stack

**Prometheus** (Port: 9090)
- Metrics collection
- Time-series database
- Scrape interval: 15s
- Retention: 30 days

**Grafana** (Port: 3000)
- Visualization
- Dashboards
- Alerting UI
- User management

**AlertManager** (Port: 9093)
- Alert aggregation
- Routing
- Notification management

**Exporters**:
- Node Exporter (Host metrics)
- cAdvisor (Container metrics)
- Postgres Exporter (DB metrics)
- Redis Exporter (Cache metrics)

## Data Flow

### User Interaction Flow
```
User Request
    ↓
Frontend (React)
    ↓
API Server (FastAPI)
    ↓
Cache Check (Redis)
    ├─ Hit → Return
    └─ Miss → Continue
    ↓
Database Query (PostgreSQL)
    ↓
Vector Search (Qdrant) - if needed
    ↓
Cache Update (Redis)
    ↓
Response to Frontend
    ↓
Frontend Render
```

### Agent Execution Flow
```
Task Created
    ↓
Queue (Redis)
    ↓
Agent Core Processing
    ├─ Load Context (Memory + Vector DB)
    ├─ Execute Tools
    └─ Update Memory
    ↓
Store Results (PostgreSQL)
    ↓
Vector Storage (Qdrant)
    ↓
Cache Invalidation (Redis)
    ↓
Task Completion
```

### Monitoring Flow
```
Service/Container
    ↓
Exporter (metrics)
    ↓
Prometheus (scrape & store)
    ↓
Grafana (visualize)
    ├─ Dashboards
    ├─ Alerts
    └─ Notifications
    ↓
AlertManager (route & notify)
```

## Scalability Considerations

### Horizontal Scaling
- **Stateless API servers**: Run multiple instances behind load balancer
- **Agent workers**: Distribute task processing across multiple workers
- **Database replication**: Use PostgreSQL replicas for read scaling

### Vertical Scaling
- **Memory**: Increase Redis and PostgreSQL memory for caching
- **Connections**: Increase database connection pool
- **CPU**: Add more cores for processing-heavy tasks

### Data Persistence
- **Backups**: Automated daily backups of PostgreSQL and Qdrant
- **Replication**: PostgreSQL streaming replication for HA
- **Recovery**: Point-in-time recovery capability

## Security Architecture

### Network Security
```
┌─────────────────────────────────────┐
│  External (Internet)                │
└──────────────┬──────────────────────┘
               │
         ┌─────▼─────┐
         │   Nginx   │ (Reverse Proxy + SSL/TLS)
         └─────┬─────┘
               │
    ┌──────────┼──────────┐
    │          │          │
 [API]     [Frontend]  [Monitor]
    │          │          │
    └──────────┼──────────┘
               │
    ┌──────────▼────────────┐
    │  Internal Network     │
    │  (Docker Bridge)      │
    │                       │
    │  ┌─────────────────┐  │
    │  │   Database      │  │
    │  │  Cache          │  │
    │  │  Vector DB      │  │
    │  └─────────────────┘  │
    └───────────────────────┘
```

### Authentication & Authorization
- JWT tokens for API authentication
- Session management via Redis
- Role-based access control (RBAC)
- API key management for integrations

### Data Protection
- Encryption at rest (optional)
- Encryption in transit (TLS)
- Password hashing (bcrypt)
- Audit logging for compliance

## Performance Optimization

### Caching Strategy
1. **Application Layer**: Redis for hot data
2. **Database Layer**: PostgreSQL query cache
3. **Vector Search**: Qdrant indexing (HNSW)

### Connection Pooling
- PostgreSQL: pgBouncer or built-in pooling
- Redis: Connection pooling in application
- Qdrant: gRPC for efficient communication

### Indexing Strategy
```sql
-- PostgreSQL indexes
CREATE INDEX idx_user_email ON auth.users(email);
CREATE INDEX idx_agent_status ON agents.agents(status);
CREATE INDEX idx_task_agent_id ON orchestration.tasks(agent_id);
CREATE INDEX idx_message_conv_id ON memory.messages(conversation_id);

-- Full-text search indexes
CREATE INDEX idx_message_content ON memory.messages USING GIN (to_tsvector('english', content));
```

### Query Optimization
- Use EXPLAIN ANALYZE for slow queries
- Implement query result caching
- Use batch operations for bulk inserts
- Denormalization where appropriate

## Disaster Recovery

### Backup Strategy
- **Database**: Daily backups with 30-day retention
- **Vector DB**: Collection snapshots
- **Configuration**: Version controlled

### Recovery Procedures
1. **Database Recovery**: From backup via restore.sh
2. **Service Recovery**: Docker restart
3. **Data Recovery**: From point-in-time backup

### High Availability
- Health checks and auto-restart
- Load balancing for redundancy
- Database replication
- Redis Sentinel for automatic failover

## Deployment Architecture

### Development Environment
```
Docker Compose
├── PostgreSQL (single instance)
├── Redis (single instance)
├── Qdrant (single instance)
└── Monitoring Stack
```

### Production Environment
```
Kubernetes Cluster
├── Stateful Sets (Database, Cache)
├── Deployments (API, Agents)
├── Services (Internal networking)
├── Ingress (External access)
└── Monitoring (Prometheus, Grafana)
```

## Technology Stack Summary

| Component | Technology | Version | Purpose |
|-----------|-----------|---------|---------|
| Database | PostgreSQL | 14+ | Primary data store |
| Cache | Redis | 7+ | Session & cache |
| Vector DB | Qdrant | Latest | Semantic search |
| API | FastAPI | 0.100+ | REST API |
| Frontend | React | 18+ | Web UI |
| Monitoring | Prometheus | Latest | Metrics |
| Visualization | Grafana | Latest | Dashboards |
| Container | Docker | 20.10+ | Containerization |
| Orchestration | Docker Compose | 2.0+ | Local orchestration |

## Integration Points

### External Integrations
- OpenAI API (for embeddings)
- LLM providers (Claude, GPT, etc.)
- Tool integrations (APIs, services)
- Data sources (databases, APIs)

### Internal Integrations
- API ↔ Database
- API ↔ Vector DB
- API ↔ Cache
- Agent Core ↔ All services
- Monitoring ↔ All services

## Related Documentation
- See `SETUP_GUIDE.md` for setup instructions
- See `TROUBLESHOOTING.md` for common issues
