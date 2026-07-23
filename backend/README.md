# GhostForge AI Backend

Enterprise-grade cybersecurity platform API built with FastAPI and Python 3.12.

## Overview

The GhostForge AI backend provides a RESTful API for:
- Security assessments and vulnerability scanning
- Purple team operations management
- Security findings and reporting

## Prerequisites

- Python 3.12+
- PostgreSQL 14+
- Redis 7+
- Qdrant vector database (optional, for future AI features)

## Setup

### 1. Create Virtual Environment

```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

### 2. Install Dependencies

```bash
pip install -r requirements-dev.txt
```

### 3. Configure Environment

Create `.env` file in the backend directory:

```env
ENVIRONMENT=local
DEBUG=true

# Database
DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/ghostforge

# Redis
REDIS_URL=redis://localhost:6379/0

# Qdrant
QDRANT_URL=http://localhost:6333

# Security
SECRET_KEY=your-secret-key-here-change-in-production
```

### 4. Initialize Database

```bash
# Create Alembic migration
alembic revision --autogenerate -m "Initial migration"

# Run migrations
alembic upgrade head
```

## Running the Backend

### Development

```bash
uvicorn app.main:app --reload
```

The API will be available at `http://localhost:8000`

### Production

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4
```

## API Documentation

Once the server is running, visit:

- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc
- **OpenAPI Schema**: http://localhost:8000/openapi.json

## Health Endpoints

### Basic Health Check

```bash
curl http://localhost:8000/health
```

Response:
```json
{
  "status": "healthy",
  "version": "1.0.0",
  "timestamp": "2024-01-01T00:00:00"
}
```

### Comprehensive Health Check

```bash
curl http://localhost:8000/api/v1/health
```

Response:
```json
{
  "status": "healthy",
  "version": "1.0.0",
  "timestamp": "2024-01-01T00:00:00",
  "services": {
    "database": {
      "status": "healthy",
      "details": "PostgreSQL connected"
    },
    "redis": {
      "status": "healthy",
      "details": "Redis connected"
    },
    "qdrant": {
      "status": "healthy",
      "details": "Qdrant connected"
    }
  }
}
```

## Database Migrations

### Create a Migration

```bash
alembic revision --autogenerate -m "Description of changes"
```

### Apply Migrations

```bash
alembic upgrade head
```

### Rollback

```bash
alembic downgrade -1
```

## Testing

### Run All Tests

```bash
pytest
```

### Run with Coverage

```bash
pytest --cov=app
```

### Run Specific Test File

```bash
pytest tests/test_health.py -v
```

## Code Quality

### Format Code

```bash
black app tests
isort app tests
```

### Lint Code

```bash
ruff check app tests
```

### Type Checking

```bash
mypy app
```

## Docker

### Build Image

```bash
docker build -t ghostforge-backend:latest .
```

### Run Container

```bash
docker run -p 8000:8000 \
  -e DATABASE_URL="postgresql+asyncpg://user:password@db:5432/ghostforge" \
  -e REDIS_URL="redis://redis:6379/0" \
  ghostforge-backend:latest
```

## Project Structure

```
backend/
├── app/
│   ├── api/           # API route handlers
│   ├── core/          # Configuration, constants, exceptions
│   ├── db/            # Database session and models
│   ├── models/        # SQLAlchemy ORM models
│   ├── schemas/       # Pydantic request/response schemas
│   ├── services/      # Business logic
│   └── main.py        # FastAPI app initialization
├── tests/             # Test suite
├── alembic/           # Database migrations
├── Dockerfile         # Container image definition
├── requirements.txt   # Production dependencies
├── requirements-dev.txt # Development dependencies
└── README.md          # This file
```

## Contributing

1. Follow Python 3.12 best practices
2. Write type hints for all functions
3. Include docstrings for modules, classes, and functions
4. Run code quality checks before committing
5. Write tests for new features

## Standards

- **Code Style**: Black (line length: 88)
- **Linting**: Ruff
- **Type Checking**: MyPy strict mode
- **Testing**: Pytest with asyncio support
- **API Specification**: OpenAPI 3.0 (FastAPI)

## License

Proprietary - GhostForge AI

## Support

For issues or questions, contact the development team.
