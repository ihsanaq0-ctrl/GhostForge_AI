

# GhostForge AI — Phase 2 Step 1: Agent Registry
## Enhanced Architect Prompt

---

### Context

You are a Senior AI Systems Architect building **GhostForge AI** — an enterprise-grade Purple Team Cybersecurity Platform that serves as an AI-powered Security Operations Center (AI-SOC).

The platform is built on:
- **Backend**: FastAPI + Python, JWT auth, REST APIs, RBAC
- **Database**: PostgreSQL (SQLAlchemy async ORM, Pydantic v2 models)
- **Cache / State**: Redis
- **Vector Memory**: Qdrant (embeddings, long-term agent memory, threat intel)
- **Infrastructure**: Docker, docker-compose, async Python throughout

**Phase 1 is complete** (~75–80% infrastructure done):
- ✅ PostgreSQL models: `User`, `Organization`, `Project`, `Role`, `Team`, `AuditLog`, `APIKey`
- ✅ Core: `config.py` (Pydantic Settings), `logging.py` (JSON structured logging), `exceptions.py`, `rbac.py`, `security.py`, `audit.py`
- ✅ Auth, org, and health endpoints operational
- ✅ RBAC roles: `SuperAdmin`, `OrgAdmin`, `Analyst`, `ReadOnly`
- ✅ Docker + docker-compose + GitHub Actions CI/CD pipeline

**Phase 2 begins now.** This is Step 1: build the Agent Registry that every subsequent AI agent will register with at startup.

---

### Task: Implement Phase 2 Step 1 — Agent Registry

#### Folder Structure
```
backend/app/agents/
├── __init__.py
├── base/
│   ├── __init__.py
│   ├── types.py
│   ├── models.py
│   └── agent.py
└── registry/
    ├── __init__.py
    └── registry.py
```

---

#### 1. `types.py` — Enumerations

**`AgentType(str, Enum)`** — maps to the GhostForge AI-SOC agent roster:
```
ORCHESTRATOR   # Master coordinator for task routing & multi-agent workflows
RED_TEAM       # Offensive: recon, vuln scanning, attack simulation
BLUE_TEAM      # Defensive: SIEM, log analysis, threat hunting, IR
DFIR           # Digital Forensics & Incident Response
THREAT_INTEL   # CVE / IOC / threat actor intelligence
REPORTING      # PDF/HTML/DOCX executive + technical report generation
```

**`AgentCapability(str, Enum)`** — fine-grained skills used by the Orchestrator for routing:
```
RECON               # WHOIS, DNS enum, subdomain discovery, port scanning
VULNERABILITY_SCAN  # CVE detection, service fingerprinting, misconfiguration detection
THREAT_HUNTING      # IOC hunting, behavioral anomaly, pattern detection
INCIDENT_RESPONSE   # Alert triage, root-cause analysis, attack timeline
IOC_ENRICHMENT      # IP/domain/hash analysis, threat actor profiling
REPORT_GENERATION   # Executive & technical report production
LOG_ANALYSIS        # SIEM log parsing, event correlation, alert enrichment
FORENSICS           # Host investigation, memory analysis, artifact collection
ATTACK_SURFACE      # Continuous exposure monitoring of internet-facing assets
ORCHESTRATION       # Task routing, workflow execution, agent communication
```

**`AgentStatus(str, Enum)`**:
```
INITIALIZING / IDLE / BUSY / ERROR / DISABLED / SHUTDOWN
```

**`ExecutionStatus(str, Enum)`**:
```
PENDING / RUNNING / SUCCESS / FAILED / TIMEOUT / CANCELLED
```

---

#### 2. `models.py` — Pydantic v2 Schemas

Use Pydantic v2 patterns: `model_config`, `field_validator`, `@classmethod` validators, UTC datetimes via `default_factory`.

**`AgentMetadata`** — frozen/immutable identity descriptor:
- `agent_id: UUID` — uuid4 default
- `name: str` — 3–128 chars
- `description: str` — max 512 chars
- `version: str` — semver pattern `^\d+\.\d+\.\d+$`
- `agent_type: AgentType`
- `capabilities: List[AgentCapability]` — deduplicate on validation
- `enabled: bool` — default True
- `created_at: datetime` — UTC default_factory
- `config: Dict[str, Any]` — agent-specific overrides
- `tags: List[str]` — e.g. `["prod", "wazuh"]`

**`AgentRuntimeState`** — mutable, held in-memory only:
- `agent_id, status, last_heartbeat, active_task_id, error_message, task_count, error_count`

**`AgentExecutionContext`** — input envelope for `execute()`:
- `task_id, capability, payload, organization_id, user_id, correlation_id, timeout_seconds (1–3600), metadata`
- Include `organization_id` and `user_id` for multi-tenant RBAC and audit trail

**`AgentExecutionResult`** — output envelope:
- `task_id, agent_id, status, output, error, started_at, completed_at, duration_ms`

**`AgentHealthReport`** — returned by `health_check()`:
- `agent_id, healthy, status, checks: Dict[str, bool], message, checked_at`

---

#### 3. `agent.py` — Abstract BaseAgent

```python
class BaseAgent(ABC):
    AGENT_TYPE: ClassVar[AgentType]
    AGENT_CAPABILITIES: ClassVar[List[AgentCapability]] = []
    AGENT_VERSION: ClassVar[str] = "1.0.0"

    def __init__(self, metadata: AgentMetadata) -> None: ...

    # Properties: agent_id, metadata, runtime, is_healthy, is_available

    @abstractmethod async def initialize(self) -> None: ...
    @abstractmethod async def execute(self, context: AgentExecutionContext) -> AgentExecutionResult: ...
    @abstractmethod async def health_check(self) -> AgentHealthReport: ...

    # Concrete helpers
    async def shutdown(self) -> None: ...
    def _build_result(...) -> AgentExecutionResult: ...
    def _mark_busy(task_id) / _mark_idle() / _mark_error(message): ...
```

Rules:
- `execute()` must **never raise** — catch all exceptions internally and return FAILED status
- `initialize()` **may raise** to prevent broken agents from registering
- Each agent gets a namespaced logger: `ghostforge.agents.{type}.{name}`
- `is_available` = IDLE + enabled (used by Orchestrator for routing)

---

#### 4. `registry.py` — AgentRegistry Singleton

```python
class AgentRegistry:
    HEARTBEAT_INTERVAL: int = 30

    @classmethod
    def get_instance(cls) -> "AgentRegistry": ...

    async def start(self) -> None: ...          # launch heartbeat loop (call in FastAPI lifespan)
    async def stop(self) -> None: ...           # shutdown all agents gracefully

    async def register_agent(self, agent: BaseAgent) -> None: ...
    async def unregister_agent(self, agent_id: UUID) -> None: ...

    async def get_agent(self, agent_id: UUID) -> BaseAgent: ...
    async def list_agents(self, enabled_only=False, status_filter=None) -> List[AgentMetadata]: ...
    async def find_agents_by_capability(self, capability, available_only=True) -> List[BaseAgent]: ...

    async def get_agent_health(self, agent_id: UUID) -> AgentHealthReport: ...
    async def get_registry_stats(self) -> dict: ...

    async def _heartbeat_loop(self) -> None: ...
```

Rules:
- Thread-safe: all mutations via `asyncio.Lock`
- `register_agent()` calls `agent.initialize()` then sets status to IDLE
- Double-checked locking after every `await` to guard concurrent registration races
- Heartbeat: agents failing health check → ERROR; auto-recover to IDLE when healthy again
- Custom exceptions: `AgentRegistryError`, `AgentNotFoundError`, `AgentAlreadyRegisteredError`

---

### Coding Standards

Match the existing GhostForge codebase conventions:
- **Logging**: `logging.getLogger("ghostforge.agents.*")` with `extra={}` dicts (compatible with existing `JSONFormatter`)
- **Async**: all I/O is `async def`, `asyncio.Lock` not `threading.Lock`
- **Type hints**: full annotations on all public methods
- **Docstrings**: Google-style on every class and public method
- **Imports**: absolute imports (`from app.agents.base.types import ...`)

---

### Do NOT Implement

- Any Red Team tools (nmap, amass, Shodan, CVE APIs)
- Any Blue Team integrations (Wazuh, Splunk, Elastic)
- LangGraph workflows or memory (Qdrant) — Phase 3
- Any concrete agent class — stubs only

---

### Return

1. All files with complete implementation
2. **Architecture summary** — how the four modules relate
3. **Registration flow** — step-by-step from `register_agent()` call to IDLE status
4. **Future integration points** — where Phase 2 Step 2 (concrete agents) plugs in