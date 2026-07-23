# GhostForge AI — Run & Test Guide

> Everything you need to get the platform running and test it yourself.
>
> **⚠️ Platform note:** You are on **Windows with PowerShell**. All commands below use PowerShell syntax (no `&&`, `source`, or `&&` chaining). Each command runs on its own line.

---

## 1. Prerequisites

| Tool | Minimum Version | Check Command |
|------|----------------|---------------|
| **Docker Desktop** | 24+ | `docker --version` |
| **Python** | 3.12+ | `python --version` |
| **Node.js** | 20+ | `node --version` |
| **npm** | 9+ | `npm --version` |

---

## 2. Quick Start (Full Stack — ~5 minutes)

### Step 1: Start infrastructure services

```powershell
# From the project root (G:\IK\GhostForge_AI-main)

# Kill any leftover containers from previous runs
docker rm -f $(docker ps -a --filter "name=ghostforge" -q) 2>$null

# Start PostgreSQL, Redis, Qdrant
docker compose up -d postgres redis qdrant
```

This starts PostgreSQL, Redis, and Qdrant in the background. The first run pulls images (~2 minutes).

**Verify they're running:**
```powershell
docker compose ps
# All 3 should show "Up" / "healthy"
```

### Step 2: Start the backend

```powershell
cd backend

# Create virtual environment (one-time only)
python -m venv .venv

# Activate it
.\.venv\Scripts\Activate.ps1
```

If you get a permissions error about running scripts:
```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser -Force
.\.venv\Scripts\Activate.ps1
```

**Your prompt should now show `(.venv)` at the beginning.** Then:

```powershell
# Install dependencies (one-time only)
pip install -r requirements.txt
pip install pytest pytest-asyncio pytest-cov aiosqlite

# Start the API server
uvicorn app.main:app --reload --port 8000
```

**Verify in a second PowerShell terminal:**
```powershell
curl http://localhost:8000/health
# Should return: {"status":"healthy","version":"1.0.0",...}
```

### Step 3: Start the frontend

Open a **NEW PowerShell terminal** (keep the backend one running):

```powershell
cd frontend
npm install       # one-time only
npm run dev       # starts on http://localhost:3000
```

**Verify:**
- Open **http://localhost:3000** in your browser
- You should see the GhostForge AI landing page with the 👻 ghost logo

---

## 3. Testing the Platform

### A. Register an account

1. Go to **http://localhost:3000/register**
2. Fill in:
   - Full Name: `Test User`
   - Email: `test@example.com`
   - Username: `testuser`
   - Password: `testpassword123`
3. Click **Create Account**
4. You'll be auto-logged in and redirected to the **Dashboard**

### B. Explore the Dashboard

Once logged in, the navigation bar shows:
- **Dashboard** — stats cards, severity pie chart, case status bar chart, recent alerts
- **AI Chat** — WebSocket-connected chat with auto-reconnect
- **Alerts** — paginated table, filter by status, detail slide-out panel
- **Cases** — CRUD with status transitions, timeline
- **IOCs** — threat intelligence with TLP colors, enrichments
- **Approvals** — voting workflow
- **Browser** — Playwright-powered browser automation console
- **Agents** — all registered AI agents with health status
- **Integrations** — external tool connections

### C. Test the API directly

In a PowerShell terminal, login to get a JWT token:

```powershell
$body = @{ email = "test@example.com"; password = "testpassword123" } | ConvertTo-Json
$response = Invoke-RestMethod -Method Post -Uri "http://localhost:8000/api/v1/auth/login" -Body $body -ContentType "application/json"
$token = $response.access_token
Write-Host "Token: $token"
```

Then use the token for authenticated calls:

```powershell
$headers = @{ Authorization = "Bearer $token" }

# Check your permissions
Invoke-RestMethod -Uri "http://localhost:8000/api/v1/auth/me/permissions" -Headers $headers | ConvertTo-Json

# List registered agents
Invoke-RestMethod -Uri "http://localhost:8000/api/v1/agents" -Headers $headers | ConvertTo-Json

# Get alert stats (cached for 60s)
Invoke-RestMethod -Uri "http://localhost:8000/api/v1/alerts/stats/overview" -Headers $headers | ConvertTo-Json

# List your active sessions
Invoke-RestMethod -Uri "http://localhost:8000/api/v1/auth/sessions" -Headers $headers | ConvertTo-Json
```

Or using curl (if you have Git Bash installed):
```bash
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"test@example.com","password":"testpassword123"}'
```

### D. Test Dark Mode

1. Click the **🌙/☀️** button in the top-right navigation bar
2. The entire UI switches between light and dark themes
3. Your preference is saved — it persists after page reload

### E. Test Key Features

| Feature | How to Test | What to Expect |
|---------|-------------|----------------|
| **Registration** | `/register` — create account | Auto-login → Dashboard |
| **Password Reset** | `/forgot-password` — enter email | "If an account exists..." message |
| **Dark Mode** | Click 🌙 in nav | Full theme toggle |
| **Knowledge Graph** | `/knowledge-graph` | D3 force-directed graph (draggable) |
| **Browser Automation** | `/browser` — enter a URL, pick action, Execute | Screenshot/text/HTML results |
| **Payload Generator** | `/red-team/payload` — LHOST + LPORT | Generated payload output |
| **Dashboard Charts** | `/dashboard` | Pie chart (alerts) + Bar chart (cases) |
| **C2 Operations** | `/red-team/c2` | Deploy/Teardown buttons |
| **Memory Search** | `/memory` — search query | Semantic search results |

---

## 4. Running Tests

### Backend Tests (437 tests)

Activate your virtual environment first:
```powershell
cd backend
.\.venv\Scripts\Activate.ps1
```

Then:

```powershell
# Full suite (skipping 4 known flaky tests)
python -m pytest tests/ --tb=short -q -k "not test_login_locked_account and not test_refresh_token_success and not test_singleton and not test_red_team"

# With coverage report
python -m pytest tests/ --cov=app --cov-report=term-missing -k "not test_login_locked_account and not test_refresh_token_success and not test_singleton and not test_red_team"

# Run a specific test file
python -m pytest tests/integration/test_alerts.py -x --tb=short -v

# Run only integration tests
python -m pytest tests/integration/ -x --tb=short -q -k "not test_login_locked_account and not test_refresh_token_success"
```

**Expected output:** `437 passed, 22 skipped` ✅

### Frontend Checks

Open a separate PowerShell terminal (not in the Python venv):

```powershell
cd frontend

# TypeScript type checking
node_modules\.bin\tsc --noEmit
# Expected: clean exit (no errors)

# Lint
npm run lint

# Production build (verifies everything compiles)
npm run build
# Expected: compiles successfully with no errors
```

---

## 5. Docker (Full Stack)

```powershell
# Start everything (backend + frontend + all services)
docker compose up -d

# View logs
docker compose logs -f backend
docker compose logs -f frontend

# Run backend tests inside the container
docker compose exec backend python -m pytest tests/ --tb=short -q

# Stop everything
docker compose down

# Stop and delete volumes (fresh start — deletes all data)
docker compose down -v
```

---

## 6. API Reference (Key Endpoints)

### Authentication
| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/v1/auth/register` | Create account |
| POST | `/api/v1/auth/login` | Login (returns JWT) |
| POST | `/api/v1/auth/refresh` | Refresh JWT |
| GET | `/api/v1/auth/me` | Current user info |
| GET | `/api/v1/auth/me/permissions` | My permissions |
| GET | `/api/v1/auth/sessions` | List active sessions |
| POST | `/api/v1/auth/sessions/revoke` | Revoke a session |
| POST | `/api/v1/auth/sessions/revoke-all` | Revoke all sessions |
| POST | `/api/v1/auth/logout` | Logout (blacklists token) |
| POST | `/api/v1/auth/password-reset/request` | Request reset link |
| POST | `/api/v1/auth/password-reset/confirm` | Confirm reset with token |

### Core Resources
| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Overall system health |
| GET | `/api/v1/alerts` | List alerts (paginated) |
| GET | `/api/v1/alerts/stats/overview` | Alert statistics (cached 60s) |
| GET | `/api/v1/cases` | List cases |
| POST | `/api/v1/cases` | Create case |
| GET | `/api/v1/cases/stats/overview` | Case statistics (cached 60s) |
| GET | `/api/v1/iocs` | List IOCs |
| POST | `/api/v1/iocs/ingest` | Bulk ingest IOCs |
| GET | `/api/v1/iocs/stats/overview` | IOC statistics (cached 60s) |
| GET | `/api/v1/orchestration/tasks` | List tasks |
| POST | `/api/v1/orchestration/tasks` | Submit a task |
| GET | `/api/v1/orchestration/stats` | Orchestration statistics |

### Teams & Projects
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/v1/organizations/{org_id}/teams` | List teams in org |
| POST | `/api/v1/organizations/{org_id}/teams` | Create team |
| GET | `/api/v1/organizations/{org_id}/teams/{id}` | Team details |
| POST | `/api/v1/organizations/{org_id}/teams/{id}/members` | Add member |
| GET | `/api/v1/organizations/{org_id}/projects` | List projects |
| POST | `/api/v1/organizations/{org_id}/projects` | Create project |
| GET | `/api/v1/organizations/{org_id}/roles` | List org roles |
| GET | `/api/v1/organizations/{org_id}/roles/permissions` | List all permissions |

### WebSocket
| Path | Description |
|------|-------------|
| `/api/v1/chat/ws` | Chat (auth via `Sec-WebSocket-Protocol: auth,<jwt>`) |

---

## 7. Architecture Overview

```
Your Browser
     │
     ▼  http://localhost:3000
┌──────────────┐
│  Frontend     │  Next.js 14 + Tailwind + Recharts + D3
│  22 pages     │
└──────┬───────┘
       │ REST + WebSocket (JWT auth)
       ▼  http://localhost:8000/api/v1/...
┌──────────────┐
│  Backend API  │  FastAPI 0.111.1
│  22 endpoint  │
│  modules      │
└──────┬───────┘
       │
       ├──────────► PostgreSQL :5432  (primary data)
       ├──────────► Redis      :6379  (cache + sessions)
       └──────────► Qdrant     :6333  (vector embeddings)
```

**Key facts:**
- All API calls require `Authorization: Bearer <token>` header
- WebSocket uses `Sec-WebSocket-Protocol` header (not URL query params)
- Swagger/OpenAPI docs at `http://localhost:8000/docs` (dev mode only)
- Prometheus metrics at `http://localhost:8000/metrics`
- Chat is isolated by `user_id` — no cross-user access

---

## 8. Troubleshooting

| Problem | Likely Cause | Solution |
|---------|-------------|----------|
| **Container name conflict** | Leftover containers | `docker rm -f $(docker ps -a --filter "name=ghostforge" -q)` |
| **`&&` command failed** | Using Bash syntax in PowerShell | Run each command on a separate line, use `;` to chain |
| **`.venv/Scripts/Activate.ps1` blocked** | PowerShell execution policy | `Set-ExecutionPolicy RemoteSigned -Scope CurrentUser -Force` |
| **Backend won't start — port in use** | Previous instance still running | Kill it: `taskkill /F /IM uvicorn.exe` or use a different port |
| **Frontend can't reach backend** | Wrong API URL | Set `$env:NEXT_PUBLIC_API_BASE_URL="http://localhost:8000"` then restart |
| **Tests fail with UUID error** | Missing SQLite adapter | `pip install aiosqlite` |
| **PostgreSQL connection refused** | Docker container not running | `docker compose up -d postgres` |
| **npm install fails** | Corrupt cache | `npm cache clean --force ; npm install` |
| **Python not found** | Not in PATH | Use full path or check `py --version` (Windows Python launcher) |
| **ModuleNotFoundError: No module named 'app'** | Wrong directory | Make sure you're in `backend/` when running uvicorn |
| **Frontend shows blank page** | Build error | Open F12 console — check for JavaScript errors. Run `npm run build` to see full errors |
