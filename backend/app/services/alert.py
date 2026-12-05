"""Alert service for business logic."""

import logging
import hashlib
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.alert import Alert, AlertStatus, AlertSeverity, AlertMitreMapping
from app.repositories.alert import AlertRepository, AlertNoteRepository, AlertMitreMappingRepository, calculate_alert_hash

logger = logging.getLogger(__name__)


class AlertService:
    """Service for alert management operations."""

    def __init__(self, session: AsyncSession):
        """Initialize AlertService."""
        self.session = session
        self.alert_repo = AlertRepository(session)
        self.note_repo = AlertNoteRepository(session)
        self.mitre_repo = AlertMitreMappingRepository(session)

    async def ingest_alerts(
        self,
        alerts_data: List[Dict[str, Any]],
        organization_id: int,
    ) -> Dict[str, Any]:
        """
        Ingest bulk alerts from external source.

        Performs:
        - Deduplication (same source_id + timestamp = duplicate)
        - Severity calculation
        - MITRE ATT&CK mapping
        - Storage

        Args:
            alerts_data: List of alert dicts with:
                - source: string (wazuh, velociraptor, etc.)
                - source_id: string (unique ID from source)
                - timestamp: ISO format string
                - severity: critical/high/medium/low/info
                - title: string
                - description: string
                - event_data: dict (raw event details)
                - mitre_tactics: list[string] (optional)
                - mitre_techniques: list[string] (optional)

        Returns:
            Dict with:
            - ingestion_id: string
            - total: int (total submitted)
            - ingested: int (new alerts created)
            - duplicates: int (skipped as duplicates)
            - errors: int (failed to ingest)
            - processing_status: string ("completed" | "partial_error")
        """
        ingestion_id = hashlib.sha256(
            f"{datetime.now(timezone.utc).isoformat()}".encode()
        ).hexdigest()[:12]

        ingested = 0
        duplicates = 0
        errors = 0
        error_details = []

        for alert_data in alerts_data:
            try:
                # Extract and validate required fields
                source = alert_data.get("source", "unknown")
                source_id = alert_data.get("source_id", str(ingestion_id))
                event_timestamp = alert_data.get("timestamp", datetime.now(timezone.utc).isoformat())
                title = alert_data.get("title", "Untitled Alert")
                description = alert_data.get("description", "")
                severity = self._parse_severity(alert_data.get("severity", "medium"))
                event_data = alert_data.get("event_data", {})
                mitre_tactics = alert_data.get("mitre_tactics", [])
                mitre_techniques = alert_data.get("mitre_techniques", [])

                # Calculate alert hash for deduplication
                alert_hash = calculate_alert_hash(source, source_id, event_timestamp)

                # Check for duplicate (scoped to organization)
                existing = await self.alert_repo.get_by_hash(alert_hash, organization_id)
                if existing:
                    logger.debug(f"Alert duplicate detected: {alert_hash}")
                    duplicates += 1
                    continue

                # Create alert
                alert = await self.alert_repo.create({
                    "alert_hash": alert_hash,
                    "source": source,
                    "source_id": source_id,
                    "severity": severity,
                    "status": AlertStatus.NEW,
                    "title": title,
                    "description": description,
                    "event_data": event_data,
                    "mitre_tactics": mitre_tactics,
                    "mitre_techniques": mitre_techniques,
                    "confidence": 50,  # Default confidence
                    "event_timestamp": event_timestamp,
                    "is_false_positive": False,
                    "organization_id": organization_id,
                })

                # Add MITRE mappings if provided
                if mitre_techniques:
                    for technique_id in mitre_techniques:
                        await self.mitre_repo.create({
                            "alert_id": alert.id,
                            "tactic": mitre_tactics[0] if mitre_tactics else "Unknown",
                            "technique_id": technique_id,
                            "technique_name": self._get_technique_name(technique_id),
                            "confidence": 70,
                            "organization_id": organization_id,
                        })

                ingested += 1
                logger.info(
                    f"Alert ingested: {alert.id}",
                    extra={
                        "alert_id": alert.id,
                        "source": source,
                        "severity": severity.value,
                    },
                )

            except Exception as e:
                errors += 1
                error_msg = f"Failed to ingest alert: {str(e)}"
                error_details.append(error_msg)
                logger.error(error_msg, exc_info=True)

        # Determine overall status
        processing_status = "completed" if errors == 0 else "partial_error"

        result = {
            "ingestion_id": ingestion_id,
            "total": len(alerts_data),
            "ingested": ingested,
            "duplicates": duplicates,
            "errors": errors,
            "processing_status": processing_status,
        }

        if error_details:
            result["error_details"] = error_details[:10]  # Return first 10 errors

        logger.info(
            f"Alert ingestion completed",
            extra={
                "ingestion_id": ingestion_id,
                "total": len(alerts_data),
                "ingested": ingested,
                "duplicates": duplicates,
                "errors": errors,
            },
        )

        return result

    async def update_alert_status(
        self,
        alert_id: int,
        new_status: AlertStatus,
        organization_id: int,
    ) -> Optional[Alert]:
        """
        Update alert status with validation.

        Args:
            alert_id: Alert ID
            new_status: New status
            organization_id: Organization ID for tenant isolation

        Returns:
            Updated alert or None if not found
        """
        # Validate status transition
        alert = await self.alert_repo.get_with_details(alert_id, organization_id)
        if not alert:
            return None

        # Normalize current status (handle String columns vs SQLEnum)
        current_status = alert.status
        if isinstance(current_status, str):
            try:
                current_status = AlertStatus(current_status.lower())
            except ValueError:
                raise ValueError(f"Invalid current alert status: {current_status}")

        # Allowed transitions
        valid_transitions = {
            AlertStatus.NEW: [AlertStatus.INVESTIGATING, AlertStatus.DISMISSED, AlertStatus.ESCALATED],
            AlertStatus.INVESTIGATING: [AlertStatus.DISMISSED, AlertStatus.ESCALATED, AlertStatus.RESOLVED],
            AlertStatus.DISMISSED: [AlertStatus.INVESTIGATING],  # Can reopen
            AlertStatus.ESCALATED: [AlertStatus.INVESTIGATING, AlertStatus.RESOLVED],
            AlertStatus.RESOLVED: [],  # Terminal state
        }

        if new_status not in valid_transitions.get(current_status, []):
            raise ValueError(
                f"Invalid status transition: {current_status.value} → {new_status.value}"
            )

        return await self.alert_repo.update_status(alert_id, new_status)

    async def add_note(
        self,
        alert_id: int,
        author_id: int,
        content: str,
        organization_id: int,
        note_type: str = "investigation",
    ) -> Optional[Alert]:
        """
        Add a note to an alert.

        Args:
            alert_id: Alert ID
            author_id: User ID of note author
            content: Note content
            organization_id: Organization ID for tenant isolation
            note_type: Type of note (investigation, technical, action)

        Returns:
            Updated alert
        """
        alert = await self.alert_repo.get_with_details(alert_id, organization_id)
        if not alert:
            return None

        # Create note
        await self.note_repo.create({
            "alert_id": alert_id,
            "author_id": author_id,
            "content": content,
            "note_type": note_type,
            "organization_id": organization_id,
        })

        logger.info(
            f"Note added to alert {alert_id}",
            extra={"alert_id": alert_id, "author_id": author_id},
        )

        return await self.alert_repo.get_with_details(alert_id, organization_id)

    async def mark_false_positive(
        self,
        alert_id: int,
        reason: str,
        organization_id: int,
        feedback: Optional[str] = None,
    ) -> Optional[Alert]:
        """
        Mark an alert as false positive.

        Args:
            alert_id: Alert ID
            reason: FP reason
            organization_id: Organization ID for tenant isolation
            feedback: Optional feedback for ML training

        Returns:
            Updated alert
        """
        # Verify alert belongs to the organization
        alert = await self.alert_repo.get_with_details(alert_id, organization_id)
        if not alert:
            return None

        return await self.alert_repo.mark_false_positive(alert_id, reason, feedback)

    async def get_alert_detail(self, alert_id: int, organization_id: int) -> Optional[Alert]:
        """
        Get alert with all related data.

        Args:
            alert_id: Alert ID
            organization_id: Organization ID for tenant isolation

        Returns:
            Alert with joined notes and MITRE mappings
        """
        return await self.alert_repo.get_with_details(alert_id, organization_id)

    async def get_alerts(
        self,
        organization_id: int,
        severity: Optional[str] = None,
        source: Optional[str] = None,
        status: Optional[str] = None,
        assigned_to: Optional[int] = None,
        page: int = 1,
        limit: int = 50,
    ) -> tuple[List[Alert], int]:
        """
        Get alerts with filtering.

        Args:
            organization_id: Organization ID for tenant isolation
            severity: Filter by severity
            source: Filter by source
            status: Filter by status
            assigned_to: Filter by assignee
            page: Page number
            limit: Items per page

        Returns:
            Tuple of (alerts, total_count)
        """
        severity_enum = self._parse_severity(severity) if severity else None
        status_enum = self._parse_status(status) if status else None

        return await self.alert_repo.list_alerts(
            organization_id=organization_id,
            severity=severity_enum,
            source=source,
            status=status_enum,
            assigned_to=assigned_to,
            page=page,
            limit=limit,
        )

    async def get_stats(self, organization_id: int) -> Dict[str, Any]:
        """Get alert statistics."""
        return await self.alert_repo.get_stats(organization_id)

    # Helper methods

    @staticmethod
    def _parse_severity(severity_str: Optional[str]) -> AlertSeverity:
        """Parse severity string to enum."""
        if not severity_str:
            return AlertSeverity.MEDIUM

        try:
            return AlertSeverity(severity_str.lower())
        except ValueError:
            logger.warning(f"Invalid severity: {severity_str}, using MEDIUM")
            return AlertSeverity.MEDIUM

    @staticmethod
    def _parse_status(status_str: Optional[str]) -> AlertStatus:
        """Parse status string to enum."""
        if not status_str:
            return AlertStatus.NEW

        try:
            return AlertStatus(status_str.lower())
        except ValueError:
            logger.warning(f"Invalid status: {status_str}, using NEW")
            return AlertStatus.NEW

    @staticmethod
    def _get_technique_name(technique_id: str) -> str:
        """
        Get MITRE technique name from ID.

        Looks up the technique in the built-in MITRE ATT&CK catalog
        (app/services/mitre_attack.py), which covers ~90 enterprise
        techniques across all tactics.

        Args:
            technique_id: MITRE technique ID (e.g., T1059.001)

        Returns:
            Technique name
        """
        # Real MITRE ATT&CK database lookup
        from app.services.mitre_attack import get_technique_name  # noqa: E402

        return get_technique_name(technique_id)
