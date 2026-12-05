"""Case service for investigation management."""

import logging
from typing import List, Optional, Dict, Any, Tuple
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.case import Case, CaseAlert, CaseNote, CaseTimelineEntry, CaseEvidence, CaseStatus, CaseSeverity
from app.repositories.case import (
    CaseRepository,
    CaseAlertRepository,
    CaseNoteRepository,
    CaseTimelineRepository,
    CaseEvidenceRepository,
)
from app.services.alert import AlertService

logger = logging.getLogger(__name__)


def _to_enum(obj, enum_cls):
    """Convert string or enum to enum instance."""
    if isinstance(obj, enum_cls):
        return obj
    if isinstance(obj, str):
        try:
            return enum_cls(obj.lower())
        except ValueError:
            return None
    return None


# Valid status transitions
VALID_TRANSITIONS = {
    CaseStatus.NEW: [CaseStatus.INVESTIGATING, CaseStatus.CONTAINED],
    CaseStatus.INVESTIGATING: [CaseStatus.CONTAINED, CaseStatus.RESOLVED],
    CaseStatus.CONTAINED: [CaseStatus.RESOLVED, CaseStatus.INVESTIGATING],
    CaseStatus.RESOLVED: [],  # Terminal state
}


class CaseService:
    """Service for case management operations."""

    def __init__(self, session: AsyncSession):
        """Initialize CaseService."""
        self.session = session
        self.case_repo = CaseRepository(session)
        self.case_alert_repo = CaseAlertRepository(session)
        self.case_note_repo = CaseNoteRepository(session)
        self.case_timeline_repo = CaseTimelineRepository(session)
        self.case_evidence_repo = CaseEvidenceRepository(session)

    async def create_case(
        self,
        case_data: Dict[str, Any],
        created_by: int,
    ) -> Tuple[Optional[Case], Optional[str]]:
        """
        Create a new investigation case.

        Args:
            case_data: Case creation data
            created_by: User ID of creator

        Returns:
            Tuple of (Case, error_message)
        """
        try:
            # Parse severity
            severity_str = case_data.get("severity", "medium").lower()
            try:
                severity = CaseSeverity(severity_str)
            except ValueError:
                return None, f"Invalid severity: {severity_str}"

            case = await self.case_repo.create({
                "title": case_data["title"],
                "description": case_data.get("description"),
                "severity": severity,
                "status": CaseStatus.NEW,
                "created_by": created_by,
                "assigned_to": case_data.get("assigned_to"),
                "organization_id": case_data.get("organization_id"),
                "mitre_tactics": case_data.get("mitre_tactics", []),
                "mitre_techniques": case_data.get("mitre_techniques", []),
            })

            # Add timeline entry for creation
            await self._add_timeline_entry(
                case_id=case.id,
                actor_id=created_by,
                action="case.created",
                description=f"Case created by user {created_by}",
                entry_type="system",
            )

            logger.info(f"Case created: {case.id} by user {created_by}")
            return case, None

        except KeyError as e:
            return None, f"Missing required field: {str(e)}"
        except Exception as e:
            logger.error(f"Failed to create case: {str(e)}", exc_info=True)
            return None, str(e)

    async def get_case(
        self,
        case_id: int,
        organization_id: int,
    ) -> Optional[Case]:
        """
        Get case with full details.

        Args:
            case_id: Case ID
            organization_id: Organization ID for tenant isolation

        Returns:
            Case with all relationships or None
        """
        case = await self.case_repo.get_with_details(case_id, organization_id)

        # Enrich with alert counts
        if case:
            for case_alert in case.alerts:
                if case_alert.alert:
                    # Trigger lazy load within this context
                    _ = case_alert.alert_id

        return case

    async def get_cases(
        self,
        organization_id: int,
        status: Optional[str] = None,
        severity: Optional[str] = None,
        assigned_to: Optional[int] = None,
        created_by: Optional[int] = None,
        search: Optional[str] = None,
        page: int = 1,
        limit: int = 50,
    ) -> Tuple[List[Case], int]:
        """
        List cases with filtering.

        Args:
            organization_id: Organization ID for tenant isolation
            status: Filter by status string
            severity: Filter by severity string
            assigned_to: Filter by assignee
            created_by: Filter by creator
            search: Search term
            page: Page number
            limit: Items per page

        Returns:
            Tuple of (cases, total_count)
        """
        # Parse enums
        status_enum = self._parse_status(status) if status else None
        severity_enum = self._parse_severity(severity) if severity else None

        return await self.case_repo.list_cases(
            organization_id=organization_id,
            status=status_enum,
            severity=severity_enum,
            assigned_to=assigned_to,
            created_by=created_by,
            search=search,
            page=page,
            limit=limit,
        )

    async def update_case_status(
        self,
        case_id: int,
        new_status: str,
        actor_id: int,
        organization_id: int,
    ) -> Tuple[Optional[Case], Optional[str]]:
        """
        Update case status with state machine validation.

        Args:
            case_id: Case ID
            new_status: New status string
            actor_id: User ID performing the update
            organization_id: Organization ID for tenant isolation

        Returns:
            Tuple of (Case, error_message)
        """
        try:
            new_status_enum = CaseStatus(new_status.lower())
        except ValueError:
            return None, f"Invalid status: {new_status}"

        # Get current case (org-scoped)
        case = await self.case_repo.get_with_details(case_id, organization_id)
        if not case:
            return None, "Case not found"

        current_status = _to_enum(case.status, CaseStatus) or case.status

        # Check if transition is valid
        if current_status == new_status_enum:
            return case, None  # No change needed

        allowed = VALID_TRANSITIONS.get(current_status, [])
        if new_status_enum not in allowed:
            return None, (
                f"Invalid status transition: {current_status.value} → "
                f"{new_status_enum.value}. Allowed: {[s.value for s in allowed]}"
            )

        # Update status
        updated_case = await self.case_repo.update_status(case_id, new_status_enum, organization_id)

        # Add timeline entry
        if updated_case:
            await self._add_timeline_entry(
                case_id=case_id,
                actor_id=actor_id,
                action="case.status_changed",
                description=f"Status changed from {current_status.value} to {new_status_enum.value}",
                entry_type="system",
            )

        return updated_case, None

    async def link_alert_to_case(
        self,
        case_id: int,
        alert_id: int,
        linked_by: int,
        link_reason: Optional[str] = None,
        organization_id: Optional[int] = None,
    ) -> Tuple[Optional[CaseAlert], Optional[str]]:
        """Link an alert to a case, enforcing matching organization ownership."""
        # Verify case exists within org scope
        case = (
            await self.case_repo.get_with_details(case_id, organization_id)
            if organization_id is not None
            else await self.case_repo.read(case_id)
        )
        if not case:
            return None, "Case not found"

        # Verify alert exists and belongs to the same organization
        from app.repositories.alert import AlertRepository
        alert_repo = AlertRepository(self.session)
        alert = await alert_repo.read(alert_id)
        if not alert:
            return None, "Alert not found"
        if case.organization_id is not None and alert.organization_id != case.organization_id:
            return None, "Alert not found"
        if organization_id is not None and alert.organization_id != organization_id:
            return None, "Alert not found"

        # Check if already linked
        existing = await self.case_alert_repo.find_by_case_and_alert(case_id, alert_id)
        if existing:
            return existing, None  # Already linked, return existing

        # Create link
        try:
            link = await self.case_alert_repo.create({
                "case_id": case_id,
                "alert_id": alert_id,
                "link_reason": link_reason,
                "linked_by": linked_by,
            })

            # Update alert's case_id
            alert.case_id = case_id
            self.session.add(alert)
            await self.session.commit()

            # Add timeline entry
            await self._add_timeline_entry(
                case_id=case_id,
                actor_id=linked_by,
                action="alert.linked",
                description=f"Alert {alert_id} linked to case",
                entry_type="system",
                related_entity_type="alert",
                related_entity_id=alert_id,
            )

            logger.info(f"Alert {alert_id} linked to case {case_id} by user {linked_by}")
            return link, None

        except Exception as e:
            logger.error(f"Failed to link alert to case: {str(e)}", exc_info=True)
            return None, str(e)

    async def add_note(
        self,
        case_id: int,
        content: str,
        author_id: int,
        note_type: str = "investigation",
        is_internal: bool = False,
        organization_id: Optional[int] = None,
    ) -> Tuple[Optional[CaseNote], Optional[str]]:
        """Add an investigation note to a case within tenant scope."""
        # Verify case exists
        case = (
            await self.case_repo.get_with_details(case_id, organization_id)
            if organization_id is not None
            else await self.case_repo.read(case_id)
        )
        if not case:
            return None, "Case not found"

        try:
            note = await self.case_note_repo.create({
                "case_id": case_id,
                "author_id": author_id,
                "content": content,
                "note_type": note_type,
                "is_internal": is_internal,
            })

            # Add timeline entry
            await self._add_timeline_entry(
                case_id=case_id,
                actor_id=author_id,
                action="note.added",
                description=f"Note added by user {author_id}",
                entry_type="user",
                related_entity_type="note",
                related_entity_id=note.id,
            )

            logger.info(f"Note added to case {case_id} by user {author_id}")
            return note, None

        except Exception as e:
            logger.error(f"Failed to add note: {str(e)}", exc_info=True)
            return None, str(e)

    async def get_timeline(
        self,
        case_id: int,
        page: int = 1,
        limit: int = 50,
        organization_id: Optional[int] = None,
    ) -> Tuple[List[CaseTimelineEntry], int]:
        """Get timeline for a case within tenant scope."""
        if organization_id is not None:
            case = await self.case_repo.get_with_details(case_id, organization_id)
            if not case:
                return [], 0
        return await self.case_timeline_repo.list_by_case(case_id, page=page, limit=limit)

    async def add_evidence(
        self,
        case_id: int,
        evidence_data: Dict[str, Any],
        uploaded_by: int,
        organization_id: Optional[int] = None,
    ) -> Tuple[Optional[CaseEvidence], Optional[str]]:
        """Register evidence on a case within tenant scope."""
        # Verify case exists
        case = (
            await self.case_repo.get_with_details(case_id, organization_id)
            if organization_id is not None
            else await self.case_repo.read(case_id)
        )
        if not case:
            return None, "Case not found"

        try:
            evidence = await self.case_evidence_repo.create({
                "case_id": case_id,
                "uploaded_by": uploaded_by,
                "file_name": evidence_data["file_name"],
                "file_path": evidence_data["file_path"],
                "file_size": evidence_data.get("file_size", 0),
                "mime_type": evidence_data["mime_type"],
                "description": evidence_data.get("description"),
                "evidence_type": evidence_data.get("evidence_type", "file"),
                "hash_sha256": evidence_data.get("hash_sha256"),
            })

            # Add timeline entry
            await self._add_timeline_entry(
                case_id=case_id,
                actor_id=uploaded_by,
                action="evidence.added",
                description=f"Evidence uploaded: {evidence_data['file_name']}",
                entry_type="user",
                related_entity_type="evidence",
                related_entity_id=evidence.id,
            )

            logger.info(
                f"Evidence added to case {case_id}: {evidence_data['file_name']}",
                extra={"case_id": case_id, "file_name": evidence_data["file_name"]},
            )
            return evidence, None

        except KeyError as e:
            return None, f"Missing required field: {str(e)}"
        except Exception as e:
            logger.error(f"Failed to add evidence: {str(e)}", exc_info=True)
            return None, str(e)

    async def get_stats(self, organization_id: int) -> Dict[str, Any]:
        """
        Get case statistics.

        Args:
            organization_id: Organization ID for tenant isolation

        Returns:
            Dict with stats
        """
        return await self.case_repo.get_stats(organization_id)

    # Helper methods

    async def _add_timeline_entry(
        self,
        case_id: int,
        actor_id: int,
        action: str,
        description: Optional[str] = None,
        entry_type: str = "system",
        related_entity_type: Optional[str] = None,
        related_entity_id: Optional[int] = None,
    ) -> CaseTimelineEntry:
        """Add a timeline entry to a case."""
        return await self.case_timeline_repo.create({
            "case_id": case_id,
            "actor_id": actor_id,
            "action": action,
            "description": description,
            "entry_type": entry_type,
            "related_entity_type": related_entity_type,
            "related_entity_id": related_entity_id,
        })

    @staticmethod
    def _parse_status(status_str: str) -> CaseStatus:
        """Parse status string to enum."""
        try:
            return CaseStatus(status_str.lower())
        except ValueError:
            logger.warning(f"Invalid status: {status_str}, using NEW")
            return CaseStatus.NEW

    @staticmethod
    def _parse_severity(severity_str: str) -> CaseSeverity:
        """Parse severity string to enum."""
        try:
            return CaseSeverity(severity_str.lower())
        except ValueError:
            logger.warning(f"Invalid severity: {severity_str}, using MEDIUM")
            return CaseSeverity.MEDIUM
