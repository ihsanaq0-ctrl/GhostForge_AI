# API Standards for GhostForge AI

**Version:** 1.0  
**Last Updated:** 2026-05-26  
**Owner:** API Architect

---

## REST API Design Standards

### Base URL Structure

```
https://api.ghostforge-ai.com/api/v1
https://ghostforge-ai.local:5000/api/v1  # Local development
```

### Versioning Strategy

Use **URL versioning** for stability and clarity:

- `/api/v1/` - Current stable version
- `/api/v2/` - Future breaking changes

Maintain backward compatibility within major version. Deprecate endpoints with warning headers 6 months before removal.

### HTTP Methods

| Method | Meaning | Response | Idempotent |
|--------|---------|----------|-----------|
| GET | Retrieve | 200 OK | Yes |
| POST | Create | 201 Created | No |
| PUT | Replace (full) | 200 OK | Yes |
| PATCH | Modify (partial) | 200 OK | No |
| DELETE | Remove | 204 No Content | Yes |

### Status Codes

```
2xx - Success
  200 OK             - Successful GET, PUT, PATCH
  201 Created        - Successful POST (resource created)
  202 Accepted       - Request accepted for async processing
  204 No Content     - Successful DELETE or empty response

3xx - Redirection (avoid in APIs)
  301/302 - Don't use, breaks clients

4xx - Client Error
  400 Bad Request    - Malformed request (validation error)
  401 Unauthorized   - Missing/invalid authentication
  403 Forbidden      - Authenticated but insufficient permissions
  404 Not Found      - Resource doesn't exist
  409 Conflict       - Resource conflict (already exists, stale data)
  422 Unprocessable Entity - Validation error (semantic)
  429 Too Many Requests - Rate limited

5xx - Server Error
  500 Internal Server Error - Unexpected error
  503 Service Unavailable - Maintenance mode
```

**Never use 4xx for server errors or 2xx for errors.**

### Request/Response Format

All endpoints use JSON:

```
Content-Type: application/json
Accept: application/json
```

### Request Structure

```json
{
  "name": "new_workflow",
  "risk_level": "high",
  "agent_type": "soc",
  "timeout_seconds": 300
}
```

### Response Structure

**Successful Response:**
```json
{
  "status": "success",
  "data": {
    "id": "wf_123",
    "name": "new_workflow",
    "created_at": "2026-05-26T10:30:00Z",
    "created_by": "user_456"
  },
  "meta": {
    "request_id": "req_789xyz",
    "timestamp": "2026-05-26T10:30:00Z"
  }
}
```

**Error Response:**
```json
{
  "status": "error",
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Invalid risk_level: must be low|medium|high|critical",
    "details": [
      {
        "field": "risk_level",
        "issue": "Invalid value 'extreme'",
        "allowed": ["low", "medium", "high", "critical"]
      }
    ]
  },
  "meta": {
    "request_id": "req_789xyz",
    "timestamp": "2026-05-26T10:30:00Z"
  }
}
```

### Endpoint Design

**Resource-based URLs (not action-based):**

```
✅ Good
POST   /api/v1/workflows              # Create workflow
GET    /api/v1/workflows              # List workflows
GET    /api/v1/workflows/wf_123       # Get specific workflow
PUT    /api/v1/workflows/wf_123       # Update workflow
DELETE /api/v1/workflows/wf_123       # Delete workflow
GET    /api/v1/workflows/wf_123/approvals  # Get approvals for workflow

❌ Bad
POST   /api/v1/create-workflow        # Action in URL
GET    /api/v1/get-workflows          # Redundant "get-"
POST   /api/v1/workflows/approve      # Use PATCH or sub-resource
```

### Filtering, Sorting, Pagination

**Query Parameters:**

```
# Filtering
GET /api/v1/workflows?risk_level=high&status=pending

# Sorting
GET /api/v1/workflows?sort=-created_at,name  # - = descending

# Pagination
GET /api/v1/workflows?page=2&per_page=20

# Combined
GET /api/v1/workflows?risk_level=high&status=pending&sort=-created_at&page=1&per_page=50
```

**Pagination Response:**

```json
{
  "status": "success",
  "data": [
    {"id": "wf_1", "name": "Workflow 1"},
    {"id": "wf_2", "name": "Workflow 2"}
  ],
  "pagination": {
    "page": 1,
    "per_page": 20,
    "total": 125,
    "total_pages": 7,
    "has_next": true,
    "has_prev": false
  }
}
```

### Pydantic Request/Response Models

```python
from pydantic import BaseModel, Field, validator
from typing import Optional, Literal
from datetime import datetime

class WorkflowCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=2000)
    risk_level: Literal["low", "medium", "high", "critical"]
    agent_type: Literal["soc", "dfir", "recon", "threat_hunting"]
    timeout_seconds: int = Field(default=300, ge=1, le=3600)
    
    class Config:
        json_schema_extra = {
            "example": {
                "name": "SOC Alert Triage",
                "description": "Daily alert triage workflow",
                "risk_level": "low",
                "agent_type": "soc",
                "timeout_seconds": 300
            }
        }

class WorkflowResponse(BaseModel):
    id: str
    name: str
    description: Optional[str]
    risk_level: str
    agent_type: str
    status: str
    created_by: str
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True  # SQLAlchemy compatibility

class WorkflowListResponse(BaseModel):
    workflows: List[WorkflowResponse]
    pagination: PaginationInfo
```

### FastAPI Implementation

```python
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

router = APIRouter(prefix="/api/v1/workflows", tags=["workflows"])

@router.post(
    "/",
    response_model=WorkflowResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create Workflow",
    description="Create a new workflow for agent execution"
)
async def create_workflow(
    request: WorkflowCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
) -> WorkflowResponse:
    """
    Create a new workflow.
    
    **Parameters:**
    - **name**: Workflow name
    - **risk_level**: low, medium, high, or critical
    - **agent_type**: soc, dfir, recon, or threat_hunting
    
    **Returns:**
    - Newly created workflow object with ID
    
    **Security:** Requires authentication and WORKFLOW_CREATE permission
    """
    
    if not current_user.has_permission("workflow:create"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions to create workflow"
        )
    
    workflow = Workflow(
        **request.dict(),
        created_by=current_user.id
    )
    db.add(workflow)
    db.commit()
    db.refresh(workflow)
    
    audit_log(
        action="workflow_created",
        resource=f"workflow:{workflow.id}",
        user_id=current_user.id,
        risk_level=request.risk_level
    )
    
    return WorkflowResponse.from_orm(workflow)

@router.get(
    "/",
    response_model=WorkflowListResponse,
    summary="List Workflows",
    description="List workflows with optional filtering and pagination"
)
async def list_workflows(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    risk_level: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
) -> WorkflowListResponse:
    """
    List workflows.
    
    **Query Parameters:**
    - **skip**: Number of records to skip (pagination)
    - **limit**: Number of records to return (max 100)
    - **risk_level**: Filter by risk level
    - **status**: Filter by status
    """
    
    query = db.query(Workflow).filter(Workflow.created_by == current_user.id)
    
    if risk_level:
        query = query.filter(Workflow.risk_level == risk_level)
    if status:
        query = query.filter(Workflow.status == status)
    
    total = query.count()
    workflows = query.offset(skip).limit(limit).all()
    
    return WorkflowListResponse(
        workflows=[WorkflowResponse.from_orm(w) for w in workflows],
        pagination=PaginationInfo(
            skip=skip,
            limit=limit,
            total=total
        )
    )

@router.get(
    "/{workflow_id}",
    response_model=WorkflowResponse,
    summary="Get Workflow"
)
async def get_workflow(
    workflow_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
) -> WorkflowResponse:
    """Get a specific workflow by ID."""
    
    workflow = db.query(Workflow).filter(Workflow.id == workflow_id).first()
    
    if not workflow:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workflow not found"
        )
    
    if not current_user.can_access(workflow):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Workflow not found"  # Don't leak that it exists
        )
    
    return WorkflowResponse.from_orm(workflow)

@router.delete(
    "/{workflow_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete Workflow"
)
async def delete_workflow(
    workflow_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Delete a workflow."""
    
    workflow = db.query(Workflow).filter(Workflow.id == workflow_id).first()
    
    if not workflow:
        raise HTTPException(status_code=404, detail="Not found")
    
    if workflow.created_by != current_user.id:
        raise HTTPException(status_code=403, detail="Forbidden")
    
    db.delete(workflow)
    db.commit()
    
    audit_log(
        action="workflow_deleted",
        resource=f"workflow:{workflow_id}",
        user_id=current_user.id
    )
```

### Error Response Standards

```python
class ErrorDetail(BaseModel):
    code: str
    message: str
    field: Optional[str] = None

class ErrorResponse(BaseModel):
    status: Literal["error"]
    error: ErrorDetail
    meta: Meta

# Validation error
{
  "status": "error",
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation failed for request",
    "fields": [
      {"field": "risk_level", "code": "INVALID_VALUE", "message": "Must be one of: low, medium, high, critical"}
    ]
  }
}

# Not found
{
  "status": "error",
  "error": {
    "code": "NOT_FOUND",
    "message": "Resource not found"
  }
}

# Unauthorized
{
  "status": "error",
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Authentication required"
  }
}
```

---

## WebSocket Standards

For real-time updates (workflow status, agent output, approvals):

```typescript
// Frontend
const ws = new WebSocket('wss://api.ghostforge-ai.com/api/v1/ws/workflow-events');

ws.onmessage = (event) => {
  const message = JSON.parse(event.data);
  
  if (message.type === 'workflow_status') {
    updateWorkflowStatus(message.data);
  } else if (message.type === 'agent_output') {
    appendAgentOutput(message.data);
  } else if (message.type === 'approval_request') {
    showApprovalDialog(message.data);
  }
};

ws.send(JSON.stringify({
  action: 'subscribe',
  workflow_id: 'wf_123'
}));
```

```python
# Backend
@app.websocket("/api/v1/ws/workflow-events")
async def websocket_endpoint(websocket: WebSocket, current_user: User = Depends(get_current_user)):
    await websocket.accept()
    
    try:
        while True:
            data = await websocket.receive_json()
            
            if data['action'] == 'subscribe':
                workflow_id = data['workflow_id']
                
                # Verify access
                if not current_user.can_access_workflow(workflow_id):
                    await websocket.send_json({
                        'type': 'error',
                        'message': 'Access denied'
                    })
                    continue
                
                # Subscribe to workflow updates
                await subscribe_to_workflow(websocket, workflow_id, current_user.id)
    
    except WebSocketDisconnect:
        logger.info(f"User {current_user.id} disconnected")
```

---

## API Documentation

All APIs must have OpenAPI documentation (auto-generated by FastAPI):

```python
# In main.py
from fastapi.openapi.utils import get_openapi

def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema
    
    openapi_schema = get_openapi(
        title="GhostForge AI API",
        version="1.0.0",
        description="Purple-team AI orchestration platform API",
        routes=app.routes,
    )
    
    # Add security schemes
    openapi_schema["components"]["securitySchemes"] = {
        "bearer": {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT"
        }
    }
    
    app.openapi_schema = openapi_schema
    return app.openapi_schema

app.openapi = custom_openapi
```

Access at: `http://localhost:5000/docs` (Swagger UI) or `/redoc` (ReDoc)

---

**Last Reviewed:** 2026-05-26
