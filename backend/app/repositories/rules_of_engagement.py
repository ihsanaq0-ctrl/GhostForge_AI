"""Repository for Rules of Engagement model."""

import ipaddress
import logging
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import RuleOfEngagement
from app.repositories.base import BaseRepository

logger = logging.getLogger(__name__)


class RuleOfEngagementRepository(BaseRepository):
    """Repository for managing approved targets (Rules of Engagement)."""

    def __init__(self, session: AsyncSession):
        """Initialize RuleOfEngagementRepository."""
        super().__init__(session, RuleOfEngagement)

    async def create_rule(self, rule_data: dict) -> RuleOfEngagement:
        """Create a new approved target rule.

        Args:
            rule_data: Dict with target, target_type, organization_id, etc.

        Returns:
            Created RuleOfEngagement instance
        """
        rule = await self.create(rule_data)
        # Compute and store scope hash
        rule.scope_hash = rule.compute_scope_hash()
        self.session.add(rule)
        await self.session.flush()
        return rule

    async def list_active_rules(self, organization_id: int) -> List[RuleOfEngagement]:
        """Fetch all active, non-deleted rules for an organization.

        Args:
            organization_id: Organization ID

        Returns:
            List of active RuleOfEngagement records
        """
        stmt = select(self.model).where(
            and_(
                self.model.organization_id == organization_id,
                self.model.is_active == True,
                self.model.deleted_at.is_(None),
            )
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def is_target_approved(self, organization_id: int, target: str) -> bool:
        """Check if a specific target is in the active rules for an org.

        Performs an exact string match against the target column.

        Args:
            organization_id: Organization ID
            target: Target string to check (IP, CIDR, or domain)

        Returns:
            True if target is approved, False otherwise
        """
        stmt = select(self.model).where(
            and_(
                self.model.organization_id == organization_id,
                self.model.target == target,
                self.model.is_active == True,
                self.model.deleted_at.is_(None),
            )
        ).limit(1)
        result = await self.session.execute(stmt)
        return result.scalars().first() is not None

    async def find_matching_roe(
        self,
        organization_id: int,
        target: str,
        target_type: str,
        action_class: str,
    ) -> Optional[RuleOfEngagement]:
        """Find an active RoE covering target + action_class.

        Checks:
        - Organisation match
        - Active + not deleted
        - Time window (valid_from/valid_until)
        - Action class included
        - Target match (exact for IP, containment for CIDR, suffix for domain)

        Args:
            organization_id: Organisation ID
            target: The actual target being tested
            target_type: Target type of the request
            action_class: Action class being requested

        Returns:
            Matching RuleOfEngagement or None
        """
        now = datetime.now(timezone.utc)

        # Fetch all active rules for this org
        stmt = select(self.model).where(
            and_(
                self.model.organization_id == organization_id,
                self.model.is_active == True,
                self.model.deleted_at.is_(None),
            )
        )
        result = await self.session.execute(stmt)
        rules = list(result.scalars().all())

        for rule in rules:
            # Check time window
            if not rule.is_currently_valid():
                continue

            # Check action class
            if not rule.covers_action_class(action_class):
                continue

            # Check target match
            if self._target_matches(rule, target, target_type):
                return rule

        return None

    async def deactivate_rule(self, rule_id: int, organization_id: int) -> Optional[RuleOfEngagement]:
        """Deactivate a rule (set is_active=False).

        Args:
            rule_id: Rule ID
            organization_id: Organisation scope

        Returns:
            Updated rule or None if not found
        """
        stmt = select(self.model).where(
            and_(
                self.model.id == rule_id,
                self.model.organization_id == organization_id,
                self.model.deleted_at.is_(None),
            )
        )
        result = await self.session.execute(stmt)
        rule = result.scalars().first()
        if rule:
            rule.is_active = False
            self.session.add(rule)
            await self.session.flush()
        return rule

    @staticmethod
    def _target_matches(
        rule: RuleOfEngagement,
        target: str,
        target_type: str,
    ) -> bool:
        """Check if a target matches a rule's target specification.

        - IP rules: exact match, or containment if rule is CIDR
        - CIDR rules: the requested target IP is contained in the rule CIDR
        - Domain rules: exact match or suffix match (e.g. sub.example.com matches example.com)
        """
        # Exact match always works
        if rule.target == target:
            return True

        # CIDR containment: rule.target_type is 'cidr' and request target_type is 'ip'
        if rule.target_type == "cidr" and target_type == "ip":
            try:
                network = ipaddress.ip_network(rule.target, strict=False)
                addr = ipaddress.ip_address(target)
                return addr in network
            except (ValueError, TypeError):
                return False

        # Domain suffix match
        if rule.target_type == "domain" and target_type == "domain":
            return target == rule.target or target.endswith("." + rule.target)

        return False
