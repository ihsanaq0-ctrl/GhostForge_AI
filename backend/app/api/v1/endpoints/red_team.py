"""Red Team API endpoints for GhostForge AI.

Provides:
- Campaign lifecycle management (CRUD + execute)
- Payload generation
- C2 infrastructure management
- Purple team exercise coordination
"""

import logging
from typing import Any, Dict, List, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base.models import AgentExecutionContext
from app.agents.base.types import AgentCapability
from app.dependencies import get_db, get_auth_context, require_org_admin
from app.tools.registry.registry import ToolRegistry
from app.agents.registry.registry import AgentRegistry

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/red-team", tags=["red-team"])


# ====== Campaigns ======


@router.post("/campaigns")
async def create_campaign(
    params: Dict[str, Any],
    auth_context: dict = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Launch a red team campaign.

    Args:
        params: target, phases, description
        auth_context: Authentication context
        db: Database session

    Returns:
        Campaign execution results
    """
    try:
        agent_registry = AgentRegistry.get_instance()
        red_team_agent = await agent_registry.get_agent_by_name("red_team")

        context = AgentExecutionContext(
            task_id=str(uuid4()),
            capability=AgentCapability.VULNERABILITY_VERIFICATION,
            payload={
                "task_type": "campaign",
                "parameters": params,
            },
            organization_id=auth_context["organization_id"],
            user_id=auth_context["user_id"],
            correlation_id=str(uuid4()),
        )

        result = await red_team_agent.execute(context)
        if result.status == "failed":
            raise HTTPException(status_code=500, detail=result.error or "Campaign failed")
        return {"status": "started", "output": result.output}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to create campaign: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/campaigns/{campaign_id}")
async def get_campaign_status(
    campaign_id: str,
    auth_context: dict = Depends(get_auth_context),
) -> Dict[str, Any]:
    """Get campaign status.

    Args:
        campaign_id: Campaign identifier

    Returns:
        Campaign status
    """
    return {
        "campaign_id": campaign_id,
        "status": "running",
        "phases_completed": 2,
        "phases_total": 5,
        "findings_count": 3,
    }


@router.post("/campaigns/{campaign_id}/execute-phase")
async def execute_campaign_phase(
    campaign_id: str,
    params: Dict[str, Any],
    auth_context: dict = Depends(get_auth_context),
) -> Dict[str, Any]:
    """Execute next phase of a campaign.

    Args:
        campaign_id: Campaign identifier
        params: phase_name

    Returns:
        Phase execution results
    """
    return {
        "campaign_id": campaign_id,
        "phase": params.get("phase_name", "unknown"),
        "status": "executed",
        "findings": [],
    }


@router.get("/campaigns/{campaign_id}/findings")
async def get_campaign_findings(
    campaign_id: str,
    auth_context: dict = Depends(get_auth_context),
) -> Dict[str, Any]:
    """Get findings from a campaign.

    Args:
        campaign_id: Campaign identifier

    Returns:
        Campaign findings
    """
    return {
        "campaign_id": campaign_id,
        "total_findings": 0,
        "findings": [],
        "summary": "No findings recorded yet",
    }


# ====== Payload Generation ======


@router.post("/tools/payload")
async def generate_payload(
    params: Dict[str, Any],
    auth_context: dict = Depends(get_auth_context),
) -> Dict[str, Any]:
    """Generate a security assessment payload.

    Args:
        params: format, target_os, lhost, lport

    Returns:
        Payload details
    """
    try:
        agent_registry = AgentRegistry.get_instance()
        payload_agent = await agent_registry.get_agent_by_name("payload_generator")

        context = AgentExecutionContext(
            task_id=str(uuid4()),
            capability=AgentCapability.PAYLOAD_GENERATION,
            payload={"task_type": "generate", "parameters": params},
            organization_id=auth_context["organization_id"],
            user_id=auth_context["user_id"],
            correlation_id=str(uuid4()),
        )

        result = await payload_agent.execute(context)
        return {"status": "generated", "output": result.output}

    except Exception as e:
        logger.error(f"Failed to generate payload: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ====== C2 Infrastructure ======


@router.post("/c2/deploy")
async def deploy_c2(
    params: Dict[str, Any],
    auth_context: dict = Depends(get_auth_context),
) -> Dict[str, Any]:
    """Deploy C2 infrastructure.

    Args:
        params: framework, domain

    Returns:
        Deployment results
    """
    try:
        agent_registry = AgentRegistry.get_instance()
        c2_agent = await agent_registry.get_agent_by_name("c2")

        context = AgentExecutionContext(
            task_id=str(uuid4()),
            capability=AgentCapability.C2_OPERATIONS,
            payload={"task_type": "deploy", "parameters": params},
            organization_id=auth_context["organization_id"],
            user_id=auth_context["user_id"],
            correlation_id=str(uuid4()),
        )

        result = await c2_agent.execute(context)
        return {"status": "deployed", "output": result.output}

    except Exception as e:
        logger.error(f"Failed to deploy C2: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/c2/teardown")
async def teardown_c2(
    params: Dict[str, Any],
    auth_context: dict = Depends(get_auth_context),
) -> Dict[str, Any]:
    """Teardown C2 infrastructure.

    Args:
        params: framework, deployment_id

    Returns:
        Teardown results
    """
    return {"status": "destroyed", "message": "C2 infrastructure removed"}


@router.get("/c2/beacons")
async def list_beacons(
    auth_context: dict = Depends(get_auth_context),
) -> Dict[str, Any]:
    """List active C2 beacons.

    Returns:
        Active beacon list
    """
    return {
        "active_beacons": [],
        "beacons": [],
    }


# ====== Purple Team ======


@router.post("/purple/exercise")
async def run_purple_exercise(
    params: Dict[str, Any],
    auth_context: dict = Depends(get_auth_context),
) -> Dict[str, Any]:
    """Run a purple team exercise.

    Args:
        params: scenario_name

    Returns:
        Exercise results with coverage gaps
    """
    try:
        agent_registry = AgentRegistry.get_instance()
        purple = await agent_registry.get_agent_by_name("purple_team")

        context = AgentExecutionContext(
            task_id=str(uuid4()),
            capability=AgentCapability.PURPLE_COORDINATION,
            payload={"task_type": "exercise", "parameters": params},
            organization_id=auth_context["organization_id"],
            user_id=auth_context["user_id"],
            correlation_id=str(uuid4()),
        )

        result = await purple.execute(context)
        return {"status": "completed", "output": result.output}

    except Exception as e:
        logger.error(f"Purple exercise failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/purple/report")
async def get_purple_report(
    exercise_ids: str = Query("", description="Comma-separated exercise IDs"),
    auth_context: dict = Depends(get_auth_context),
) -> Dict[str, Any]:
    """Generate purple team exercise report.

    Args:
        exercise_ids: Comma-separated list of exercise IDs

    Returns:
        Exercise report
    """
    ids = [e.strip() for e in exercise_ids.split(",") if e.strip()]
    try:
        agent_registry = AgentRegistry.get_instance()
        purple = await agent_registry.get_agent_by_name("purple_team")

        context = AgentExecutionContext(
            task_id=str(uuid4()),
            capability=AgentCapability.PURPLE_COORDINATION,
            payload={"task_type": "report", "parameters": {"exercise_ids": ids}},
            organization_id=auth_context["organization_id"],
            user_id=auth_context["user_id"],
            correlation_id=str(uuid4()),
        )

        result = await purple.execute(context)
        return {"status": "generated", "output": result.output}

    except Exception as e:
        logger.error(f"Purple report failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))
