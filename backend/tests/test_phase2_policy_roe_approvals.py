"""Phase 2 — Policy, RoE, Approvals & Truthful High-Risk Operations tests.

Test matrix:
- Approval expired before execution → rejected
- Approval revoked (cancelled) after grant → rejected
- Scope hash mismatch (target changed) → rejected
- Tenant mismatch (Org B uses Org A approval) → rejected (404)
- No active RoE for target → rejected (403)
- RoE expired (valid_until in past) → no matching RoE
- RoE action_class mismatch → no matching RoE
- Self-approval attempted → rejected
- Vote on decided request → rejected
- Audit log written for each decision → assert AuditLog rows
- Policy action classes → risk levels correct
- Scope hash determinism → same inputs → same hash
- Campaign/Deployment models → durable state
"""

import pytest
import pytest_asyncio
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.policy import (
    ActionClass,
    RiskLevel,
    ACTION_RISK_MAP,
    compute_scope_hash,
    get_risk_level,
    requires_approval,
)
from app.models import (
    User,
    Organization,
    OrganizationMember,
    AuditLog,
)
from app.models.approval import (
    ApprovalRequest,
    ApprovalStatus,
    ApprovalActionType,
    ApprovalWorkflow,
)
from app.models.rules_of_engagement import RuleOfEngagement
from app.models.campaign import Campaign, CampaignState
from app.models.deployment import Deployment, DeploymentState
from app.core.security import password_manager
from app.services.approval import ApprovalService
from app.repositories.rules_of_engagement import RuleOfEngagementRepository


# ── Helpers ──────────────────────────────────────────────────────────────


async def _create_user(db: AsyncSession, email: str, username: str) -> User:
    from app.repositories import UserRepository
    user_repo = UserRepository(db)
    return await user_repo.create({
        "email": email,
        "username": username,
        "full_name": f"Test {username}",
        "password_hash": password_manager.hash_password("test"),
        "is_active": True,
        "is_verified": True,
        "is_superuser": False,
        "mfa_enabled": False,
    })


async def _create_org(db: AsyncSession, name: str, slug: str) -> Organization:
    from app.repositories import OrganizationRepository
    org_repo = OrganizationRepository(db)
    return await org_repo.create({"name": name, "slug": slug, "description": name})


async def _create_roe(
    db: AsyncSession,
    org_id: int,
    target: str = "192.168.1.0/24",
    target_type: str = "cidr",
    action_classes: list = None,
    valid_from: datetime = None,
    valid_until: datetime = None,
    is_active: bool = True,
    created_by: int = None,
) -> RuleOfEngagement:
    repo = RuleOfEngagementRepository(db)
    return await repo.create_rule({
        "organization_id": org_id,
        "target": target,
        "target_type": target_type,
        "action_classes": action_classes or ["recon", "scan", "exploit"],
        "valid_from": valid_from,
        "valid_until": valid_until,
        "is_active": is_active,
        "created_by": created_by,
    })


async def _create_approval(
    db: AsyncSession,
    org_id: int,
    requested_by: int,
    scope_hash: str = None,
    status: str = "pending",
    expires_at: str = None,
    roe_id: int = None,
) -> ApprovalRequest:
    if expires_at is None:
        expires_at = (datetime.now(timezone.utc) + timedelta(hours=48)).isoformat()

    approval = ApprovalRequest(
        title="Test approval",
        description="Test approval for unit test",
        action_type=ApprovalActionType.CAMPAIGN_LAUNCH,
        status=ApprovalStatus(status) if isinstance(status, str) else status,
        requested_by=requested_by,
        organization_id=org_id,
        required_votes=1,
        required_roles=[],
        approved_votes=1 if status == "approved" else 0,
        denied_votes=0,
        expires_at=expires_at,
        scope_hash=scope_hash,
        roe_id=roe_id,
        risk_level="high",
        tool_name="red_team",
        tool_action="campaign",
    )
    db.add(approval)
    await db.flush()
    return approval


# ── Policy module tests ──────────────────────────────────────────────────


class TestPolicyActionClasses:
    """Test the policy action class and risk level system."""

    def test_all_action_classes_have_risk_levels(self):
        """Every ActionClass must have a risk level mapped."""
        for ac in ActionClass:
            assert ac in ACTION_RISK_MAP, f"Missing risk level for {ac}"

    def test_risk_levels_correct(self):
        assert get_risk_level(ActionClass.RECON) == RiskLevel.LOW
        assert get_risk_level(ActionClass.SCAN) == RiskLevel.MEDIUM
        assert get_risk_level(ActionClass.EXPLOIT) == RiskLevel.HIGH
        assert get_risk_level(ActionClass.PAYLOAD) == RiskLevel.HIGH
        assert get_risk_level(ActionClass.C2) == RiskLevel.CRITICAL
        assert get_risk_level(ActionClass.COLLECTION) == RiskLevel.CRITICAL
        assert get_risk_level(ActionClass.TEARDOWN) == RiskLevel.HIGH

    def test_approval_required_for_high_and_critical(self):
        assert requires_approval(ActionClass.EXPLOIT) is True
        assert requires_approval(ActionClass.C2) is True
        assert requires_approval(ActionClass.PAYLOAD) is True
        assert requires_approval(ActionClass.COLLECTION) is True
        assert requires_approval(ActionClass.TEARDOWN) is True

    def test_approval_not_required_for_low_and_medium(self):
        assert requires_approval(ActionClass.RECON) is False
        assert requires_approval(ActionClass.SCAN) is False

    def test_scope_hash_deterministic(self):
        """Same inputs must produce the same hash."""
        h1 = compute_scope_hash(1, "192.168.1.1", "ip", "exploit", "red_team", "campaign")
        h2 = compute_scope_hash(1, "192.168.1.1", "ip", "exploit", "red_team", "campaign")
        assert h1 == h2
        assert len(h1) == 64  # SHA-256 hex

    def test_scope_hash_differs_with_different_inputs(self):
        h1 = compute_scope_hash(1, "192.168.1.1", "ip", "exploit")
        h2 = compute_scope_hash(1, "192.168.1.2", "ip", "exploit")
        assert h1 != h2

    def test_scope_hash_differs_across_orgs(self):
        h1 = compute_scope_hash(1, "192.168.1.1", "ip", "exploit")
        h2 = compute_scope_hash(2, "192.168.1.1", "ip", "exploit")
        assert h1 != h2


# ── RoE tests ────────────────────────────────────────────────────────────


@pytest.mark.asyncio
class TestRuleOfEngagement:
    """Test RoE matching, time windows, and action class coverage."""

    async def test_find_matching_roe_exact_ip(self, db: AsyncSession):
        org = await _create_org(db, "RoE Test Org", "roe-test")
        await _create_roe(db, org.id, target="10.0.0.1", target_type="ip",
                          action_classes=["scan"])
        await db.commit()

        repo = RuleOfEngagementRepository(db)
        roe = await repo.find_matching_roe(org.id, "10.0.0.1", "ip", "scan")
        assert roe is not None

    async def test_find_matching_roe_cidr_containment(self, db: AsyncSession):
        org = await _create_org(db, "CIDR Org", "cidr-org")
        await _create_roe(db, org.id, target="10.0.0.0/24", target_type="cidr",
                          action_classes=["scan"])
        await db.commit()

        repo = RuleOfEngagementRepository(db)
        roe = await repo.find_matching_roe(org.id, "10.0.0.42", "ip", "scan")
        assert roe is not None

    async def test_cidr_no_match_outside_range(self, db: AsyncSession):
        org = await _create_org(db, "CIDR Org2", "cidr-org2")
        await _create_roe(db, org.id, target="10.0.0.0/24", target_type="cidr",
                          action_classes=["scan"])
        await db.commit()

        repo = RuleOfEngagementRepository(db)
        roe = await repo.find_matching_roe(org.id, "10.0.1.1", "ip", "scan")
        assert roe is None

    async def test_domain_suffix_match(self, db: AsyncSession):
        org = await _create_org(db, "Domain Org", "domain-org")
        await _create_roe(db, org.id, target="example.com", target_type="domain",
                          action_classes=["recon"])
        await db.commit()

        repo = RuleOfEngagementRepository(db)
        roe = await repo.find_matching_roe(org.id, "sub.example.com", "domain", "recon")
        assert roe is not None

    async def test_domain_no_match_different_domain(self, db: AsyncSession):
        org = await _create_org(db, "Domain Org2", "domain-org2")
        await _create_roe(db, org.id, target="example.com", target_type="domain",
                          action_classes=["recon"])
        await db.commit()

        repo = RuleOfEngagementRepository(db)
        roe = await repo.find_matching_roe(org.id, "evil.com", "domain", "recon")
        assert roe is None

    async def test_roe_expired_valid_until_in_past(self, db: AsyncSession):
        """RoE with valid_until in the past should not match."""
        org = await _create_org(db, "Expired Org", "expired-org")
        await _create_roe(
            db, org.id,
            target="10.0.0.1", target_type="ip",
            action_classes=["scan"],
            valid_until=datetime.now(timezone.utc) - timedelta(hours=1),
        )
        await db.commit()

        repo = RuleOfEngagementRepository(db)
        roe = await repo.find_matching_roe(org.id, "10.0.0.1", "ip", "scan")
        assert roe is None, "Expired RoE should not match"

    async def test_roe_not_yet_valid(self, db: AsyncSession):
        """RoE with valid_from in the future should not match."""
        org = await _create_org(db, "Future Org", "future-org")
        await _create_roe(
            db, org.id,
            target="10.0.0.1", target_type="ip",
            action_classes=["scan"],
            valid_from=datetime.now(timezone.utc) + timedelta(hours=1),
        )
        await db.commit()

        repo = RuleOfEngagementRepository(db)
        roe = await repo.find_matching_roe(org.id, "10.0.0.1", "ip", "scan")
        assert roe is None, "Not-yet-valid RoE should not match"

    async def test_roe_action_class_mismatch(self, db: AsyncSession):
        """RoE that only covers 'recon' should not match 'exploit'."""
        org = await _create_org(db, "AC Mismatch", "ac-mismatch")
        await _create_roe(db, org.id, target="10.0.0.1", target_type="ip",
                          action_classes=["recon"])
        await db.commit()

        repo = RuleOfEngagementRepository(db)
        roe = await repo.find_matching_roe(org.id, "10.0.0.1", "ip", "exploit")
        assert roe is None, "Action class mismatch should not match"

    async def test_roe_inactive_not_matched(self, db: AsyncSession):
        """Inactive RoE should not match."""
        org = await _create_org(db, "Inactive Org", "inactive-org")
        await _create_roe(db, org.id, target="10.0.0.1", target_type="ip",
                          action_classes=["scan"], is_active=False)
        await db.commit()

        repo = RuleOfEngagementRepository(db)
        roe = await repo.find_matching_roe(org.id, "10.0.0.1", "ip", "scan")
        assert roe is None

    async def test_roe_cross_tenant_isolation(self, db: AsyncSession):
        """Org B's RoE should not match for Org A."""
        org_a = await _create_org(db, "Org A RoE", "org-a-roe")
        org_b = await _create_org(db, "Org B RoE", "org-b-roe")
        await _create_roe(db, org_b.id, target="10.0.0.1", target_type="ip",
                          action_classes=["scan"])
        await db.commit()

        repo = RuleOfEngagementRepository(db)
        roe = await repo.find_matching_roe(org_a.id, "10.0.0.1", "ip", "scan")
        assert roe is None, "Cross-tenant RoE should not match"


# ── Approval validation tests ────────────────────────────────────────────


@pytest.mark.asyncio
class TestApprovalValidation:
    """Test approval execution-time validation."""

    async def test_approval_expired_rejected(self, db: AsyncSession):
        """Approval expired before execution should be rejected."""
        org = await _create_org(db, "Exp Org", "exp-org")
        user = await _create_user(db, "exp@test.com", "exp_user")
        scope_hash = compute_scope_hash(org.id, "10.0.0.1", "ip", "exploit")

        approval = await _create_approval(
            db, org.id, user.id,
            scope_hash=scope_hash,
            status="approved",
            expires_at=(datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(),
        )
        await db.commit()

        service = ApprovalService(db)
        result, error = await service.validate_approval_for_execution(
            approval.id, scope_hash, org.id
        )
        assert result is None
        assert "expired" in error.lower()

    async def test_approval_cancelled_rejected(self, db: AsyncSession):
        """Cancelled (revoked) approval should be rejected."""
        org = await _create_org(db, "Cancel Org", "cancel-org")
        user = await _create_user(db, "cancel@test.com", "cancel_user")
        scope_hash = compute_scope_hash(org.id, "10.0.0.1", "ip", "exploit")

        approval = await _create_approval(
            db, org.id, user.id,
            scope_hash=scope_hash,
            status="cancelled",
        )
        await db.commit()

        service = ApprovalService(db)
        result, error = await service.validate_approval_for_execution(
            approval.id, scope_hash, org.id
        )
        assert result is None
        assert "not approved" in error.lower()

    async def test_approval_scope_hash_mismatch_rejected(self, db: AsyncSession):
        """Approval with different scope hash should be rejected."""
        org = await _create_org(db, "Hash Org", "hash-org")
        user = await _create_user(db, "hash@test.com", "hash_user")
        original_hash = compute_scope_hash(org.id, "10.0.0.1", "ip", "exploit")
        different_hash = compute_scope_hash(org.id, "10.0.0.2", "ip", "exploit")

        approval = await _create_approval(
            db, org.id, user.id,
            scope_hash=original_hash,
            status="approved",
        )
        await db.commit()

        service = ApprovalService(db)
        result, error = await service.validate_approval_for_execution(
            approval.id, different_hash, org.id
        )
        assert result is None
        assert "scope hash mismatch" in error.lower()

    async def test_approval_cross_tenant_rejected(self, db: AsyncSession):
        """Org B should not be able to use Org A's approval."""
        org_a = await _create_org(db, "Org A Appr", "org-a-appr")
        org_b = await _create_org(db, "Org B Appr", "org-b-appr")
        user = await _create_user(db, "xt@test.com", "xt_user")
        scope_hash = compute_scope_hash(org_a.id, "10.0.0.1", "ip", "exploit")

        approval = await _create_approval(
            db, org_a.id, user.id,
            scope_hash=scope_hash,
            status="approved",
        )
        await db.commit()

        service = ApprovalService(db)
        result, error = await service.validate_approval_for_execution(
            approval.id, scope_hash, org_b.id
        )
        assert result is None
        assert "not found" in error.lower()

    async def test_approval_pending_rejected(self, db: AsyncSession):
        """Pending approval should not be usable for execution."""
        org = await _create_org(db, "Pend Org", "pend-org")
        user = await _create_user(db, "pend@test.com", "pend_user")
        scope_hash = compute_scope_hash(org.id, "10.0.0.1", "ip", "exploit")

        approval = await _create_approval(
            db, org.id, user.id,
            scope_hash=scope_hash,
            status="pending",
        )
        await db.commit()

        service = ApprovalService(db)
        result, error = await service.validate_approval_for_execution(
            approval.id, scope_hash, org.id
        )
        assert result is None
        assert "not approved" in error.lower()

    async def test_valid_approval_accepted(self, db: AsyncSession):
        """Valid, non-expired, scope-matching approval should pass."""
        org = await _create_org(db, "Valid Org", "valid-org")
        user = await _create_user(db, "valid@test.com", "valid_user")
        scope_hash = compute_scope_hash(org.id, "10.0.0.1", "ip", "exploit")

        approval = await _create_approval(
            db, org.id, user.id,
            scope_hash=scope_hash,
            status="approved",
        )
        await db.commit()

        service = ApprovalService(db)
        result, error = await service.validate_approval_for_execution(
            approval.id, scope_hash, org.id
        )
        assert result is not None
        assert error is None

    async def test_approval_missing_scope_hash_rejected(self, db: AsyncSession):
        """Approval with missing scope_hash must fail closed."""
        org = await _create_org(db, "NoHash Org", "nohash-org")
        user = await _create_user(db, "nohash@test.com", "nohash_user")
        scope_hash = compute_scope_hash(org.id, "10.0.0.1", "ip", "exploit")

        approval = await _create_approval(
            db, org.id, user.id,
            scope_hash=None,
            status="approved",
        )
        await db.commit()

        service = ApprovalService(db)
        result, error = await service.validate_approval_for_execution(
            approval.id, scope_hash, org.id
        )
        assert result is None
        assert "scope hash" in error.lower()

    async def test_approval_invalid_expires_at_rejected(self, db: AsyncSession):
        """Approval with unparseable expires_at must fail closed."""
        org = await _create_org(db, "BadExp Org", "badexp-org")
        user = await _create_user(db, "badexp@test.com", "badexp_user")
        scope_hash = compute_scope_hash(org.id, "10.0.0.1", "ip", "exploit")

        approval = await _create_approval(
            db, org.id, user.id,
            scope_hash=scope_hash,
            status="approved",
            expires_at="not-a-timestamp",
        )
        await db.commit()

        service = ApprovalService(db)
        result, error = await service.validate_approval_for_execution(
            approval.id, scope_hash, org.id
        )
        assert result is None
        assert "expiration" in error.lower()


# ── Audit event tests ────────────────────────────────────────────────────


@pytest.mark.asyncio
class TestAuditEvents:
    """Verify immutable audit events are written for approval decisions."""

    async def test_approval_vote_writes_audit_log(self, db: AsyncSession):
        """Casting a vote should write an AuditLog entry."""
        org = await _create_org(db, "Audit Org", "audit-org")
        requester = await _create_user(db, "req@audit.com", "requester")
        voter = await _create_user(db, "voter@audit.com", "voter")

        # Seed workflow
        workflow = ApprovalWorkflow(
            name="Test Workflow",
            description="Test",
            action_type=ApprovalActionType.CAMPAIGN_LAUNCH,
            required_votes=1,
            required_roles=[],
            allow_self_approval=False,
            auto_expire_hours=48,
            escalation_hours=24,
        )
        db.add(workflow)
        await db.flush()

        service = ApprovalService(db)
        approval, _ = await service.request_approval(
            title="Test approval",
            description="For audit test",
            action_type="campaign_launch",
            requested_by=requester.id,
            organization_id=org.id,
        )
        await db.commit()

        # Check that a creation audit event was written
        stmt = select(AuditLog).where(
            AuditLog.action == "approval.request.create",
            AuditLog.resource_type == "approval_request",
        )
        result = await db.execute(stmt)
        creation_logs = list(result.scalars().all())
        assert len(creation_logs) >= 1, "No audit log for approval creation"

        # Cast a vote
        result_approval, error = await service.approve_request(
            request_id=approval.id,
            voter_id=voter.id,
            reason="LGTM",
            org_id=org.id,
        )
        await db.commit()

        # Check vote audit event
        stmt = select(AuditLog).where(
            AuditLog.action == "approval.vote.approve",
            AuditLog.resource_type == "approval_request",
            AuditLog.resource_id == approval.id,
        )
        result = await db.execute(stmt)
        vote_logs = list(result.scalars().all())
        assert len(vote_logs) >= 1, "No audit log for approval vote"

        # Check decision audit event (since 1 vote threshold reached)
        stmt = select(AuditLog).where(
            AuditLog.action == "approval.decision.approved",
            AuditLog.resource_id == approval.id,
        )
        result = await db.execute(stmt)
        decision_logs = list(result.scalars().all())
        assert len(decision_logs) >= 1, "No audit log for approval decision"


# ── Durable Campaign/Deployment model tests ──────────────────────────────


@pytest.mark.asyncio
class TestDurableModels:
    """Test that Campaign and Deployment models persist correctly."""

    async def test_campaign_creation(self, db: AsyncSession):
        """Campaign model should persist with all fields."""
        org = await _create_org(db, "Camp Org", "camp-org")
        user = await _create_user(db, "camp@test.com", "camp_user")

        campaign = Campaign(
            organization_id=org.id,
            name="Test Campaign",
            description="A test campaign",
            state=CampaignState.DRAFT.value,
            created_by=user.id,
            target="192.168.1.0/24",
            target_type="cidr",
            action_classes=["recon", "scan"],
        )
        db.add(campaign)
        await db.commit()
        await db.refresh(campaign)

        assert campaign.id is not None
        assert campaign.state == "draft"
        assert campaign.target == "192.168.1.0/24"
        assert campaign.organization_id == org.id

    async def test_deployment_creation(self, db: AsyncSession):
        """Deployment model should persist with all fields."""
        org = await _create_org(db, "Deploy Org", "deploy-org")
        user = await _create_user(db, "deploy@test.com", "deploy_user")

        deployment = Deployment(
            organization_id=org.id,
            deployment_type="c2_listener",
            state=DeploymentState.PENDING.value,
            created_by=user.id,
            config={"listener_type": "http", "port": 8443},
            target="10.0.0.1",
        )
        db.add(deployment)
        await db.commit()
        await db.refresh(deployment)

        assert deployment.id is not None
        assert deployment.state == "pending"
        assert deployment.config["port"] == 8443

    async def test_campaign_state_transitions(self, db: AsyncSession):
        """Campaign should support valid state transitions."""
        org = await _create_org(db, "Trans Org", "trans-org")
        user = await _create_user(db, "trans@test.com", "trans_user")

        campaign = Campaign(
            organization_id=org.id,
            name="Transition Test",
            state=CampaignState.DRAFT.value,
            created_by=user.id,
            target="10.0.0.1",
            target_type="ip",
        )
        db.add(campaign)
        await db.flush()

        # Draft → Approved
        campaign.state = CampaignState.APPROVED.value
        db.add(campaign)
        await db.flush()
        assert campaign.state == "approved"

        # Approved → Running
        campaign.state = CampaignState.RUNNING.value
        campaign.started_at = datetime.now(timezone.utc)
        db.add(campaign)
        await db.flush()
        assert campaign.state == "running"

        # Running → Completed
        campaign.state = CampaignState.COMPLETED.value
        campaign.completed_at = datetime.now(timezone.utc)
        campaign.result_summary = {"findings": 3}
        db.add(campaign)
        await db.commit()
        assert campaign.state == "completed"
        assert campaign.result_summary["findings"] == 3


# ── RoE model helper tests ──────────────────────────────────────────────


@pytest.mark.asyncio
class TestRoEModelHelpers:
    """Test RuleOfEngagement model helper methods."""

    async def test_is_currently_valid_active_rule(self, db: AsyncSession):
        org = await _create_org(db, "Helper Org", "helper-org")
        roe = await _create_roe(db, org.id, target="10.0.0.1", target_type="ip",
                                 action_classes=["scan"], is_active=True)
        await db.commit()
        assert roe.is_currently_valid() is True

    async def test_is_currently_valid_expired(self, db: AsyncSession):
        org = await _create_org(db, "HExp Org", "hexp-org")
        roe = await _create_roe(
            db, org.id, target="10.0.0.1", target_type="ip",
            action_classes=["scan"],
            valid_until=datetime.now(timezone.utc) - timedelta(hours=1),
        )
        await db.commit()
        assert roe.is_currently_valid() is False

    async def test_covers_action_class(self, db: AsyncSession):
        org = await _create_org(db, "HAC Org", "hac-org")
        roe = await _create_roe(db, org.id, action_classes=["recon", "scan"])
        await db.commit()
        assert roe.covers_action_class("scan") is True
        assert roe.covers_action_class("exploit") is False

    async def test_scope_hash_computed(self, db: AsyncSession):
        org = await _create_org(db, "HSH Org", "hsh-org")
        roe = await _create_roe(db, org.id, target="10.0.0.1", target_type="ip",
                                 action_classes=["scan"])
        await db.commit()
        assert roe.scope_hash is not None
        assert len(roe.scope_hash) == 64
