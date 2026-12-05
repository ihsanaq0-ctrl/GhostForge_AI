"""Approval workflow models for high-risk action governance."""

from typing import Optional, List
from sqlalchemy import String, Integer, Index, Text, ForeignKey, JSON, Enum as SQLEnum, Boolean, DateTime
from sqlalchemy.orm import Mapped, mapped_column, relationship
import enum
from datetime import datetime, timezone

from app.models.base import BaseModel


class ApprovalStatus(str, enum.Enum):
    """Approval request lifecycle status."""
    PENDING = "pending"
    APPROVED = "approved"
    DENIED = "denied"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class ApprovalActionType(str, enum.Enum):
    """Types of actions requiring approval."""
    HIGH_RISK_ACTION = "high_risk_action"
    DETECTION_RULE_CHANGE = "detection_rule_change"
    EVIDENCE_DESTRUCTION = "evidence_destruction"
    IOC_DELETION = "ioc_deletion"
    CASE_CLOSURE = "case_closure"
    SYSTEM_CONFIG_CHANGE = "system_config_change"
    DATA_EXPORT = "data_export"
    # Phase 2 — red-team action types
    CAMPAIGN_LAUNCH = "campaign_launch"
    PAYLOAD_GENERATION = "payload_generation"
    C2_DEPLOYMENT = "c2_deployment"
    C2_TEARDOWN = "c2_teardown"
    PURPLE_EXERCISE = "purple_exercise"


class ApprovalWorkflow(BaseModel):
    """Approval workflow definition with required roles/votes."""

    __tablename__ = "approval_workflows"

    # Workflow identity
    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    action_type: Mapped[ApprovalActionType] = mapped_column(
        String(50), nullable=False, index=True
    )

    # Approval rules
    required_votes: Mapped[int] = mapped_column(Integer, nullable=False)
    required_roles: Mapped[List[str]] = mapped_column(
        JSON, nullable=False
    )  # ["SOC Lead", "Analyst"]
    allow_self_approval: Mapped[bool] = mapped_column(Boolean, default=False)
    auto_expire_hours: Mapped[int] = mapped_column(Integer, default=48, nullable=False)

    # Escalation
    escalation_role: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    escalation_hours: Mapped[int] = mapped_column(Integer, default=24, nullable=False)

    def __repr__(self) -> str:
        return f"<ApprovalWorkflow(id={self.id}, name={self.name}, type={self.action_type})>"


class ApprovalRequest(BaseModel):
    """Approval request for a high-risk action."""

    __tablename__ = "approval_requests"

    # Request info
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    action_type: Mapped[ApprovalActionType] = mapped_column(
        String(50), nullable=False, index=True
    )
    status: Mapped[ApprovalStatus] = mapped_column(
        String(20), nullable=False, index=True, default=ApprovalStatus.PENDING
    )

    # Requestor
    requested_by: Mapped[int] = mapped_column(
        ForeignKey("users.id"), nullable=False, index=True
    )

    # Workflow reference
    workflow_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("approval_workflows.id"), nullable=True, index=True
    )

    # Context - what action is being approved
    target_type: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True
    )  # "case", "ioc", "alert", "rule", "config"
    target_id: Mapped[Optional[int]] = mapped_column(nullable=True)

    # Supporting data
    context_data: Mapped[Optional[dict]] = mapped_column(
        JSON, nullable=True
    )  # Additional context for reviewers
    risk_justification: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Voting
    required_votes: Mapped[int] = mapped_column(Integer, nullable=False)
    required_roles: Mapped[List[str]] = mapped_column(
        JSON, nullable=False, default=[]
    )
    approved_votes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    denied_votes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Organization context
    organization_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("organizations.id"), nullable=True, index=True
    )

    # ── Phase 2 — scope-hash binding ─────────────────────────────────
    scope_hash: Mapped[Optional[str]] = mapped_column(
        String(64), nullable=True, index=True,
    )  # SHA-256 of (org, target, target_type, action_class, tool, action)
    tool_name: Mapped[Optional[str]] = mapped_column(
        String(128), nullable=True,
    )  # Which tool is being authorised
    tool_action: Mapped[Optional[str]] = mapped_column(
        String(128), nullable=True,
    )  # Which action on that tool
    risk_level: Mapped[Optional[str]] = mapped_column(
        String(20), nullable=True,
    )  # From RiskLevel enum
    roe_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("rules_of_engagement.id"), nullable=True,
    )  # The RoE that covers this request

    # Expiry
    expires_at: Mapped[Optional[str]] = mapped_column(
        String(255), nullable=True
    )
    decided_at: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    decided_by: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id"), nullable=True
    )

    # Relationships
    votes: Mapped[List["ApprovalVote"]] = relationship(
        "ApprovalVote",
        back_populates="approval_request",
        cascade="all, delete-orphan",
    )
    requestor: Mapped["User"] = relationship(
        "User", foreign_keys=[requested_by]
    )
    workflow: Mapped[Optional["ApprovalWorkflow"]] = relationship(
        "ApprovalWorkflow", foreign_keys=[workflow_id]
    )

    __table_args__ = (
        Index("idx_approval_status_type", "status", "action_type"),
        Index("idx_approval_requestor", "requested_by", "status"),
        Index("idx_approval_target", "target_type", "target_id"),
        Index("idx_approval_expires", "expires_at", "status"),
    )

    def __repr__(self) -> str:
        return f"<ApprovalRequest(id={self.id}, title={self.title}, status={self.status})>"


class ApprovalVote(BaseModel):
    """Individual vote on an approval request."""

    __tablename__ = "approval_votes"

    # Foreign keys
    approval_request_id: Mapped[int] = mapped_column(
        ForeignKey("approval_requests.id"), nullable=False, index=True
    )
    voter_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"), nullable=False, index=True
    )

    # Vote
    vote: Mapped[str] = mapped_column(
        String(10), nullable=False
    )  # "approve" or "deny"
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Role context
    voter_role: Mapped[str] = mapped_column(
        String(100), nullable=False
    )  # Role held when voting

    # Relationships
    approval_request: Mapped["ApprovalRequest"] = relationship(
        "ApprovalRequest", back_populates="votes"
    )
    voter: Mapped["User"] = relationship("User", foreign_keys=[voter_id])

    __table_args__ = (
        Index("idx_vote_unique", "approval_request_id", "voter_id", unique=True),
    )

    def __repr__(self) -> str:
        return f"<ApprovalVote(req={self.approval_request_id}, voter={self.voter_id}, vote={self.vote})>"


# Pre-defined approval workflows
DEFAULT_WORKFLOWS = [
    {
        "name": "High-Risk Action",
        "description": "Requires SOC Lead + 2 Analysts (3/3 majority)",
        "action_type": ApprovalActionType.HIGH_RISK_ACTION,
        "required_votes": 3,
        "required_roles": ["SOC Lead", "Analyst", "Analyst"],
        "allow_self_approval": False,
        "auto_expire_hours": 24,
        "escalation_role": "Admin",
        "escalation_hours": 12,
    },
    {
        "name": "Detection Rule Change",
        "description": "Requires Detection Engineer + SOC Lead (2/2)",
        "action_type": ApprovalActionType.DETECTION_RULE_CHANGE,
        "required_votes": 2,
        "required_roles": ["Detection Engineer", "SOC Lead"],
        "allow_self_approval": False,
        "auto_expire_hours": 48,
        "escalation_role": "Admin",
        "escalation_hours": 24,
    },
    {
        "name": "Evidence Destruction",
        "description": "Requires Admin + DFIR (2/2)",
        "action_type": ApprovalActionType.EVIDENCE_DESTRUCTION,
        "required_votes": 2,
        "required_roles": ["Admin", "DFIR", "DFIR Analyst", "Organization Admin"],
        "allow_self_approval": False,
        "auto_expire_hours": 72,
        "escalation_role": "SOC Lead",
        "escalation_hours": 36,
    },
    {
        "name": "IOC Deletion",
        "description": "Requires 2 privileged reviewers to delete threat indicators",
        "action_type": ApprovalActionType.IOC_DELETION,
        "required_votes": 2,
        "required_roles": ["SOC Lead", "SOC Manager", "Organization Admin"],
        "allow_self_approval": False,
        "auto_expire_hours": 48,
        "escalation_role": "Organization Admin",
        "escalation_hours": 24,
    },
    {
        "name": "Case Closure",
        "description": "Requires 2 reviewers to close a security case",
        "action_type": ApprovalActionType.CASE_CLOSURE,
        "required_votes": 2,
        "required_roles": ["SOC Lead", "SOC Manager", "DFIR Analyst", "Organization Admin"],
        "allow_self_approval": False,
        "auto_expire_hours": 48,
        "escalation_role": "SOC Lead",
        "escalation_hours": 24,
    },
    {
        "name": "System Config Change",
        "description": "Requires Organization Admin + SOC Lead (2/2)",
        "action_type": ApprovalActionType.SYSTEM_CONFIG_CHANGE,
        "required_votes": 2,
        "required_roles": ["Organization Admin", "SOC Lead"],
        "allow_self_approval": False,
        "auto_expire_hours": 24,
        "escalation_role": "Organization Admin",
        "escalation_hours": 12,
    },
    {
        "name": "Data Export",
        "description": "Requires 2 privileged reviewers for sensitive data export",
        "action_type": ApprovalActionType.DATA_EXPORT,
        "required_votes": 2,
        "required_roles": ["Organization Admin", "SOC Lead", "SOC Manager"],
        "allow_self_approval": False,
        "auto_expire_hours": 48,
        "escalation_role": "Organization Admin",
        "escalation_hours": 24,
    },
    {
        "name": "Red Team Campaign Launch",
        "description": "Requires 2 privileged reviewers before launching offensive campaigns",
        "action_type": ApprovalActionType.CAMPAIGN_LAUNCH,
        "required_votes": 2,
        "required_roles": ["Organization Admin", "SOC Lead", "SOC Manager"],
        "allow_self_approval": False,
        "auto_expire_hours": 24,
        "escalation_role": "Organization Admin",
        "escalation_hours": 12,
    },
    {
        "name": "Payload Generation",
        "description": "Requires 2 privileged reviewers for payload generation",
        "action_type": ApprovalActionType.PAYLOAD_GENERATION,
        "required_votes": 2,
        "required_roles": ["Organization Admin", "SOC Lead", "SOC Manager"],
        "allow_self_approval": False,
        "auto_expire_hours": 24,
        "escalation_role": "Organization Admin",
        "escalation_hours": 12,
    },
    {
        "name": "C2 Deployment",
        "description": "Requires 2 senior approvers before deploying C2 infrastructure",
        "action_type": ApprovalActionType.C2_DEPLOYMENT,
        "required_votes": 2,
        "required_roles": ["Organization Admin", "SOC Lead"],
        "allow_self_approval": False,
        "auto_expire_hours": 12,
        "escalation_role": "Organization Admin",
        "escalation_hours": 6,
    },
    {
        "name": "C2 Teardown",
        "description": "Requires 2 reviewers to authorize C2 infrastructure teardown",
        "action_type": ApprovalActionType.C2_TEARDOWN,
        "required_votes": 2,
        "required_roles": ["Organization Admin", "SOC Lead", "SOC Manager"],
        "allow_self_approval": False,
        "auto_expire_hours": 12,
        "escalation_role": "Organization Admin",
        "escalation_hours": 6,
    },
    {
        "name": "Purple Team Exercise",
        "description": "Requires 2 privileged reviewers before running purple-team exercises",
        "action_type": ApprovalActionType.PURPLE_EXERCISE,
        "required_votes": 2,
        "required_roles": ["Organization Admin", "SOC Lead", "SOC Manager"],
        "allow_self_approval": False,
        "auto_expire_hours": 48,
        "escalation_role": "Organization Admin",
        "escalation_hours": 24,
    },
]
