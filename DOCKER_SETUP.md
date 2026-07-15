# 🐳 GhostForge AI - Docker Setup Guide

## Quick Start

### Prerequisites
- Docker Desktop or Docker Engine (v20.10+)
- Docker Compose (v1.29+)
- 8GB RAM minimum
- 20GB disk space for data volumes

### Step 1: Setup Environment

```bash
# Navigate to project root
cd "e:\ihsan\Ihsan's Projects\AI Agent"

# Copy Docker environment file
copy .env.docker .env

# (Optional) Edit .env for custom configuration
# Default credentials:
# - PostgreSQL: ghostforge / ghostforge
# - Redis: No password (local only)
# - Qdrant: No API key (local only)
```

### Step 2: Start Services

```bash
# Start all services in background
docker-compose up -d

# Wait for all services to be healthy
docker-compose ps

# Expected output:
# STATUS: healthy for all services
```

### Step 3: Verify Services

```bash
# Check logs
docker-compose logs -f

# Test backend
curl http://localhost:8000/health

# Test frontend
curl http://localhost:3000

# Test database
docker-compose exec postgres psql -U ghostforge -d ghostforge -c "SELECT 1;"

# Test Redis
docker-compose exec redis redis-cli ping

# Test Qdrant
curl http://localhost:6333/health
```

## Service Access

| Service | URL | Credentials |
|---------|-----|-------------|
| Frontend | http://localhost:3000 | - |
| Backend API | http://localhost:8000 | - |
| Swagger Docs | http://localhost:8000/docs | - |
| PostgreSQL | localhost:5432 | ghostforge:ghostforge |
| Redis | localhost:6379 | - |
| Qdrant REST | http://localhost:6333 | - |
| Qdrant gRPC | localhost:6334 | - |

## Common Docker Commands

### View Logs
```bash
# All services
docker-compose logs -f

# Specific service
docker-compose logs -f backend
docker-compose logs -f frontend
docker-compose logs -f postgres

# Follow last 100 lines
docker-compose logs --tail=100 -f
```

### Execute Commands
```bash
# Run command in backend container
docker-compose exec backend bash

# Run Python command
docker-compose exec backend python -c "import app"

# Run database migration
docker-compose exec backend alembic upgrade head

# Access database shell
docker-compose exec postgres psql -U ghostforge -d ghostforge

# Access Redis CLI
docker-compose exec redis redis-cli
```

### Manage Services
```bash
# Stop all services
docker-compose stop

# Start services
docker-compose start

# Restart specific service
docker-compose restart backend

# Remove services (keeps volumes)
docker-compose down

# Remove services and volumes (DATA LOSS!)
docker-compose down -v

# Rebuild service after code changes
docker-compose build backend

# Rebuild and restart
docker-compose up -d --build backend
```

### Volume Management
```bash
# List volumes
docker volume ls

# Inspect specific volume
docker volume inspect ghostforge-network_postgres_data

# Backup PostgreSQL data
docker-compose exec postgres pg_dump -U ghostforge ghostforge > backup.sql

# Restore PostgreSQL data
docker-compose exec -i postgres psql -U ghostforge ghostforge < backup.sql
```

### Troubleshooting

#### Services won't start
```bash
# Check error logs
docker-compose logs

# Check resource usage
docker stats

# Clean up and restart
docker-compose down
docker system prune -a
docker-compose up -d
```

#### Port already in use
```bash
# Find process using port (Windows)
netstat -ano | findstr :3000

# Find process using port (macOS/Linux)
lsof -i :3000

# Stop the process or use different port in .env
```

#### Database connection issues
```bash
# Verify database is running
docker-compose ps postgres

# Check logs
docker-compose logs postgres

# Test connection
docker-compose exec postgres pg_isready -U ghostforge

# Reset database (WARNING: DATA LOSS)
docker volume rm ghostforge-network_postgres_data
docker-compose up -d postgres
```

#### Frontend can't connect to backend
```bash
# Verify backend is running
docker-compose ps backend

# Check backend logs
docker-compose logs backend

# Test backend from frontend container
docker-compose exec frontend curl http://backend:8000/health

# Verify network
docker network inspect ghostforge-network
```

## Production Deployment

### Build Images
```bash
# Build backend image
docker build -t ghostforge/backend:v1.0.0 ./backend

# Build frontend image
docker build -t ghostforge/frontend:v1.0.0 ./frontend

# Push to registry
docker tag ghostforge/backend:v1.0.0 your-registry/ghostforge/backend:v1.0.0
docker push your-registry/ghostforge/backend:v1.0.0
```

### Deploy with Production Override
```bash
# Set environment variables
export DOCKER_REGISTRY=your-registry
export VERSION=v1.0.0

# Deploy with production configuration
docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d

# Monitor logs
docker-compose logs -f

# Scale services manually (if not using swarm/k8s)
docker-compose up -d --scale backend=3
```

## Performance Tips

### Development Optimization
- Use `.dockerignore` to exclude unnecessary files from build context
- Use volume mounts for source code (already configured)
- Enable hot reload (already enabled)
- Use Alpine-based images for smaller size (already using)

### Production Optimization
- Use multi-stage builds (already implemented in Dockerfiles)
- Set resource limits (configured in docker-compose.prod.yml)
- Use pre-built images instead of building
- Implement reverse proxy/load balancer (Nginx recommended)
- Use environment-specific Dockerfiles if needed

## Security Checklist

- [ ] Change JWT_SECRET in production
- [ ] Set strong POSTGRES_PASSWORD
- [ ] Implement Qdrant authentication (set QDRANT_API_KEY)
- [ ] Use reverse proxy (Nginx) with SSL/TLS
- [ ] Configure network policies
- [ ] Enable audit logging
- [ ] Implement secrets management (Vault, AWS Secrets Manager)
- [ ] Scan Docker images for vulnerabilities
- [ ] Use private Docker registry
- [ ] Regular backups of database and volumes
- [ ] Monitor resource usage and logs

## Monitoring Setup (Optional)

### Prometheus + Grafana
```bash
# Create monitoring compose file (not included by default)
# Add prometheus, grafana, and exporters
# Configure metrics collection
```

### Health Checks
```bash
# All services have health checks configured
# View health status
docker-compose ps

# Check specific service health
docker inspect ghostforge-backend | grep -A 10 "HealthCheck"
```

## Useful Links

- [Docker Documentation](https://docs.docker.com/)
- [Docker Compose Reference](https://docs.docker.com/compose/compose-file/)
- [PostgreSQL Documentation](https://www.postgresql.org/docs/)
- [Redis Documentation](https://redis.io/documentation)
- [Qdrant Documentation](https://qdrant.tech/documentation/)
- [FastAPI Documentation](https://fastapi.tiangolo.com/)
- [Next.js Documentation](https://nextjs.org/docs)

## Support

For issues or questions:
1. Check docker-compose logs: `docker-compose logs`
2. Review DOCKER_INFRASTRUCTURE.md for detailed documentation
3. Check service-specific documentation
4. Review project engineering standards in docs/

## Notes

- All services use Alpine-based or minimal images for security
- Non-root users are enforced in all containers
- Health checks are configured with appropriate intervals
- Volumes are used for data persistence
- Network isolation via bridge network
- Environment variables for configuration (secrets management)
