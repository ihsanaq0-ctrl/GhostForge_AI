# Docker Infrastructure - GhostForge AI

## Overview

Production-grade Docker infrastructure for GhostForge AI with 5 microservices deployed using Docker Compose. This setup supports both local development and production deployments with health checks, networking, volume management, and security best practices.

## Services Architecture

### 1. PostgreSQL Database
- **Image**: `postgres:15-alpine`
- **Port**: 5432
- **Volume**: `postgres_data:/var/lib/postgresql/data`
- **Health Check**: Every 10s (5s timeout, 5 retries)
- **Features**:
  - Built-in stats tracking (`pg_stat_statements`)
  - Async connection pooling support
  - Non-root execution by default

### 2. Redis Cache
- **Image**: `redis:7-alpine`
- **Port**: 6379
- **Volume**: `redis_data:/data`
- **Health Check**: Every 10s (5s timeout, 5 retries)
- **Features**:
  - AOF persistence enabled
  - In-memory caching for sessions, tokens, and temporary data
  - No authentication in development (local only)

### 3. Qdrant Vector Database
- **Image**: `qdrant/qdrant:latest`
- **Ports**: 
  - 6333 (REST API)
  - 6334 (gRPC)
- **Volume**: `qdrant_data:/qdrant/storage`
- **Health Check**: Every 10s (5s timeout, 5 retries)
- **Features**:
  - Vector similarity search
  - Persistent storage
  - REST and gRPC APIs

### 4. FastAPI Backend
- **Build Context**: `./backend`
- **Port**: 8000
- **Volume**: `./backend:/app` (development only)
- **Health Check**: HTTP GET to `/health` endpoint
- **Dependencies**: postgres, redis, qdrant (all must be healthy)
- **Features**:
  - Hot reload in development
  - Production-ready in deployment
  - Non-root user execution
  - Async database support

### 5. Next.js Frontend
- **Build Context**: `./frontend`
- **Port**: 3000
- **Volume**: `./frontend:/app` (development only)
- **Dependencies**: backend service
- **Features**:
  - Development hot reload
  - Production build optimization
  - TypeScript support
  - Tailwind CSS integration

## Environment Variables

All services use environment variables for configuration. See `.env.example` for defaults:

### Database
```
POSTGRES_USER=ghostforge
POSTGRES_PASSWORD=ghostforge
POSTGRES_DB=ghostforge
DATABASE_URL=postgresql://ghostforge:ghostforge@postgres:5432/ghostforge
```

### Cache & Vector DB
```
REDIS_URL=redis://redis:6379/0
QDRANT_URL=http://qdrant:6333
```

### Security
```
JWT_SECRET=change-me-for-local-development
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
```

### Tool Execution
```
TOOL_EXECUTION_MODE=docker
HIGH_RISK_ACTIONS_REQUIRE_APPROVAL=true
DEFAULT_TOOL_NETWORK_POLICY=deny_external
```

### Model Configuration
```
MODEL_PROVIDER=local
OLLAMA_BASE_URL=http://localhost:11434
```

### Optional External Services
```
WAZUH_BASE_URL=
WAZUH_API_TOKEN=
VELOCIRAPTOR_BASE_URL=
VELOCIRAPTOR_API_TOKEN=
```

### Frontend
```
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
```

## Networking

All services communicate via the `ghostforge-network` bridge network:
- Backend connects to postgres, redis, qdrant using service names
- Frontend connects to backend via service name
- Port mapping only for development (removed in production)

## Volumes

### Development
- Source code mounted for hot reload
- Database and cache persistence

### Production
- Only data volumes (postgres_data, redis_data, qdrant_data)
- Source code not mounted (uses pre-built images)

## Usage

### Local Development

1. **Start all services**:
   ```bash
   docker-compose up -d
   ```

2. **View logs**:
   ```bash
   docker-compose logs -f backend
   docker-compose logs -f frontend
   ```

3. **Stop services**:
   ```bash
   docker-compose down
   ```

4. **Access services**:
   - Frontend: http://localhost:3000
   - Backend API: http://localhost:8000
   - PostgreSQL: localhost:5432
   - Redis: localhost:6379
   - Qdrant: http://localhost:6333

### Production Deployment

1. **Build images**:
   ```bash
   docker build -t ghostforge/backend:v1.0.0 ./backend
   docker build -t ghostforge/frontend:v1.0.0 ./frontend
   ```

2. **Push to registry**:
   ```bash
   docker push ghostforge/backend:v1.0.0
   docker push ghostforge/frontend:v1.0.0
   ```

3. **Deploy with production override**:
   ```bash
   export VERSION=v1.0.0
   export DOCKER_REGISTRY=ghostforge
   docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d
   ```

4. **Configure reverse proxy** (e.g., Nginx):
   ```nginx
   upstream backend {
     server backend:8000;
   }
   
   upstream frontend {
     server frontend:3000;
   }
   
   server {
     listen 80;
     server_name _;
     
     location /api/ {
       proxy_pass http://backend;
     }
     
     location / {
       proxy_pass http://frontend;
     }
   }
   ```

## Production Configuration

The `docker-compose.prod.yml` override includes:

### Service Configuration
- Pre-built images (no build context)
- No source code volumes
- No direct port bindings (use reverse proxy)
- Production commands (no hot reload)

### Resource Limits
- **PostgreSQL**: 1 CPU, 2GB memory
- **Redis**: 0.5 CPU, 512MB memory
- **Qdrant**: 2 CPU, 4GB memory
- **Backend**: 1 CPU, 1GB memory (3 replicas)
- **Frontend**: 0.5 CPU, 512MB memory (2 replicas)

### High Availability
- Backend replicas: 3 (for load balancing)
- Frontend replicas: 2 (for redundancy)
- Auto-restart on failure (max 3 attempts, 120s window)

### Logging
- JSON file driver (max 10MB per file, 3 files rotation)
- Centralized logging ready for SIEM integration

## Security Best Practices

### Implemented
1. **Non-root users**: All services run as non-root
2. **Secrets management**: Environment variables for sensitive data
3. **Network isolation**: Services communicate via bridge network
4. **Health checks**: All services have configured health checks
5. **Minimal images**: Alpine-based images reduce attack surface
6. **Resource limits**: Memory and CPU constraints in production

### Recommended Additional Steps
1. Use Docker secrets for production credentials
2. Implement image scanning in CI/CD pipeline
3. Use private Docker registry
4. Enable audit logging for container operations
5. Implement network policies for Kubernetes (if migrating)
6. Rotate JWT secrets regularly
7. Use TLS/SSL for all external connections

## Troubleshooting

### Service won't start
```bash
docker-compose logs <service_name>
```

### Health check failures
```bash
docker-compose ps
docker inspect <container_id> | grep -A 20 "HealthCheck"
```

### Port conflicts
```bash
netstat -ano | findstr :<port>  # Windows
lsof -i :<port>  # macOS/Linux
```

### Data persistence issues
```bash
docker volume ls
docker volume inspect ghostforge-network_postgres_data
```

### Network issues
```bash
docker network inspect ghostforge-network
docker exec <backend_container> ping redis
```

## Maintenance

### Database Backups
```bash
docker exec ghostforge-postgres pg_dump -U ghostforge ghostforge > backup.sql
```

### Database Restore
```bash
docker exec -i ghostforge-postgres psql -U ghostforge ghostforge < backup.sql
```

### Cache Cleanup
```bash
docker exec ghostforge-redis redis-cli FLUSHALL
```

### Logs Rotation
Configured automatically via json-file driver with max-size and max-file limits.

## Performance Optimization

### Caching Strategy
- Session data in Redis (24-hour expiration)
- Vector embeddings in Qdrant (persistent)
- API responses cached by Next.js

### Database Optimization
- Connection pooling via SQLAlchemy
- Query optimization with pg_stat_statements
- Indexes on frequently queried columns

### Frontend Optimization
- Next.js image optimization
- Static site generation where possible
- Code splitting and lazy loading

## Monitoring Recommendations

### Metrics to Track
- Container CPU and memory usage
- Database connection pool status
- Redis memory usage and eviction policy
- Qdrant search performance
- API response times and error rates
- Frontend build time and page load time

### Tools Integration
- Prometheus: Metrics collection
- Grafana: Visualization
- ELK Stack: Log aggregation
- Datadog/New Relic: APM

## Documentation References

- **Development Standards**: docs/development_standards.md
- **DevSecOps Policy**: docs/devsecops_policy.md
- **Testing Strategy**: docs/testing_strategy.md
- **API Standards**: docs/api_standards.md
