"""Agent and collaboration API endpoints.

Provides REST API for:
- Listing registered agents
- Direct agent execution
- Multi-agent collaboration (chain, fan-out, consensus)
- Collaboration status tracking
"""

import logging
import time
from typing import Any, Dict
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from fastapi import status as http_status
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base.types import AgentCapability, ExecutionStatus

from app.core.config import settings
from app.core.rbac import RBACManager
from app.schemas.agent import (
    AgentExecuteRequest,
    AgentExecuteResponse,
    AgentInfo,
    AgentListResponse,
    AgentResultResponse,
    CollaborateRequest,
    CollaborateResponse,
    CollaborationStatusResponse,
)
from app.dependencies import get_auth_context, get_db, require_permission
from app.dependencies.auth import AuthContext
from app.agents.collaboration import CollaborationPipeline, CollaborativeTask, CollaborationStrategy

_OFFENSIVE_AGENT_NAMES = frozenset({
    "red_team", "recon", "c2", "c2-agent",
    "payload_generator", "phishing_sim", "purple_team",
})

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/agents", tags=["agents"])

# Collaboration pipeline singleton
_collaboration_pipeline = CollaborationPipeline()


async def _get_all_registered_agents() -> Dict[str, Any]:
    """Get all agents from the AgentRegistry.

    Returns:
        Dict of {name: agent_instance}
    """
    from app.agents.registry.registry import AgentRegistry

    registry = AgentRegistry.get_instance()
    agent_list = await registry.list_agents()
    agents = {}
    for meta in agent_list:
        try:
            agent = await registry.get_agent(meta.agent_id)
            agents[meta.name] = agent
        except Exception:
            pass
    return agents


@router.get("", response_model=AgentListResponse)
async def list_agents(
    ctx: AuthContext = Depends(require_permission("agents:view")),
) -> AgentListResponse:
    """List all registered agents with their status.

    Returns:
        AgentListResponse with all agents
    """
    from app.agents.registry.registry import AgentRegistry

    registry = AgentRegistry.get_instance()
    agent_list = await registry.list_agents()

    agents = []
    for meta in agent_list:
        try:
            agent = await registry.get_agent(meta.agent_id)
            health = await agent.health_check()
        except Exception:
            health = None

        agents.append(
            AgentInfo(
                name=meta.name,
                agent_type=meta.agent_type.value if hasattr(meta.agent_type, "value") else str(meta.agent_type),
                version=meta.version,
                capabilities=[c.value if hasattr(c, "value") else str(c) for c in meta.capabilities],
                enabled=meta.enabled,
                healthy=health.healthy if health else False,
                status=meta.enabled and "idle" or "disabled",
                tags=meta.tags,
            )
        )

    return AgentListResponse(agents=agents, total=len(agents))


@router.get("/{name}", response_model=AgentInfo)
async def get_agent(
    name: str,
    ctx: AuthContext = Depends(require_permission("agents:view")),
) -> AgentInfo:
    """Get details for a specific agent.

    Args:
        name: Agent name (e.g. 'soc', 'dfir')

    Returns:
        AgentInfo with health status
    """
    agents = await _get_all_registered_agents()
    agent = agents.get(name)
    if not agent:
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail=f"Agent '{name}' not found",
        )

    health = await agent.health_check()

    return AgentInfo(
        name=agent.metadata.name,
        agent_type=agent.metadata.agent_type.value if hasattr(agent.metadata.agent_type, "value") else str(agent.metadata.agent_type),
        version=agent.metadata.version,
        capabilities=[c.value if hasattr(c, "value") else str(c) for c in agent.metadata.capabilities],
        enabled=agent.metadata.enabled,
        healthy=health.healthy if health else False,
        status=agent.runtime.status.value if hasattr(agent.runtime.status, "value") else str(agent.runtime.status),
        tags=agent.metadata.tags,
    )


@router.post("/{name}/execute", response_model=AgentExecuteResponse)
async def execute_agent(
    name: str,
    request: AgentExecuteRequest,
    ctx: AuthContext = Depends(require_permission("agents:execute")),
    db: AsyncSession = Depends(get_db),
) -> AgentExecuteResponse:
    """Directly execute a specific agent."""
    from app.agents.base.models import AgentExecutionContext

    agents = await _get_all_registered_agents()
    agent = agents.get(name)
    if not agent:
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail=f"Agent '{name}' not found",
        )

    agent_type_val = agent.metadata.agent_type.value if hasattr(agent.metadata.agent_type, "value") else str(agent.metadata.agent_type)
    if name in _OFFENSIVE_AGENT_NAMES or agent_type_val == "red_team":
        if not settings.UNSAFE_FEATURES_ENABLED:
            raise HTTPException(
                status_code=http_status.HTTP_501_NOT_IMPLEMENTED,
                detail="Red-team agents are disabled until UNSAFE_FEATURES_ENABLED is true.",
            )
        if not ctx.is_superuser:
            allowed = await RBACManager.check_permission(db, ctx.user_id, ctx.organization_id, "attacks:execute")
            if not allowed:
                raise HTTPException(
                    status_code=http_status.HTTP_403_FORBIDDEN,
                    detail="Permission denied: attacks:execute",
                )

    agent_caps = agent.metadata.capabilities if agent.metadata.capabilities else []
    context = AgentExecutionContext(
        task_id=str(uuid4()),
        capability=agent_caps[0] if agent_caps else AgentCapability.ORCHESTRATION,
        organization_id=ctx.organization_id,
        user_id=ctx.user_id,
        correlation_id=str(uuid4()),
        payload={
            "task_type": request.task_type,
            "description": request.description,
            "parameters": request.parameters,
        },
    )

    start = time.monotonic()
    result = await agent.execute(context)
    elapsed = (time.monotonic() - start) * 1000

    output = result.output or {}

    return AgentExecuteResponse(
        success=result.status == ExecutionStatus.SUCCESS,
        agent_name=name,
        agent_type=agent.metadata.agent_type.value if hasattr(agent.metadata.agent_type, "value") else str(agent.metadata.agent_type),
        output=output,
        summary=output.get("summary", ""),
        confidence=output.get("confidence", 0.0),
        error=result.error,
        execution_time_ms=elapsed,
    )


@router.post("/collaborate", response_model=CollaborateResponse)
async def collaborate(
    request: CollaborateRequest,
    ctx: AuthContext = Depends(require_permission("agents:execute")),
    db: AsyncSession = Depends(get_db),
) -> CollaborateResponse:
    """Run a multi-agent collaboration task.

    Agents work together using the specified strategy:
    - chain: Sequential (SOC -> DFIR -> Threat Hunter)
    - fan_out: Parallel execution, results merged
    - consensus: Parallel with weighted voting

    Args:
        request: Collaboration request with strategy, agents, parameters

    Returns:
        CollaborateResponse with results from all agents
    """
    agents = await _get_all_registered_agents()

    # Validate strategy
    try:
        strategy = CollaborationStrategy(request.strategy)
    except ValueError:
        raise HTTPException(
            status_code=http_status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid strategy '{request.strategy}'. Use 'chain', 'fan_out', or 'consensus'.",
        )

    # Validate agent names & enforce offensive gate + permission if red-team agents requested
    for agent_name in request.agent_names:
        if agent_name not in agents:
            raise HTTPException(
                status_code=http_status.HTTP_404_NOT_FOUND,
                detail=f"Agent '{agent_name}' not found. Available: {list(agents.keys())}",
            )
        target_agent = agents[agent_name]
        atype = target_agent.metadata.agent_type.value if hasattr(target_agent.metadata.agent_type, "value") else str(target_agent.metadata.agent_type)
        if agent_name in _OFFENSIVE_AGENT_NAMES or atype == "red_team":
            if not settings.UNSAFE_FEATURES_ENABLED:
                raise HTTPException(
                    status_code=http_status.HTTP_501_NOT_IMPLEMENTED,
                    detail="Red-team agents are disabled until UNSAFE_FEATURES_ENABLED is true.",
                )
            if not ctx.is_superuser:
                allowed = await RBACManager.check_permission(db, ctx.user_id, ctx.organization_id, "attacks:execute")
                if not allowed:
                    raise HTTPException(
                        status_code=http_status.HTTP_403_FORBIDDEN,
                        detail="Permission denied: attacks:execute",
                    )

    task = CollaborativeTask(
        strategy=strategy,
        task_type=request.task_type,
        description=request.description,
        agent_names=request.agent_names,
        organization_id=ctx.organization_id,
        user_id=ctx.user_id,
        parameters=request.parameters,
    )

    result = await _collaboration_pipeline.run(task, agents)

    return CollaborateResponse(
        collaboration_id=str(result.collaboration_id),
        strategy=result.strategy.value if hasattr(result.strategy, "value") else str(result.strategy),
        status=result.status,
        results=[
            AgentResultResponse(
                agent_name=r.agent_name,
                agent_type=r.agent_type,
                success=r.success,
                summary=r.summary,
                confidence=r.confidence,
                error=r.error,
                execution_time_ms=r.execution_time_ms,
            )
            for r in result.results
        ],
        handoff=result.handoff.model_dump() if result.handoff and hasattr(result.handoff, "model_dump") else (result.handoff.model_dump() if result.handoff else None),
        summary=result.handoff.summary if result.handoff else "Collaboration completed",
        created_at=result.created_at,
        completed_at=result.completed_at,
    )


@router.get("/collaborate/{collaboration_id}", response_model=CollaborationStatusResponse)
async def collaboration_status(
    collaboration_id: str,
    ctx: AuthContext = Depends(require_permission("agents:view")),
) -> CollaborationStatusResponse:
    """Get the status of a collaboration task."""
    try:
        cid = UUID(collaboration_id)
    except ValueError:
        raise HTTPException(
            status_code=http_status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid collaboration ID format: {collaboration_id}",
        )

    task = await _collaboration_pipeline.get_task(cid)
    if not task or (task.organization_id != ctx.organization_id and not ctx.is_superuser):
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail=f"Collaboration '{collaboration_id}' not found",
        )

    return CollaborationStatusResponse(
        collaboration_id=str(task.collaboration_id),
        strategy=task.strategy.value if hasattr(task.strategy, "value") else str(task.strategy),
        status=task.status,
        results_count=len(task.results),
        total_agents=len(task.agent_names),
        created_at=task.created_at,
        completed_at=task.completed_at,
    )
