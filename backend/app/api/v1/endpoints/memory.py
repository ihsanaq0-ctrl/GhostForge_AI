"""Memory REST API endpoints - CRUD + semantic search for agent memories."""

import logging
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.dependencies import get_memory_manager, get_auth_context
from app.dependencies.auth import AuthContext
from app.memory import MemoryManager
from app.memory.base.models import (
    MemoryContent,
    MemoryMetadata,
    MemoryRecord,
    MemorySearchQuery,
    MemorySearchResult,
    MemoryStoreRequest as MemoryStoreDomainRequest,
)
from app.memory.base.types import (
    MemoryScope,
    MemoryStatus,
    MemoryType,
    RetentionPolicy,
    SearchStrategy,
)
from app.schemas.memory import (
    MemoryStoreRequest,
    MemorySearchRequest,
    MemoryResponse,
    MemorySearchResponse,
    MemoryStatsResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/memory", tags=["memory"])


def _record_to_response(record: MemoryRecord) -> MemoryResponse:
    """Convert domain MemoryRecord to response schema."""
    m = record.metadata
    return MemoryResponse(
        memory_id=str(m.memory_id),
        memory_type=m.memory_type.value if hasattr(m.memory_type, "value") else str(m.memory_type),
        title=m.title,
        scope=m.scope.value if hasattr(m.scope, "value") else str(m.scope),
        status=m.status.value if hasattr(m.status, "value") else str(m.status),
        retention_policy=m.retention_policy.value if hasattr(m.retention_policy, "value") else str(m.retention_policy),
        tags=m.tags,
        confidence=m.confidence,
        importance_score=m.importance_score,
        summary=record.content.summary,
        key_facts=record.content.key_facts,
        organization_id=m.organization_id,
        access_count=m.access_count,
        created_at=m.created_at.isoformat() if hasattr(m.created_at, "isoformat") else str(m.created_at),
        updated_at=m.updated_at.isoformat() if hasattr(m.updated_at, "isoformat") else str(m.updated_at),
        expires_at=m.expires_at.isoformat() if m.expires_at else None,
    )


@router.post("", response_model=MemoryResponse, status_code=status.HTTP_201_CREATED)
async def store_memory(
    request: MemoryStoreRequest,
    ctx: AuthContext = Depends(get_auth_context),
    memory_manager: MemoryManager = Depends(get_memory_manager),
) -> MemoryResponse:
    """Store a new memory record. Organization is derived from auth context."""
    try:
        mem_type = MemoryType(request.memory_type.lower())
        scope = MemoryScope(request.scope.lower())
        retention = RetentionPolicy(request.retention_policy.lower())
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e)) from e

    store_req = MemoryStoreDomainRequest(
        memory_type=mem_type,
        title=request.title,
        scope=scope,
        retention_policy=retention,
        tags=request.tags,
        confidence=request.confidence,
        importance_score=request.importance_score,
        organization_id=str(ctx.organization_id),
        content=MemoryContent(
            raw=request.raw_content,
            structured=request.structured_content,
            summary=request.summary,
            key_facts=request.key_facts,
        ),
    )

    try:
        record = await memory_manager.store_memory(store_req)
        return _record_to_response(record)
    except Exception as e:
        logger.error(f"Failed to store memory: {str(e)}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to store memory") from e


@router.get("/summary", response_model=MemoryStatsResponse)
async def get_memory_stats(
    ctx: AuthContext = Depends(get_auth_context),
    memory_manager: MemoryManager = Depends(get_memory_manager),
) -> MemoryStatsResponse:
    """Get memory statistics overview — scoped to the caller's organization."""
    try:
        org_scope = (
            None
            if (ctx.is_superuser and ctx.organization_id is None)
            else str(ctx.organization_id)
        )
        stats = await memory_manager.get_org_stats(organization_id=org_scope)
        return MemoryStatsResponse(**stats)
    except Exception as e:
        logger.error(f"Failed to get memory stats: {str(e)}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to retrieve statistics") from e


@router.get("/{memory_id}", response_model=MemoryResponse)
async def get_memory(
    memory_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    memory_manager: MemoryManager = Depends(get_memory_manager),
) -> MemoryResponse:
    """Retrieve a memory by its UUID — scoped to the caller's organization."""
    try:
        uid = UUID(memory_id)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid memory ID format")

    record = await memory_manager.retrieve_memory(uid)
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory not found")

    # Tenant isolation: fail closed unless superuser with no org filter
    record_org = getattr(record.metadata, "organization_id", None)
    if not (ctx.is_superuser and ctx.organization_id is None):
        if record_org is None or str(record_org) != str(ctx.organization_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory not found")

    return _record_to_response(record)


@router.delete("/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_memory(
    memory_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    hard_delete: bool = Query(False, description="Permanently delete instead of soft-delete"),
    memory_manager: MemoryManager = Depends(get_memory_manager),
) -> None:
    """Delete a memory record (soft by default).

    Hard delete is restricted to superusers/admins.
    """
    # Restrict hard delete to superusers
    if hard_delete and not ctx.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Hard delete requires superuser privileges",
        )

    try:
        uid = UUID(memory_id)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid memory ID format")

    # Verify ownership before delete (fail closed)
    record = await memory_manager.retrieve_memory(uid)
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory not found")
    record_org = getattr(record.metadata, "organization_id", None)
    if not (ctx.is_superuser and ctx.organization_id is None):
        if record_org is None or str(record_org) != str(ctx.organization_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory not found")

    await memory_manager.delete_memory(uid, hard_delete=hard_delete)  # type: ignore[arg-type]


@router.post("/search", response_model=MemorySearchResponse)
async def search_memories(
    request: MemorySearchRequest,
    ctx: AuthContext = Depends(get_auth_context),
    memory_manager: MemoryManager = Depends(get_memory_manager),
) -> MemorySearchResponse:
    """Search memories — always scoped to the caller's organization."""
    query = MemorySearchQuery(
        query_text=request.query,
        memory_types=[MemoryType(t) for t in request.memory_types] if request.memory_types else None,
        scope=MemoryScope(request.scopes[0]) if request.scopes else None,
        tags=request.tags,
        min_confidence=request.min_confidence if request.min_confidence is not None else 0.0,
        min_importance=request.min_importance if request.min_importance is not None else 0.0,
        organization_id=str(ctx.organization_id),
        limit=request.limit,
        strategy=SearchStrategy.STRUCTURED,
    )

    try:
        result: MemorySearchResult = await memory_manager.search_memory(query)
        return MemorySearchResponse(
            results=[_record_to_response(r) for r in result.records],
            total=result.total,
            query=request.query,
        )
    except Exception as e:
        logger.error(f"Memory search failed: {str(e)}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Search failed") from e
