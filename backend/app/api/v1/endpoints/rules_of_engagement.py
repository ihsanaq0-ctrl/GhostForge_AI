"""API endpoints for managing Rules of Engagement (approved targets).

Admin-only creation and deactivation. All org members can list and check
coverage. Every mutation writes an AuditLog entry.
"""

import logging
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_auth_context, get_db
from app.dependencies.auth import AuthContext, require_path_org_access, require_path_org_admin
from app.models.auditlog import AuditLog
from app.repositories.rules_of_engagement import RuleOfEngagementRepository
from app.schemas.rules_of_engagement import (
    RoECheckRequest,
    RoECheckResponse,
    RuleOfEngagementCreate,
    RuleOfEngagementResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/organizations/{org_id}/rules-of-engagement",
    tags=["rules-of-engagement"],
)


@router.post("", response_model=RuleOfEngagementResponse, status_code=status.HTTP_201_CREATED)
async def create_rule(
    org_id: int,
    rule_data: RuleOfEngagementCreate,
    _admin_org_id: int = Depends(require_path_org_admin),
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> RuleOfEngagementResponse:
    """Create a new approved target rule.

    Verifies the caller is an admin of the organization.
    """
    if ctx.organization_id != org_id and not ctx.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Organization ID mismatch",
        )

    # Validate action classes
    from app.core.policy import ActionClass
    valid_classes = {e.value for e in ActionClass}
    invalid = [ac for ac in rule_data.action_classes if ac not in valid_classes]
    if invalid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid action classes: {invalid}. Valid: {sorted(valid_classes)}",
        )

    repo = RuleOfEngagementRepository(db)
    rule = await repo.create_rule({
        "organization_id": org_id,
        "target": rule_data.target,
        "target_type": rule_data.target_type,
        "action_classes": rule_data.action_classes,
        "valid_from": rule_data.valid_from,
        "valid_until": rule_data.valid_until,
        "description": rule_data.description,
        "created_by": ctx.user_id,
        "is_active": True,
    })

    # Write audit event
    audit = AuditLog(
        user_id=ctx.user_id,
        organization_id=org_id,
        action="roe.create",
        resource_type="rule_of_engagement",
        resource_id=rule.id,
        new_value=f"target={rule_data.target}, type={rule_data.target_type}, actions={rule_data.action_classes}",
        status="success",
    )
    db.add(audit)
    await db.commit()

    logger.info(
        f"Rule of Engagement created: org={org_id}, target={rule_data.target}",
        extra={"org_id": org_id, "target": rule_data.target, "rule_id": rule.id},
    )

    return RuleOfEngagementResponse.model_validate(rule)


@router.get("", response_model=List[RuleOfEngagementResponse])
async def list_rules(
    org_id: int,
    ctx: AuthContext = Depends(require_path_org_access),
    db: AsyncSession = Depends(get_db),
) -> List[RuleOfEngagementResponse]:
    """List active Rules of Engagement for an organization."""
    repo = RuleOfEngagementRepository(db)
    rules = await repo.list_active_rules(org_id)

    return [RuleOfEngagementResponse.model_validate(r) for r in rules]


@router.patch("/{rule_id}/deactivate", response_model=RuleOfEngagementResponse)
async def deactivate_rule(
    org_id: int,
    rule_id: int,
    _admin_org_id: int = Depends(require_path_org_admin),
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> RuleOfEngagementResponse:
    """Deactivate a Rule of Engagement (organization admin required)."""
    if ctx.organization_id != org_id and not ctx.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Organization ID mismatch",
        )

    repo = RuleOfEngagementRepository(db)
    rule = await repo.deactivate_rule(rule_id, org_id)

    if not rule:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rule not found",
        )

    # Write audit event
    audit = AuditLog(
        user_id=ctx.user_id,
        organization_id=org_id,
        action="roe.deactivate",
        resource_type="rule_of_engagement",
        resource_id=rule_id,
        status="success",
    )
    db.add(audit)
    await db.commit()

    return RuleOfEngagementResponse.model_validate(rule)


@router.post("/check", response_model=RoECheckResponse)
async def check_roe_coverage(
    org_id: int,
    check: RoECheckRequest,
    ctx: AuthContext = Depends(require_path_org_access),
    db: AsyncSession = Depends(get_db),
) -> RoECheckResponse:
    """Check whether an active RoE covers a target + action class."""
    repo = RuleOfEngagementRepository(db)
    roe = await repo.find_matching_roe(
        organization_id=org_id,
        target=check.target,
        target_type=check.target_type,
        action_class=check.action_class,
    )

    if roe:
        return RoECheckResponse(
            covered=True,
            roe_id=roe.id,
            message=f"Target covered by RoE #{roe.id}",
        )
    else:
        return RoECheckResponse(
            covered=False,
            message=f"No active RoE covers {check.target} ({check.target_type}) for action class '{check.action_class}'",
        )
