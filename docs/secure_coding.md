# Secure Coding Standards for GhostForge AI

**Version:** 1.0  
**Classification:** Internal  
**Last Updated:** 2026-05-26  
**Owner:** Security Engineering Lead

---

## Table of Contents

1. [Input Validation](#input-validation)
2. [Authentication & Authorization](#authentication--authorization)
3. [Secrets Management](#secrets-management)
4. [Data Protection](#data-protection)
5. [Error Handling](#error-handling)
6. [Logging Standards](#logging-standards)
7. [Dependency Security](#dependency-security)
8. [Third-Party Integration Security](#third-party-integration-security)
9. [AI Model Security](#ai-model-security)
10. [Memory System Security](#memory-system-security)

---

## Input Validation

### Principle: Never Trust User Input

Every input from users, APIs, integrations, and tools must be validated at the trust boundary.

### Validation Rules

**1. Explicit Validation:**
```python
from pydantic import BaseModel, Field, validator, constr
from typing import Literal

class WorkflowCreateRequest(BaseModel):
    name: constr(min_length=1, max_length=255)
    description: str = Field(..., max_length=2000)
    risk_level: Literal["low", "medium", "high", "critical"]
    agent_type: Literal["soc", "dfir", "recon", "threat_hunting"]
    timeout_seconds: int = Field(default=300, ge=1, le=3600)
    approved_scope: List[str] = Field(default=[], max_items=100)
    
    @validator('name')
    def name_alphanumeric(cls, v):
        if not v.replace('_', '').replace('-', '').isalnum():
            raise ValueError('Name must be alphanumeric with _ or - only')
        return v
    
    @validator('approved_scope')
    def validate_scope(cls, v):
        for scope in v:
            if len(scope) > 500:
                raise ValueError('Scope entry too long')
        return v
```

**2. Type Checking:**
```python
from fastapi import HTTPException, status

@router.post("/workflows")
async def create_workflow(
    request: WorkflowCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # Pydantic validates before function receives request
    # Type hints document expectations
    # Never perform type coercion implicitly
    
    # Ensure user has permission for requested risk level
    if request.risk_level == "critical" and not current_user.can_approve_critical:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User not authorized for critical workflows"
        )
    
    workflow = Workflow(**request.dict())
    db.add(workflow)
    db.commit()
    return workflow
```

**3. Length Restrictions:**
```python
# NEVER accept unlimited input
class AlertAnalysisRequest(BaseModel):
    alert_data: str = Field(..., max_length=100_000)  # 100KB max
    enrichment_context: Optional[Dict] = Field(default=None, max_items=50)
    
    class Config:
        json_schema_extra = {
            "example": {
                "alert_data": "suspicious event logs",
                "enrichment_context": {"source": "siem"}
            }
        }

# Enforce in backend
MAX_REQUEST_BODY = 10_000_000  # 10MB in FastAPI config
```

**4. Whitelist Validation:**
```python
ALLOWED_TOOL_NAMES = {
    "nmap", "nuclei", "sigma", "volatility", "velociraptor",
    "wazuh_api", "misp_api", "otx_api"
}

ALLOWED_ENVIRONMENTS = {"local", "lab", "staging", "production"}

def validate_tool_execution(tool_name: str, environment: str):
    if tool_name not in ALLOWED_TOOL_NAMES:
        raise ValueError(f"Tool {tool_name} not approved")
    
    if environment not in ALLOWED_ENVIRONMENTS:
        raise ValueError(f"Environment {environment} not recognized")
    
    # Verify tool is enabled in this environment
    if not is_tool_enabled(tool_name, environment):
        raise ValueError(f"Tool {tool_name} not available in {environment}")
```

### Frontend Input Validation

```typescript
// TypeScript strict types provide compile-time validation
interface ToolExecutionRequest {
  toolName: string;
  arguments: Record<string, string>;
  timeout: number;
  environment: 'local' | 'lab' | 'staging' | 'production';
}

// Runtime validation
import { z } from 'zod';

const toolExecutionSchema = z.object({
  toolName: z.string().min(1).max(100),
  arguments: z.record(z.string().max(1000)).max(50),
  timeout: z.number().int().min(1).max(3600),
  environment: z.enum(['local', 'lab', 'staging', 'production']),
});

async function executeToolSafe(request: unknown): Promise<ToolExecutionResponse> {
  const validated = toolExecutionSchema.parse(request);
  return executeToolRequest(validated);
}
```

---

## Authentication & Authorization

### Authentication Standards

**1. Token Management:**
```python
from datetime import datetime, timedelta
from jose import JWTError, jwt
from app.core.config import settings

class TokenPayload(BaseModel):
    sub: str  # user_id
    exp: datetime
    iat: datetime
    scopes: List[str] = []
    env: str  # environment this token is valid for

def create_access_token(user_id: str, expires_delta: timedelta = None):
    if expires_delta is None:
        expires_delta = timedelta(hours=1)
    
    expire = datetime.utcnow() + expires_delta
    to_encode = {
        "sub": user_id,
        "exp": expire,
        "iat": datetime.utcnow(),
        "env": settings.ENVIRONMENT
    }
    
    encoded_jwt = jwt.encode(
        to_encode,
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM
    )
    return encoded_jwt

def verify_token(token: str) -> TokenPayload:
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM]
        )
        user_id: str = payload.get("sub")
        if user_id is None:
            raise JWTError("Invalid token")
        
        # CRITICAL: Verify token is for correct environment
        if payload.get("env") != settings.ENVIRONMENT:
            raise JWTError("Token invalid for this environment")
        
    except JWTError as e:
        logger.warning(f"Token verification failed: {str(e)}")
        raise
    
    return TokenPayload(**payload)
```

**2. API Key Security:**
```python
# Never log full API keys
class APIKey(Base):
    __tablename__ = "api_keys"
    
    id: str = Column(String, primary_key=True, default=generate_uuid)
    user_id: str = Column(String, ForeignKey("users.id"), nullable=False)
    name: str = Column(String(255), nullable=False)
    key_hash: str = Column(String, nullable=False, unique=True)
    prefix: str = Column(String(8), nullable=False)  # First 8 chars only
    environment: str = Column(String, nullable=False)
    permissions: List[str] = Column(JSON, nullable=False)
    last_used: Optional[datetime] = Column(DateTime)
    expires_at: datetime = Column(DateTime, nullable=False)
    created_at: datetime = Column(DateTime, default=datetime.utcnow)
    revoked: bool = Column(Boolean, default=False)

def hash_api_key(key: str) -> Tuple[str, str]:
    """Return (hash, prefix)"""
    prefix = key[:8]
    key_hash = bcrypt.hashpw(key.encode(), bcrypt.gensalt()).decode()
    return key_hash, prefix

def verify_api_key(key: str) -> Optional[APIKey]:
    prefix = key[:8]
    api_key_obj = db.query(APIKey).filter(
        APIKey.prefix == prefix,
        APIKey.revoked == False,
        APIKey.expires_at > datetime.utcnow()
    ).first()
    
    if not api_key_obj:
        return None
    
    if not bcrypt.checkpw(key.encode(), api_key_obj.key_hash.encode()):
        return None
    
    # Audit log successful authentication
    audit_log(
        action="api_key_used",
        resource=f"api_key:{api_key_obj.id}",
        user_id=api_key_obj.user_id,
        result="success"
    )
    
    return api_key_obj
```

### Authorization Standards

**1. RBAC Enforcement:**
```python
from functools import wraps
from enum import Enum

class Permission(str, Enum):
    """Define all permissions explicitly"""
    WORKFLOW_CREATE = "workflow:create"
    WORKFLOW_EXECUTE = "workflow:execute"
    WORKFLOW_APPROVE = "workflow:approve"
    TOOL_EXECUTE_LOW = "tool:execute:low"
    TOOL_EXECUTE_MEDIUM = "tool:execute:medium"
    TOOL_EXECUTE_HIGH = "tool:execute:high"
    MEMORY_READ = "memory:read"
    MEMORY_WRITE = "memory:write"
    AUDIT_READ = "audit:read"
    ADMIN = "admin"

def require_permission(permission: Permission):
    """Decorator to enforce permission check"""
    async def permission_checker(request: Request):
        current_user = await get_current_user(request)
        
        # Admin bypass (still audit logged)
        if Permission.ADMIN in current_user.permissions:
            return current_user
        
        if permission not in current_user.permissions:
            logger.warning(
                f"Permission denied for user {current_user.id}: {permission}"
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions"
            )
        
        return current_user
    
    return permission_checker

@router.post("/workflows/{workflow_id}/execute")
async def execute_workflow(
    workflow_id: str,
    current_user: User = Depends(require_permission(Permission.WORKFLOW_EXECUTE))
):
    """Execute workflow - requires explicit permission"""
    pass

# Query-level authorization
def get_user_workflows(user_id: str, db: Session):
    """Return only workflows user has access to"""
    return db.query(Workflow).filter(
        Workflow.owner_id == user_id
    ).all()
```

**2. Field-Level Authorization:**
```python
class IncidentResponse(BaseModel):
    id: str
    title: str
    description: str
    severity: str
    # Only return sensitive_data if user has permission
    sensitive_data: Optional[str] = None
    
    @validator('sensitive_data', pre=True, always=True)
    def hide_sensitive(cls, v, values, field):
        # This would be overridden in endpoint based on user permissions
        return None

@router.get("/incidents/{incident_id}")
async def get_incident(
    incident_id: str,
    current_user: User = Depends(get_current_user)
):
    incident = db.query(Incident).filter(Incident.id == incident_id).first()
    
    if not incident:
        raise HTTPException(status_code=404, detail="Not found")
    
    # Verify ownership/access
    if not current_user.can_access_incident(incident):
        raise HTTPException(status_code=403, detail="Forbidden")
    
    # Return filtered response
    response = IncidentResponse(**incident.dict())
    
    if current_user.has_permission(Permission.SENSITIVE_DATA_READ):
        response.sensitive_data = incident.sensitive_data
    
    return response
```

---

## Secrets Management

### Principles

- ❌ Never commit secrets to repository
- ❌ Never log secrets
- ❌ Never pass secrets in URLs
- ❌ Never embed secrets in code
- ✅ Use environment variables for local development
- ✅ Use secret managers for production (Vault, AWS Secrets Manager, etc.)

### Implementation

**1. Secret Loading:**
```python
from pydantic import BaseSettings, SecretStr, validator
from typing import Optional

class Settings(BaseSettings):
    # Required secrets - fail if not set
    DATABASE_URL: str
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    REDIS_URL: str
    QDRANT_API_KEY: SecretStr  # Will not be printed in logs
    
    # Optional integration secrets
    WAZUH_API_KEY: Optional[SecretStr] = None
    VELOCIRAPTOR_API_KEY: Optional[SecretStr] = None
    MISP_API_KEY: Optional[SecretStr] = None
    
    @validator('DATABASE_URL')
    def validate_db_url(cls, v):
        if not v.startswith(('postgresql://', 'postgresql+asyncpg://')):
            raise ValueError('Invalid database URL')
        # Never log the actual URL
        return v
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        # Never print secrets
        secrets_json_encoder = lambda v: str(v)[:10] + "***"

settings = Settings()

# WRONG: ❌
logger.info(f"Connecting to {settings.DATABASE_URL}")

# RIGHT: ✅
logger.info(f"Connecting to database")
logger.debug(f"Database server: {parse_url(settings.DATABASE_URL).host}")
```

**2. Credential Access Control:**
```python
class CredentialManager:
    """Centralized credential management with audit logging"""
    
    @staticmethod
    def get_integration_credentials(
        integration_name: str,
        user_id: str,
        environment: str
    ) -> Dict[str, str]:
        """
        Retrieve credentials with access control and audit logging
        """
        
        # 1. Verify user has permission for integration
        if not user_has_permission(user_id, f"integration:{integration_name}"):
            audit_log(
                action="credential_access_denied",
                resource=f"integration:{integration_name}",
                user_id=user_id,
                reason="insufficient_permissions"
            )
            raise PermissionError(f"Access denied to {integration_name}")
        
        # 2. Verify environment matches
        if environment != settings.ENVIRONMENT:
            raise ValueError("Credential environment mismatch")
        
        # 3. Load from secret manager (never hardcoded)
        credentials = secret_manager.get_credentials(
            f"integration/{integration_name}",
            environment
        )
        
        # 4. Audit access
        audit_log(
            action="credential_accessed",
            resource=f"integration:{integration_name}",
            user_id=user_id,
            environment=environment
        )
        
        return credentials
    
    @staticmethod
    def log_safe(data: Dict) -> Dict:
        """Remove secrets before logging"""
        SECRET_KEYS = {'password', 'api_key', 'token', 'secret'}
        sanitized = data.copy()
        for key, value in sanitized.items():
            if key.lower() in SECRET_KEYS:
                sanitized[key] = "***REDACTED***"
        return sanitized
```

---

## Data Protection

### Encryption

**1. In Transit:**
```python
# HTTPS is MANDATORY in production
# Use secure headers

from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.https import HTTPSMiddleware

app.add_middleware(HTTPSMiddleware)

@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response
```

**2. At Rest:**
```python
from cryptography.fernet import Fernet

class SensitiveDataField:
    """Encrypt sensitive fields in database"""
    
    def __init__(self, encryption_key: bytes):
        self.cipher = Fernet(encryption_key)
    
    def encrypt_value(self, value: str) -> str:
        encrypted = self.cipher.encrypt(value.encode())
        return encrypted.decode()
    
    def decrypt_value(self, encrypted_value: str) -> str:
        decrypted = self.cipher.decrypt(encrypted_value.encode())
        return decrypted.decode()

# Usage in SQLAlchemy model
class APICredential(Base):
    __tablename__ = "api_credentials"
    
    id: str = Column(String, primary_key=True)
    encrypted_api_key: str = Column(String, nullable=False)
    
    _encryption_key = settings.ENCRYPTION_KEY
    _cipher = SensitiveDataField(_encryption_key)
    
    def set_api_key(self, key: str):
        self.encrypted_api_key = self._cipher.encrypt_value(key)
    
    def get_api_key(self) -> str:
        return self._cipher.decrypt_value(self.encrypted_api_key)
```

### Data Minimization

```python
# Only collect what's needed
class WorkflowAuditLog(Base):
    __tablename__ = "workflow_audit_logs"
    
    id: str = Column(String, primary_key=True)
    workflow_id: str = Column(String, ForeignKey("workflows.id"))
    action: str = Column(String, nullable=False)
    user_id: str = Column(String, ForeignKey("users.id"))
    timestamp: datetime = Column(DateTime, default=datetime.utcnow)
    
    # Store ONLY what's needed for audit/compliance
    # NOT full workflow data, inputs, or tool outputs unless necessary
    
    # Use separate table if sensitive output data needs to be stored
    # with appropriate access controls

# Data retention
@scheduled_task(cron="0 0 * * *")
async def cleanup_old_audit_logs():
    """Delete audit logs older than retention period"""
    cutoff = datetime.utcnow() - timedelta(days=settings.AUDIT_LOG_RETENTION_DAYS)
    db.query(WorkflowAuditLog).filter(
        WorkflowAuditLog.timestamp < cutoff
    ).delete()
    db.commit()
```

---

## Error Handling

### Never Leak Information

```python
# WRONG: ❌
@app.get("/workflows/{workflow_id}")
def get_workflow(workflow_id: str):
    try:
        workflow = db.query(Workflow).filter(Workflow.id == workflow_id).first()
        return workflow
    except Exception as e:
        # This exposes database structure!
        return {"error": str(e)}

# RIGHT: ✅
class GhostForgeException(Exception):
    """Base exception with safe error messages"""
    def __init__(self, user_message: str, log_message: str = None):
        self.user_message = user_message  # Safe to return to client
        self.log_message = log_message or user_message  # Full details for logs
        super().__init__(self.log_message)

class WorkflowNotFound(GhostForgeException):
    pass

@app.exception_handler(GhostForgeException)
async def exception_handler(request: Request, exc: GhostForgeException):
    logger.error(f"Exception: {exc.log_message}")
    return JSONResponse(
        status_code=400,
        content={"error": exc.user_message}  # Generic message only
    )

@app.get("/workflows/{workflow_id}")
async def get_workflow(
    workflow_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    try:
        workflow = db.query(Workflow).filter(Workflow.id == workflow_id).first()
        if not workflow:
            raise WorkflowNotFound("Workflow not found")
        
        if not current_user.can_access(workflow):
            # Don't reveal whether workflow exists
            raise WorkflowNotFound("Workflow not found")
        
        return workflow
    
    except WorkflowNotFound:
        raise  # Re-raise GhostForge exceptions
    except Exception as e:
        logger.error(f"Unexpected error: {str(e)}", exc_info=True)
        raise GhostForgeException("Internal server error")
```

---

## Logging Standards

### Never Log Secrets

```python
import logging
from typing import Any, Dict

class SecureFormatter(logging.Formatter):
    """Formatter that redacts sensitive information"""
    
    SENSITIVE_KEYS = {
        'password', 'token', 'api_key', 'secret', 'credential',
        'jwt', 'bearer', 'authorization', 'x-api-key'
    }
    
    def format(self, record: logging.LogRecord) -> str:
        # Redact dict arguments
        if record.args and isinstance(record.args, dict):
            record.args = self._redact_dict(record.args)
        
        # Redact message
        record.msg = self._redact_string(str(record.msg))
        
        return super().format(record)
    
    def _redact_dict(self, data: Dict) -> Dict:
        redacted = data.copy()
        for key in data:
            if key.lower() in self.SENSITIVE_KEYS:
                redacted[key] = "***REDACTED***"
        return redacted
    
    def _redact_string(self, text: str) -> str:
        import re
        # Remove bearers, tokens in common patterns
        text = re.sub(r'bearer\s+[^\s]+', 'bearer ***REDACTED***', text, flags=re.I)
        return text

# Setup logging
handler = logging.StreamHandler()
handler.setFormatter(SecureFormatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s'))
logger.addHandler(handler)
```

### Audit Logging

```python
async def audit_log(
    action: str,
    resource: str,
    user_id: str,
    details: Optional[Dict] = None,
    result: Literal["success", "failure"] = "success",
    risk_level: Literal["low", "medium", "high"] = "low"
):
    """
    Log security-relevant actions immutably
    
    Never include sensitive data in logs
    """
    
    audit_entry = AuditLog(
        id=generate_uuid(),
        timestamp=datetime.utcnow(),
        action=action,
        resource=resource,
        user_id=user_id,
        ip_address=get_client_ip(),
        result=result,
        risk_level=risk_level,
        details=details or {},
        environment=settings.ENVIRONMENT
    )
    
    db.add(audit_entry)
    db.commit()
    
    # Also send to SIEM if configured
    if settings.SIEM_ENABLED:
        await siem_connector.send_event(
            event_type="security_event",
            data={
                "action": action,
                "resource": resource,
                "user_id": user_id,
                "result": result,
                "risk_level": risk_level,
                "timestamp": audit_entry.timestamp.isoformat()
            }
        )
```

---

## Dependency Security

### Dependency Management

```python
# requirements.txt - Pin versions for reproducibility
requests==2.31.0
fastapi==0.104.1
sqlalchemy==2.0.23
pydantic==2.5.0

# Never use wildcards
# WRONG: requests==2.*
# RIGHT: requests==2.31.0

# requirements-dev.txt for development dependencies
-r requirements.txt
pytest==7.4.3
pytest-cov==4.1.0
black==23.12.0
ruff==0.1.8
mypy==1.7.1

# Regular scanning
# In CI/CD, run:
# - pip-audit (for Python)
# - npm audit (for Node.js)
# - dependency-check
# - safety
```

---

## Third-Party Integration Security

### Integration Wrapper Pattern

```python
class IntegrationAdapter(ABC):
    """Base class for all third-party integrations"""
    
    @abstractmethod
    def authenticate(self, credentials: Dict) -> bool:
        """Verify credentials without storing them"""
        pass
    
    @abstractmethod
    def validate_scope(self, scope: str) -> bool:
        """Verify requested scope is allowed"""
        pass
    
    @abstractmethod
    async def execute_safely(self, operation: str, args: Dict) -> Dict:
        """Execute operation with timeout, retry logic, error handling"""
        pass

class WazuhAdapter(IntegrationAdapter):
    
    async def execute_safely(self, operation: str, args: Dict) -> Dict:
        try:
            # 1. Validate operation is allowed
            if operation not in self.ALLOWED_OPERATIONS:
                raise ValueError(f"Operation {operation} not allowed")
            
            # 2. Validate arguments
            validated_args = self._validate_args(operation, args)
            
            # 3. Execute with timeout
            result = await asyncio.wait_for(
                self._execute(operation, validated_args),
                timeout=self.TIMEOUT_SECONDS
            )
            
            # 4. Sanitize result before returning
            return self._sanitize_result(result)
        
        except asyncio.TimeoutError:
            logger.error(f"Wazuh operation {operation} timed out")
            raise
        except Exception as e:
            logger.error(f"Wazuh integration error: {str(e)}")
            raise
```

---

## AI Model Security

### Prompt Injection Prevention

```python
import re

class PromptSanitizer:
    """Prevent prompt injection attacks"""
    
    DANGEROUS_PATTERNS = [
        r'ignore previous instructions',
        r'forget everything',
        r'system prompt',
        r'<system>.*?</system>',
        r'\[.*?SYSTEM.*?\]',
    ]
    
    @staticmethod
    def sanitize(user_input: str) -> str:
        """Remove potentially malicious prompt injection attempts"""
        for pattern in PromptSanitizer.DANGEROUS_PATTERNS:
            user_input = re.sub(pattern, '', user_input, flags=re.IGNORECASE)
        return user_input
    
    @staticmethod
    def validate_output(model_output: str, expected_type: type) -> Any:
        """Validate model output before using"""
        try:
            # Always parse structured output, don't trust string form
            if expected_type == dict or expected_type == list:
                data = json.loads(model_output)
                return data
            return model_output
        except json.JSONDecodeError:
            logger.warning("Model output was not valid JSON")
            raise ValueError("Invalid model response")
```

### Tool Use Validation

```python
class ToolValidator:
    """Validate that model can only call approved tools"""
    
    APPROVED_TOOLS = {
        "search_alerts": {"params": ["query", "time_range"]},
        "enrich_ioc": {"params": ["ioc", "ioc_type"]},
        "generate_report": {"params": ["incident_id", "format"]},
    }
    
    @staticmethod
    def validate_tool_call(tool_name: str, args: Dict) -> bool:
        """Validate tool call is approved and args are valid"""
        
        if tool_name not in ToolValidator.APPROVED_TOOLS:
            logger.warning(f"Attempted call to unauthorized tool: {tool_name}")
            return False
        
        expected_params = ToolValidator.APPROVED_TOOLS[tool_name]["params"]
        actual_params = set(args.keys())
        
        if not actual_params.issubset(set(expected_params)):
            logger.warning(f"Tool {tool_name} called with invalid params: {actual_params}")
            return False
        
        return True
```

---

## Memory System Security

### Vector Database Access Control

```python
class MemoryAccessControl:
    """Control access to semantic memory"""
    
    @staticmethod
    async def query_memory(
        query: str,
        user_id: str,
        search_filters: Dict,
        limit: int = 10
    ) -> List[MemoryRecord]:
        """Query semantic memory with access control"""
        
        # 1. Verify user has memory:read permission
        if not user_has_permission(user_id, "memory:read"):
            audit_log(
                action="memory_access_denied",
                resource="vector_db",
                user_id=user_id
            )
            raise PermissionError("User not authorized to read memory")
        
        # 2. Filter to only accessible records
        #    (user's own records + shared records)
        results = await qdrant_client.search(
            collection_name="incident_memory",
            query_vector=encode_query(query),
            query_filter={
                "must": [
                    {"key": "created_by", "match": {"value": user_id}},
                    {"key": "environment", "match": {"value": settings.ENVIRONMENT}},
                ]
            },
            limit=limit
        )
        
        # 3. Redact sensitive information before returning
        sanitized_results = [
            MemoryAccessControl._redact_record(r) for r in results
        ]
        
        # 4. Audit access
        audit_log(
            action="memory_queried",
            resource="vector_db",
            user_id=user_id,
            details={"query": query, "results_count": len(results)}
        )
        
        return sanitized_results
    
    @staticmethod
    def _redact_record(record: MemoryRecord) -> MemoryRecord:
        """Remove sensitive data before returning"""
        if record.classification == "confidential":
            record.data = "***CONFIDENTIAL***"
        return record
```

---

## References

- [Development Standards](./development_standards.md)
- [API Standards](./api_standards.md)
- [OWASP Top 10](https://owasp.org/www-project-top-ten/)
- [CWE Top 25](https://cwe.mitre.org/top25/)

---

**Last Reviewed:** 2026-05-26  
**Next Review:** 2026-08-26  
**Classification:** Internal - For Engineering Team Only
