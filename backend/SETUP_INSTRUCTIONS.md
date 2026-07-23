# FastAPI Backend Bootstrap - Setup Instructions

## Overview

This is the foundation structure for the GhostForge AI backend API. The backend is production-grade and follows enterprise software engineering standards.

## Quick Start

### 1. Environment Setup

```bash
# Navigate to backend directory
cd backend

# Create virtual environment
python -m venv venv

# Activate virtual environment
# On Windows:
venv\Scripts\activate
# On Linux/Mac:
source venv/bin/activate

# Install dependencies
pip install -r requirements-dev.txt
```

### 2. Database Configuration

Create `.env` file from template:

```bash
cp .env.example .env
```

Edit `.env` with your database credentials:

```env
ENVIRONMENT=local
DEBUG=true
DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/ghostforge
REDIS_URL=redis://localhost:6379/0
QDRANT_URL=http://localhost:6333
SECRET_KEY=your-secret-key-change-in-production
```

### 3. Directory Structure

After running `python setup_backend_complete.py`, the structure will be:

```
backend/
├── app/
│   ├── __init__.py
│   ├── main.py                 # FastAPI app
│   ├── api/
│   │   ├── __init__.py
│   │   ├── health.py          # Health endpoints
│   │   └── v1.py              # V1 API module
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py          # Settings
│   │   ├── constants.py       # Enums/constants
│   │   ├── exceptions.py      # Custom exceptions
│   │   └── security.py        # Security utilities
│   ├── db/
│   │   ├── __init__.py
│   │   ├── base.py            # SQLAlchemy base
│   │   ├── session.py         # DB sessions
│   │   └── init_db.py         # Initialization
│   ├── models/                # ORM models (empty - add models here)
│   ├── schemas/               # Pydantic schemas
│   └── services/              # Business logic
├── tests/
│   ├── __init__.py
│   └── test_health.py        # Health endpoint tests
├── requirements.txt           # Production dependencies
├── requirements-dev.txt       # Development dependencies
├── Dockerfile                 # Production Docker image
├── pytest.ini                 # Pytest configuration
├── pyproject.toml            # Project metadata
└── README.md                 # Documentation
```

### 4. Running the Application

**Development Mode:**

```bash
uvicorn app.main:app --reload
```

API will be available at: `http://localhost:8000`

**Documentation:**
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

### 5. Health Check Endpoints

Test the health endpoints:

```bash
# Basic health check
curl http://localhost:8000/health

# Comprehensive health check with service status
curl http://localhost:8000/api/v1/health
```

### 6. Running Tests

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=app

# Run specific test file
pytest tests/test_health.py -v
```

### 7. Code Quality

```bash
# Format with Black
black app tests

# Lint with Ruff
ruff check app tests

# Type checking
mypy app

# Sort imports
isort app tests
```

## Database Setup

### Using PostgreSQL

```bash
# Create database
createdb ghostforge_db

# Install Alembic for migrations
pip install alembic

# Initialize migrations (if not already done)
alembic init alembic

# Create migration
alembic revision --autogenerate -m "Initial migration"

# Apply migrations
alembic upgrade head
```

## Docker Deployment

```bash
# Build image
docker build -t ghostforge-backend:latest .

# Run container
docker run -p 8000:8000 \
  -e DATABASE_URL="postgresql+asyncpg://user:password@db:5432/ghostforge" \
  -e REDIS_URL="redis://redis:6379/0" \
  ghostforge-backend:latest
```

## Project Structure Details

### app/core/
- **config.py**: Pydantic Settings for environment configuration
- **constants.py**: Enums and constants (ServiceStatus, ErrorCode, etc.)
- **exceptions.py**: Custom exception classes
- **security.py**: Security utilities (placeholder for JWT, bcrypt, etc.)

### app/db/
- **base.py**: SQLAlchemy declarative base for ORM models
- **session.py**: Database session factory and async engine
- **init_db.py**: Database initialization utilities

### app/api/
- **health.py**: Health check endpoints
- **v1.py**: V1 API module import

### app/schemas/
- Pydantic models for request/response validation
- Health check response schemas included

### tests/
- **test_health.py**: Health endpoint tests with pytest

## Key Features

✅ **Production-Ready Code**
- Type hints throughout
- Comprehensive docstrings
- Error handling and logging
- Async/await support

✅ **Enterprise Standards**
- Clean architecture
- Modular design
- Configuration management
- Exception handling

✅ **Developer Experience**
- Hot reload in dev mode
- Interactive API docs
- Comprehensive testing
- Code quality tools

## Next Steps

1. **Add Database Models**: Create SQLAlchemy models in `app/models/`
2. **Implement Endpoints**: Add business logic endpoints in `app/api/`
3. **Add Services**: Create services in `app/services/` for business logic
4. **Database Migrations**: Use Alembic for schema management
5. **Authentication**: Implement JWT auth in `app/core/security.py`

## Troubleshooting

### Import Errors

If you get import errors, ensure:
1. Virtual environment is activated
2. Dependencies are installed: `pip install -r requirements-dev.txt`
3. You're running from the backend directory
4. Python path includes the project root

### Database Connection Issues

```bash
# Test PostgreSQL connection
psql -h localhost -U user -d ghostforge_db

# Verify REDIS is running
redis-cli ping

# Check Qdrant health
curl http://localhost:6333/health
```

### Test Failures

```bash
# Run tests with verbose output
pytest -v -s

# Run specific test
pytest tests/test_health.py::test_api_v1_health -v
```

## Architecture Notes

The backend follows these architectural principles:

- **Separation of Concerns**: API routes, business logic, and data access separated
- **Configuration Management**: Environment-based configuration via Pydantic
- **Async/Await**: Full async support for I/O operations
- **Type Safety**: Complete type hints for IDE support and runtime safety
- **Error Handling**: Custom exceptions with appropriate HTTP status codes

## Standards and Best Practices

- Python 3.12+
- FastAPI framework
- SQLAlchemy ORM with async support
- PostgreSQL database
- Pytest for testing
- Black/Ruff for code formatting
- MyPy for type checking

## Support and Contributing

For issues or questions:
1. Check the README and this setup guide
2. Review existing code patterns
3. Follow PEP 8 and project conventions
4. Write tests for new features
5. Use type hints throughout

---

**Bootstrap Version**: 1.0.0  
**Last Updated**: 2024  
**Status**: Foundation Phase ✓
