"""Red Team API endpoints for GhostForge AI.

Provides:
- Campaign lifecycle management (CRUD + execute)
- Payload generation
- C2 infrastructure management
- Purple team exercise coordination

SECURITY: All endpoints are gated behind UNSAFE_FEATURES_ENABLED.
Until Phase 2 (RoE, approvals, durable state) is complete, these
return HTTP 501 Not Implemented.

Phase 2 additions:
- Every action-executing endpoint validates RoE coverage + approval
- Campaign/Deployment state is durable (PostgreSQL)
- No fabricated operational data
"""

import logging
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.policy import (
    ActionClass,
    compute_scope_hash,
    get_risk_level,
    requires_approval,
)
from app.dependencies import get_db, require_permission
from app.dependencies.auth import AuthContext
from app.models.auditlog import AuditLog
from app.models.campaign import Campaign, CampaignState
from app.models.deployment import Deployment, DeploymentState
from app.repositories.rules_of_engagement import RuleOfEngagementRepository
from app.schemas.red_team import (
    C2ConfigCreate,
    CampaignCreate,
    PayloadGenerate,
    PurpleTeamExerciseCreate,
)
from app.services.approval import ApprovalService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/red-team", tags=["red-team"])


# ── Feature gate ──────────────────────────────────────────────────────


def require_unsafe_features_enabled() -> None:
    """Dependency that blocks all red-team endpoints when UNSAFE_FEATURES_ENABLED is False.

    Returns HTTP 501 with a clear message about why the endpoint is unavailable
    and what needs to happen before it can be enabled.
    """
    if not settings.UNSAFE_FEATURES_ENABLED:
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail={
                "message": (
                    "Red-team operations are disabled by default (UNSAFE_FEATURES_ENABLED=false). "
                    "Set UNSAFE_FEATURES_ENABLED=true in local/dev backend config and configure "
                    "Rules of Engagement to enable."
                ),
                "status": "unavailable",
            },
        )


# ── Helpers ───────────────────────────────────────────────────────────


async def _validate_roe_and_approval(
    db: AsyncSession,
    ctx: AuthContext,
    target: str,
    target_type: str,
    action_class: ActionClass,
    approval_id: Optional[int] = None,
    tool_name: Optional[str] = None,
    tool_action: Optional[str] = None,
) -> tuple:
    """Validate RoE coverage and approval for a high-risk action.

    Returns:
        (roe, approval) on success

    Raises:
        HTTPException on validation failure
    """
    # 1. Check RoE coverage
    roe_repo = RuleOfEngagementRepository(db)
    roe = await roe_repo.find_matching_roe(
        organization_id=ctx.organization_id,
        target=target,
        target_type=target_type,
        action_class=action_class.value,
    )

    if not roe:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "message": f"No active Rule of Engagement covers target '{target}' "
                           f"({target_type}) for action class '{action_class.value}'",
                "status": "roe_missing",
            },
        )

    # 2. Check approval if required
    approval = None
    if requires_approval(action_class):
        if not approval_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": f"Action class '{action_class.value}' (risk: {get_risk_level(action_class).value}) "
                               f"requires human approval. Submit an approval request first.",
                    "status": "approval_required",
                },
            )

        scope_hash = compute_scope_hash(
            organization_id=ctx.organization_id,
            target=target,
            target_type=target_type,
            action_class=action_class.value,
            tool_name=tool_name,
            tool_action=tool_action,
        )

        service = ApprovalService(db)
        approval, error = await service.validate_approval_for_execution(
            approval_id=approval_id,
            scope_hash=scope_hash,
            organization_id=ctx.organization_id,
        )

        if error:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"message": error, "status": "approval_invalid"},
            )

    return roe, approval


# ====== Campaigns ======


@router.post("/campaigns")
async def create_campaign(
    params: CampaignCreate,
    _gate: None = Depends(require_unsafe_features_enabled),
    ctx: AuthContext = Depends(require_permission("attacks:execute")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Launch a red team campaign.

    Requires:
    - Active RoE covering the target + action classes
    - Approved approval request with matching scope hash (for HIGH/CRITICAL)
    - Creates a durable Campaign record

    Args:
        params: Campaign creation parameters (target, phases, description)
        ctx: Authentication context
        db: Database session

    Returns:
        Campaign record with durable state
    """
    target = params.model_dump().get("target", "unknown")
    target_type = params.model_dump().get("target_type", "ip")
    approval_id = params.model_dump().get("approval_id")

    roe, approval = await _validate_roe_and_approval(
        db=db,
        ctx=ctx,
        target=target,
        target_type=target_type,
        action_class=ActionClass.EXPLOIT,
        approval_id=approval_id,
        tool_name="red_team",
        tool_action="campaign",
    )

    # Create durable campaign record
    campaign = Campaign(
        organization_id=ctx.organization_id,
        name=params.model_dump().get("name", f"Campaign-{uuid4().hex[:8]}"),
        description=params.model_dump().get("description", ""),
        state=CampaignState.APPROVED.value if approval else CampaignState.DRAFT.value,
        created_by=ctx.user_id,
        approval_id=approval.id if approval else None,
        roe_id=roe.id,
        target=target,
        target_type=target_type,
        action_classes=params.model_dump().get("phases", []),
    )
    db.add(campaign)

    # Write audit event
    audit = AuditLog(
        user_id=ctx.user_id,
        organization_id=ctx.organization_id,
        action="campaign.create",
        resource_type="campaign",
        new_value=f"target={target}, roe_id={roe.id}, approval_id={approval.id if approval else None}",
        status="success",
    )
    db.add(audit)
    await db.commit()
    await db.refresh(campaign)

    return {
        "status": "created",
        "campaign_id": campaign.id,
        "state": campaign.state,
        "target": campaign.target,
        "roe_id": roe.id,
        "approval_id": approval.id if approval else None,
    }


@router.get("/campaigns")
async def list_campaigns(
    _gate: None = Depends(require_unsafe_features_enabled),
    ctx: AuthContext = Depends(require_permission("simulations:create")),
    db: AsyncSession = Depends(get_db),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> Dict[str, Any]:
    """List red team campaigns scoped to the caller's organization."""
    from sqlalchemy import desc, func, select

    base_filter = [
        Campaign.organization_id == ctx.organization_id,
        Campaign.deleted_at.is_(None),
    ]
    total = (
        await db.execute(select(func.count(Campaign.id)).where(*base_filter))
    ).scalar() or 0
    result = await db.execute(
        select(Campaign)
        .where(*base_filter)
        .order_by(desc(Campaign.created_at))
        .offset(offset)
        .limit(limit)
    )
    campaigns = list(result.scalars().all())
    return {
        "campaigns": [
            {
                "id": c.id,
                "campaign_id": c.id,
                "name": c.name,
                "status": c.state,
                "state": c.state,
                "target": c.target,
                "target_type": c.target_type,
                "phases": c.action_classes or [],
                "action_classes": c.action_classes or [],
                "created_at": c.created_at.isoformat() if c.created_at else None,
            }
            for c in campaigns
        ],
        "total": total,
    }


@router.get("/campaigns/{campaign_id}")
async def get_campaign_status(
    campaign_id: int,
    _gate: None = Depends(require_unsafe_features_enabled),
    ctx: AuthContext = Depends(require_permission("simulations:create")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Get campaign status from durable state.

    Args:
        campaign_id: Campaign identifier

    Returns:
        Campaign status from the database — never fabricated.
    """
    from sqlalchemy import select

    stmt = select(Campaign).where(
        Campaign.id == campaign_id,
        Campaign.organization_id == ctx.organization_id,
        Campaign.deleted_at.is_(None),
    )
    result = await db.execute(stmt)
    campaign = result.scalars().first()

    if not campaign:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Campaign not found",
        )

    phases_list = campaign.action_classes or []
    phase_status = (
        "completed"
        if campaign.state == CampaignState.COMPLETED.value
        else ("running" if campaign.state == CampaignState.RUNNING.value else "pending")
    )
    findings_list = (
        campaign.result_summary.get("findings", [])
        if isinstance(campaign.result_summary, dict)
        else []
    )

    return {
        "campaign_id": campaign.id,
        "name": campaign.name,
        "state": campaign.state,
        "status": campaign.state,
        "target": campaign.target,
        "target_type": campaign.target_type,
        "action_classes": phases_list,
        "phases": [{"name": p, "status": phase_status, "steps": 1} for p in phases_list],
        "phases_total": len(phases_list),
        "phases_completed": len(phases_list)
        if campaign.state == CampaignState.COMPLETED.value
        else 0,
        "findings_count": len(findings_list) if isinstance(findings_list, list) else 0,
        "roe_id": campaign.roe_id,
        "approval_id": campaign.approval_id,
        "created_by": campaign.created_by,
        "started_at": campaign.started_at.isoformat() if campaign.started_at else None,
        "completed_at": campaign.completed_at.isoformat() if campaign.completed_at else None,
        "result_summary": campaign.result_summary,
    }


@router.post("/campaigns/{campaign_id}/execute-phase")
async def execute_campaign_phase(
    campaign_id: int,
    params: Dict[str, Any],
    _gate: None = Depends(require_unsafe_features_enabled),
    ctx: AuthContext = Depends(require_permission("attacks:execute")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Execute next phase of a campaign.

    Requires the campaign to be in APPROVED or RUNNING state.
    Transitions to RUNNING on first phase execution.
    """
    from sqlalchemy import select

    stmt = select(Campaign).where(
        Campaign.id == campaign_id,
        Campaign.organization_id == ctx.organization_id,
        Campaign.deleted_at.is_(None),
    )
    result = await db.execute(stmt)
    campaign = result.scalars().first()

    if not campaign:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Campaign not found",
        )

    if campaign.state not in (CampaignState.APPROVED.value, CampaignState.RUNNING.value):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Campaign is in state '{campaign.state}' — must be 'approved' or 'running'",
        )

    # Transition to running
    if campaign.state == CampaignState.APPROVED.value:
        campaign.state = CampaignState.RUNNING.value
        campaign.started_at = datetime.now(timezone.utc)

    db.add(campaign)

    audit = AuditLog(
        user_id=ctx.user_id,
        organization_id=ctx.organization_id,
        action="campaign.execute_phase",
        resource_type="campaign",
        resource_id=campaign_id,
        new_value=f"phase={params.get('phase_name', 'unknown')}",
        status="success",
    )
    db.add(audit)
    await db.commit()

    return {
        "campaign_id": campaign_id,
        "state": campaign.state,
        "phase_requested": params.get("phase_name", "unknown"),
        "message": "Phase execution recorded. Actual execution deferred to executor workers (Phase 3/4).",
    }


@router.get("/campaigns/{campaign_id}/findings")
async def get_campaign_findings(
    campaign_id: int,
    _gate: None = Depends(require_unsafe_features_enabled),
    ctx: AuthContext = Depends(require_permission("reports:view")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Get findings from a campaign — from durable state only."""
    from sqlalchemy import select

    stmt = select(Campaign).where(
        Campaign.id == campaign_id,
        Campaign.organization_id == ctx.organization_id,
        Campaign.deleted_at.is_(None),
    )
    result = await db.execute(stmt)
    campaign = result.scalars().first()

    if not campaign:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Campaign not found",
        )

    findings = (
        campaign.result_summary.get("findings", [])
        if isinstance(campaign.result_summary, dict)
        else []
    )
    return {
        "campaign_id": campaign_id,
        "state": campaign.state,
        "findings": findings if isinstance(findings, list) else [],
        "result_summary": campaign.result_summary or {},
        "message": "Findings are populated by executor workers upon completion."
            if not campaign.result_summary
            else "Findings from completed campaign.",
    }


# ====== Payload Generation ======


@router.post("/tools/payload")
async def generate_payload(
    params: PayloadGenerate,
    _gate: None = Depends(require_unsafe_features_enabled),
    ctx: AuthContext = Depends(require_permission("attacks:execute")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Generate a security assessment payload.

    Requires RoE coverage + approval for the PAYLOAD action class.
    """
    target = params.model_dump().get("target", "unknown")
    target_type = params.model_dump().get("target_type", "ip")
    approval_id = params.model_dump().get("approval_id")

    roe, approval = await _validate_roe_and_approval(
        db=db,
        ctx=ctx,
        target=target,
        target_type=target_type,
        action_class=ActionClass.PAYLOAD,
        approval_id=approval_id,
        tool_name="payload_generator",
        tool_action="generate",
    )

    # Write audit event
    audit = AuditLog(
        user_id=ctx.user_id,
        organization_id=ctx.organization_id,
        action="payload.generate.request",
        resource_type="payload",
        new_value=f"target={target}, roe_id={roe.id}",
        status="success",
    )
    db.add(audit)
    await db.commit()

    return {
        "status": "submitted",
        "message": "Payload generation request recorded. Actual generation deferred to executor workers (Phase 3/4).",
        "roe_id": roe.id,
        "approval_id": approval.id if approval else None,
    }


# ====== C2 Infrastructure ======


@router.post("/c2/deploy")
async def deploy_c2(
    params: C2ConfigCreate,
    _gate: None = Depends(require_unsafe_features_enabled),
    ctx: AuthContext = Depends(require_permission("attacks:execute")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Deploy C2 infrastructure.

    Requires RoE coverage + approval for the C2 action class.
    Creates a durable Deployment record.
    """
    target = params.model_dump().get("host", "unknown")
    approval_id = params.model_dump().get("approval_id")

    roe, approval = await _validate_roe_and_approval(
        db=db,
        ctx=ctx,
        target=target,
        target_type="ip",
        action_class=ActionClass.C2,
        approval_id=approval_id,
        tool_name="c2",
        tool_action="deploy",
    )

    # Create durable deployment record
    deployment = Deployment(
        organization_id=ctx.organization_id,
        deployment_type="c2_listener",
        state=DeploymentState.PENDING.value,
        created_by=ctx.user_id,
        approval_id=approval.id if approval else None,
        config={
            "listener_type": params.model_dump().get("listener_type", "unknown"),
            "port": params.model_dump().get("port"),
        },
        target=target,
    )
    db.add(deployment)

    audit = AuditLog(
        user_id=ctx.user_id,
        organization_id=ctx.organization_id,
        action="c2.deploy.request",
        resource_type="deployment",
        new_value=f"target={target}, roe_id={roe.id}",
        status="success",
    )
    db.add(audit)
    await db.commit()
    await db.refresh(deployment)

    return {
        "status": "submitted",
        "deployment_id": deployment.id,
        "state": deployment.state,
        "roe_id": roe.id,
        "approval_id": approval.id if approval else None,
    }


@router.post("/c2/teardown")
async def teardown_c2(
    params: Dict[str, Any],
    _gate: None = Depends(require_unsafe_features_enabled),
    ctx: AuthContext = Depends(require_permission("attacks:execute")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Teardown C2 infrastructure.

    Looks up the deployment from durable state and transitions it.
    """
    from sqlalchemy import select

    deployment_id = params.get("deployment_id")
    if not deployment_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="deployment_id is required",
        )

    stmt = select(Deployment).where(
        Deployment.id == deployment_id,
        Deployment.organization_id == ctx.organization_id,
        Deployment.deleted_at.is_(None),
    )
    result = await db.execute(stmt)
    deployment = result.scalars().first()

    if not deployment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Deployment not found",
        )

    if deployment.state not in (DeploymentState.ACTIVE.value, DeploymentState.DEPLOYING.value):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Deployment is in state '{deployment.state}' — cannot teardown",
        )

    deployment.state = DeploymentState.TEARING_DOWN.value
    db.add(deployment)

    audit = AuditLog(
        user_id=ctx.user_id,
        organization_id=ctx.organization_id,
        action="c2.teardown.request",
        resource_type="deployment",
        resource_id=deployment_id,
        status="success",
    )
    db.add(audit)
    await db.commit()

    return {
        "status": "teardown_requested",
        "deployment_id": deployment_id,
        "state": deployment.state,
    }


@router.get("/c2/beacons")
async def list_beacons(
    _gate: None = Depends(require_unsafe_features_enabled),
    ctx: AuthContext = Depends(require_permission("simulations:create")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """List active C2 deployments (beacons) from durable state."""
    from sqlalchemy import select

    stmt = select(Deployment).where(
        Deployment.organization_id == ctx.organization_id,
        Deployment.deployment_type == "c2_listener",
        Deployment.deleted_at.is_(None),
    )
    result = await db.execute(stmt)
    deployments = list(result.scalars().all())

    return {
        "beacons": [
            {
                "id": d.id,
                "deployment_id": d.id,
                "status": d.state,
                "state": d.state,
                "hostname": d.target,
                "target": d.target,
                "address": (
                    f"{d.config.get('listener_type', '')}:{d.config.get('port', '')}"
                    if isinstance(d.config, dict)
                    else ""
                ),
                "config": d.config,
                "started_at": d.started_at.isoformat() if d.started_at else None,
            }
            for d in deployments
        ],
        "total": len(deployments),
    }


# ====== Purple Team ======


@router.post("/purple/exercise")
async def run_purple_exercise(
    params: PurpleTeamExerciseCreate,
    _gate: None = Depends(require_unsafe_features_enabled),
    ctx: AuthContext = Depends(require_permission("attacks:execute")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Run a purple team exercise.

    Requires RoE coverage + approval.
    Creates a durable Campaign record of type 'purple_exercise'.
    """
    target = params.model_dump().get("target", "unknown")
    target_type = params.model_dump().get("target_type", "ip")
    approval_id = params.model_dump().get("approval_id")

    roe, approval = await _validate_roe_and_approval(
        db=db,
        ctx=ctx,
        target=target,
        target_type=target_type,
        action_class=ActionClass.EXPLOIT,
        approval_id=approval_id,
        tool_name="purple_team",
        tool_action="exercise",
    )

    campaign = Campaign(
        organization_id=ctx.organization_id,
        name=params.model_dump().get("name", f"Purple-{uuid4().hex[:8]}"),
        description=f"Purple team exercise: {params.model_dump().get('attack_scenario', '')}",
        state=CampaignState.APPROVED.value if approval else CampaignState.DRAFT.value,
        created_by=ctx.user_id,
        approval_id=approval.id if approval else None,
        roe_id=roe.id,
        target=target,
        target_type=target_type,
        action_classes=["exploit"],
    )
    db.add(campaign)

    audit = AuditLog(
        user_id=ctx.user_id,
        organization_id=ctx.organization_id,
        action="purple.exercise.create",
        resource_type="campaign",
        new_value=f"target={target}, roe_id={roe.id}",
        status="success",
    )
    db.add(audit)
    await db.commit()
    await db.refresh(campaign)

    return {
        "status": "created",
        "campaign_id": campaign.id,
        "state": campaign.state,
        "roe_id": roe.id,
        "approval_id": approval.id if approval else None,
    }


@router.get("/purple/report")
async def get_purple_report(
    exercise_ids: str = Query("", description="Comma-separated campaign IDs"),
    _gate: None = Depends(require_unsafe_features_enabled),
    ctx: AuthContext = Depends(require_permission("reports:view")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Generate purple team exercise report from durable campaign data."""
    from sqlalchemy import select

    ids = [int(e.strip()) for e in exercise_ids.split(",") if e.strip().isdigit()]

    if not ids:
        return {"exercises": [], "message": "No exercise IDs provided"}

    stmt = select(Campaign).where(
        Campaign.id.in_(ids),
        Campaign.organization_id == ctx.organization_id,
        Campaign.deleted_at.is_(None),
    )
    result = await db.execute(stmt)
    campaigns = list(result.scalars().all())

    return {
        "exercises": [
            {
                "campaign_id": c.id,
                "name": c.name,
                "state": c.state,
                "target": c.target,
                "result_summary": c.result_summary or {},
            }
            for c in campaigns
        ],
        "total": len(campaigns),
    }
