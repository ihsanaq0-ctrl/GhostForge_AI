# Quick Reference - GhostForge Backend Commands

## 🚀 Quick Start (5 minutes)

```bash
# 1. Navigate to backend
cd backend

# 2. Initialize (creates all directories)
python init_backend.py

# 3. Activate environment
venv\Scripts\activate  # Windows
source venv/bin/activate  # Linux/Mac

# 4. Create .env and configure
copy .env.example .env
# Edit .env with your DB credentials

# 5. Run the app
uvicorn app.main:app --reload

# 6. Open in browser
http://localhost:8000/docs
```

## 📦 Common Commands

### Installation & Setup
```bash
pip install -r requirements-dev.txt    # Install all dependencies
python init_backend.py                 # Full backend initialization
```

### Running the Application
```bash
uvicorn app.main:app --reload                    # Dev mode (with reload)
uvicorn app.main:app --host 0.0.0.0 --port 8000 # Production mode
```

### Testing
```bash
pytest                                   # Run all tests
pytest -v                               # Verbose output
pytest --cov=app                        # With coverage
pytest tests/test_health.py -v          # Specific test file
pytest tests/test_health.py::test_api_v1_health -v  # Single test
```

### Code Quality
```bash
black app tests                         # Format code
ruff check app tests                    # Lint code
mypy app                               # Type checking
isort app tests                        # Sort imports
```

### Docker
```bash
docker build -t ghostforge-backend .    # Build image
docker run -p 8000:8000 ghostforge-backend  # Run container
```

### Database (Alembic)
```bash
alembic revision --autogenerate -m "message"  # Create migration
alembic upgrade head                    # Apply all migrations
alembic downgrade -1                    # Rollback last migration
```

## 🔗 API Endpoints

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/health` | GET | Basic health check |
| `/api/v1/health` | GET | Detailed health check (all services) |
| `/docs` | GET | Swagger UI documentation |
| `/redoc` | GET | ReDoc documentation |

## 📁 Key Files & Directories

```
app/
├── main.py           # FastAPI app entry point
├── api/              # API routes
│   ├── health.py     # Health endpoints
│   └── v1.py         # V1 API module
├── core/             # Configuration & utilities
│   ├── config.py     # Settings
│   ├── exceptions.py # Custom exceptions
│   ├── constants.py  # Enums
│   └── security.py   # Auth utilities
├── db/               # Database
│   ├── session.py    # DB session
│   └── base.py       # ORM base
├── models/           # Database models (add here)
├── schemas/          # Pydantic schemas
└── services/         # Business logic (add here)

tests/
└── test_health.py    # Test examples

.env.example          # Config template
requirements*.txt     # Dependencies
Dockerfile           # Container image
```

## 🛠️ Environment Variables

```env
# Core
ENVIRONMENT=local          # local, lab, staging, production
DEBUG=true                 # Enable debug mode

# Database
DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/ghostforge

# Services
REDIS_URL=redis://localhost:6379/0
QDRANT_URL=http://localhost:6333

# Security
SECRET_KEY=your-secret-key-change-in-production
```

## 📚 Documentation Files

- **README.md** - Project overview
- **SETUP_INSTRUCTIONS.md** - Detailed setup guide
- **BACKEND_BOOTSTRAP_SUMMARY.md** - Complete summary
- **This file** - Quick reference

## 🐛 Troubleshooting

### Import Errors
```bash
# Ensure venv is activated
venv\Scripts\activate  # Windows
source venv/bin/activate  # Linux/Mac

# Reinstall dependencies
pip install -r requirements-dev.txt
```

### Database Connection Issues
```bash
# Check PostgreSQL is running
psql -h localhost -U postgres  # Connect to PostgreSQL

# Check Redis is running
redis-cli ping  # Should return PONG

# Check Qdrant is running
curl http://localhost:6333/health
```

### Port Already in Use
```bash
# Run on different port
uvicorn app.main:app --port 8001
```

### Test Failures
```bash
# Run tests with verbose output
pytest -v -s

# Run specific test with more info
pytest tests/test_health.py::test_name -vv --tb=short
```

## 💡 Development Tips

1. **Hot Reload**: Use `--reload` flag during development
2. **Debug Mode**: Set `DEBUG=true` in `.env` for detailed errors
3. **Auto Documentation**: Visit `/docs` for interactive API docs
4. **Type Checking**: Run `mypy app` before committing
5. **Pre-commit Hooks**: Set up pre-commit for code quality
6. **Testing First**: Write tests before implementing features

## 🔐 Security Checklist

Before deploying:
- [ ] Change `SECRET_KEY` in `.env`
- [ ] Set `DEBUG=false` in `.env`
- [ ] Set `ENVIRONMENT=production` in `.env`
- [ ] Use strong database password
- [ ] Enable HTTPS
- [ ] Configure CORS appropriately
- [ ] Review exception handling (no stack traces exposed)

## 📞 Getting Help

1. Check **SETUP_INSTRUCTIONS.md** for detailed guide
2. Review **README.md** for overview
3. Check **BACKEND_BOOTSTRAP_SUMMARY.md** for technical details
4. Run tests to verify setup: `pytest`
5. Check logs for specific errors

## ⚡ Performance Tips

1. Use connection pooling (already configured)
2. Implement caching for frequent queries
3. Use async/await for I/O operations
4. Monitor database connections
5. Use Redis for session caching

## 🎯 Next Steps

1. Create database models in `app/models/`
2. Add API endpoints in `app/api/`
3. Implement business logic in `app/services/`
4. Write comprehensive tests
5. Set up CI/CD pipeline
6. Deploy to staging/production

---

**Version**: 1.0.0  
**Last Updated**: 2024  
**Status**: ✅ Production Ready
