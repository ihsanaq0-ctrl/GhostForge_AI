"""IOC service for threat intelligence operations."""

import logging
import hashlib
from typing import List, Optional, Dict, Any, Tuple
from datetime import datetime, timezone
import uuid

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select as sql_select, func as sql_func

from app.core.config import settings
from app.core.field_encryption import encrypt_field, decrypt_field
from app.models.ioc import IOC, IOCRelationship, ThreatFeed, IOCType, IOCStatus, IOCSource
from app.repositories.ioc import IOCRepository, IOCRelationshipRepository, ThreatFeedRepository

logger = logging.getLogger(__name__)


def calculate_ioc_hash(ioc_type: str, ioc_value: str) -> str:
    """Calculate a deterministic hash for deduplication."""
    normalized = f"{ioc_type.lower()}:{ioc_value.lower().strip()}"
    return hashlib.sha256(normalized.encode()).hexdigest()


class IOCService:
    """Service for IOC management operations."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.ioc_repo = IOCRepository(session)
        self.rel_repo = IOCRelationshipRepository(session)
        self.feed_repo = ThreatFeedRepository(session)

    async def ingest_iocs(
        self,
        iocs_data: List[Dict[str, Any]],
        organization_id: int,
        source: IOCSource = IOCSource.MANUAL,
    ) -> Dict[str, Any]:
        """Bulk ingest IOCs with deduplication."""
        ingestion_id = str(uuid.uuid4())
        ingested = 0
        duplicates = 0
        errors = 0
        error_details = []

        for i, item in enumerate(iocs_data):
            try:
                # Parse type
                try:
                    ioc_type = IOCType(item["ioc_type"].lower().replace("-", "_"))
                except ValueError:
                    errors += 1
                    error_details.append(f"Row {i}: Invalid IOC type: {item['ioc_type']}")
                    continue

                ioc_value = item["ioc_value"].strip()
                if not ioc_value:
                    errors += 1
                    error_details.append(f"Row {i}: Empty IOC value")
                    continue

                # Dedup check (scoped to organization)
                ioc_hash = calculate_ioc_hash(ioc_type.value, ioc_value)
                existing = await self.ioc_repo.get_by_hash(ioc_hash, organization_id)
                if existing:
                    duplicates += 1
                    continue

                # Parse source
                source_str = item.get("source", source.value)
                try:
                    ioc_source = IOCSource(source_str.lower())
                except ValueError:
                    ioc_source = source

                # Create
                await self.ioc_repo.create({
                    "ioc_value": ioc_value,
                    "ioc_type": ioc_type,
                    "ioc_hash": ioc_hash,
                    "description": item.get("description"),
                    "threat_actor": item.get("threat_actor"),
                    "malware_family": item.get("malware_family"),
                    "confidence": min(max(item.get("confidence", 50), 0), 100),
                    "severity": item.get("severity", "medium").lower(),
                    "tlp_level": item.get("tlp_level", "amber").lower(),
                    "status": IOCStatus.NEW,
                    "source": ioc_source,
                    "source_ref": item.get("source_ref"),
                    "tags": item.get("tags", []),
                    "kill_chain_phase": item.get("kill_chain_phase"),
                    "first_seen": item.get("first_seen"),
                    "last_seen": item.get("last_seen"),
                    "related_alert_ids": [],
                    "organization_id": organization_id,
                })
                ingested += 1

            except Exception as e:
                errors += 1
                error_details.append(f"Row {i}: {str(e)}")

        status = "completed" if errors == 0 else "partial_error"
        return {
            "ingestion_id": ingestion_id,
            "total": len(iocs_data),
            "ingested": ingested,
            "duplicates": duplicates,
            "errors": errors,
            "processing_status": status,
            "error_details": error_details[:10],
        }

    async def get_ioc(self, ioc_id: int, organization_id: int) -> Optional[IOC]:
        """Get IOC with relationships."""
        return await self.ioc_repo.get_with_relationships(ioc_id, organization_id)

    async def lookup_ioc(self, value: str, organization_id: int) -> List[IOC]:
        """Quick lookup by IOC value."""
        return await self.ioc_repo.search_by_value(value, organization_id)

    async def list_iocs(
        self,
        organization_id: int,
        ioc_type: Optional[str] = None,
        severity: Optional[str] = None,
        status: Optional[str] = None,
        tlp_level: Optional[str] = None,
        threat_actor: Optional[str] = None,
        malware_family: Optional[str] = None,
        source: Optional[str] = None,
        search: Optional[str] = None,
        page: int = 1,
        limit: int = 50,
    ) -> Tuple[List[IOC], int]:
        """List IOCs with filters."""
        type_enum = IOCType(ioc_type.lower().replace("-", "_")) if ioc_type else None
        status_enum = IOCStatus(status.lower()) if status else None
        source_enum = IOCSource(source.lower()) if source else None

        return await self.ioc_repo.list_iocs(
            organization_id=organization_id,
            ioc_type=type_enum,
            severity=severity,
            status=status_enum,
            tlp_level=tlp_level,
            threat_actor=threat_actor,
            malware_family=malware_family,
            source=source_enum,
            search=search,
            page=page,
            limit=limit,
        )

    async def enrich_ioc(
        self,
        ioc_id: int,
        organization_id: int,
        enrichment_source: str = "auto",
        force: bool = False,
    ) -> Tuple[Optional[IOC], Optional[str]]:
        """Enrich an IOC with external threat intelligence."""
        ioc = await self.ioc_repo.get_with_relationships(ioc_id, organization_id)
        if not ioc:
            return None, "IOC not found"

        # Skip if already enriched and not forced
        if ioc.enrichment_data and not force:
            return ioc, None

        try:
            enrichment = await self._run_enrichment(ioc, enrichment_source)
            ioc.enrichment_data = enrichment.get("data", {})
            ioc.enrichment_source = enrichment.get("source_used", enrichment_source)
            ioc.last_enriched_at = datetime.now(timezone.utc).isoformat()
            if enrichment.get("configured", False):
                ioc.enrichment_error = None
                ioc.status = IOCStatus.ENRICHED
            else:
                ioc.enrichment_error = enrichment.get(
                    "message", "No configured threat-intelligence provider available."
                )
                ioc.status = IOCStatus.ACTIVE

            # Update metadata from enrichment
            if "country" in enrichment:
                ioc.country = enrichment["country"]
            if "asn_number" in enrichment:
                ioc.asn_number = enrichment["asn_number"]
            if "asn_name" in enrichment:
                ioc.asn_name = enrichment["asn_name"]
            if "tags" in enrichment and enrichment["tags"]:
                existing_tags = set(ioc.tags or [])
                existing_tags.update(enrichment["tags"])
                ioc.tags = list(existing_tags)

            self.session.add(ioc)
            await self.session.commit()

            logger.info(
                f"IOC {ioc_id} enriched via {enrichment_source}",
                extra={"ioc_id": ioc_id, "source": enrichment_source},
            )

            return await self.ioc_repo.get_with_relationships(ioc_id, organization_id), None

        except Exception as e:
            ioc.status = IOCStatus.ACTIVE
            ioc.enrichment_error = str(e)
            self.session.add(ioc)
            await self.session.commit()
            logger.error(f"Failed to enrich IOC {ioc_id}: {str(e)}", exc_info=True)
            return None, f"Enrichment failed: {str(e)}"

    async def correlate_ioc(
        self,
        organization_id: int,
        ioc_id: Optional[int] = None,
        ioc_value: Optional[str] = None,
        ioc_type: Optional[str] = None,
        relationship_types: Optional[List[str]] = None,
        min_confidence: float = 0.3,
    ) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        """Find correlated IOCs based on shared attributes."""
        if ioc_id:
            source = await self.ioc_repo.get_with_relationships(ioc_id, organization_id)
        elif ioc_value:
            results = await self.ioc_repo.search_by_value(ioc_value, organization_id)
            source = results[0] if results else None
        else:
            return None, "Must provide ioc_id or ioc_value"

        if not source:
            return None, "IOC not found"

        # Get existing relationships
        relationships = await self.rel_repo.get_relationships_for_ioc(source.id)

        # Find new correlations based on shared attributes
        new_correlations = await self._find_new_correlations(source, organization_id, relationship_types, min_confidence)

        # Create new relationship entries
        for target_ioc, rel_type, reason, conf in new_correlations:
            existing = await self.rel_repo.find_relationship(source.id, target_ioc.id)
            if not existing:
                await self.rel_repo.create({
                    "source_ioc_id": source.id,
                    "target_ioc_id": target_ioc.id,
                    "relationship_type": rel_type,
                    "confidence": conf,
                    "correlation_reason": reason,
                    "discovered_by": "correlation_engine",
                })

        # Refresh relationships (initialize lists and scope target lookups by org)
        related_iocs: List[IOC] = []
        rel_responses: List[Dict[str, Any]] = []
        source = await self.ioc_repo.get_with_relationships(source.id, organization_id)

        for rel in source.relationships:
            target = await self.ioc_repo.get_with_relationships(
                rel.target_ioc_id, organization_id
            )
            if target:
                related_iocs.append(target)
                rel_responses.append({
                    "id": rel.id,
                    "source_ioc_id": rel.source_ioc_id,
                    "target_ioc_id": rel.target_ioc_id,
                    "relationship_type": rel.relationship_type,
                    "confidence": rel.confidence,
                    "correlation_reason": rel.correlation_reason,
                    "discovered_by": rel.discovered_by,
                    "created_at": (
                        rel.created_at.isoformat()
                        if hasattr(rel.created_at, "isoformat")
                        else str(rel.created_at)
                    ),
                })

        logger.info(
            f"Correlation for IOC {source.id}: {len(related_iocs)} related IOCs",
            extra={"source_ioc_id": source.id, "count": len(related_iocs)},
        )

        return {
            "source_ioc": source,
            "related_iocs": related_iocs,
            "relationships": rel_responses,
            "total_related": len(related_iocs),
        }, None

    async def subscribe_feed(
        self,
        feed_data: Dict[str, Any],
        organization_id: int,
    ) -> Tuple[Optional[ThreatFeed], Optional[str]]:
        """Subscribe to a new threat feed.

        Passwords and API keys are encrypted at rest using the
        application SECRET_KEY before being stored in the database.
        """
        try:
            # Encrypt sensitive credentials at rest
            raw_password = feed_data.get("password")
            encrypted_password = encrypt_field(raw_password, settings.SECRET_KEY) if raw_password else None

            raw_api_key = feed_data.get("api_key")
            encrypted_api_key = encrypt_field(raw_api_key, settings.SECRET_KEY) if raw_api_key else None

            feed = await self.feed_repo.create({
                "name": feed_data["name"],
                "description": feed_data.get("description"),
                "feed_type": feed_data["feed_type"],
                "url": feed_data["url"],
                "api_key": encrypted_api_key,
                "username": feed_data.get("username"),
                "password_encrypted": encrypted_password,
                "poll_interval_minutes": feed_data.get("poll_interval_minutes", 60),
                "filter_tlp_max": feed_data.get("filter_tlp_max", "red"),
                "filter_types": feed_data.get("filter_types"),
                "is_active": True,
                "organization_id": organization_id,
            })
            logger.info(f"Threat feed subscribed: {feed.id} - {feed.name}")
            return feed, None
        except Exception as e:
            logger.error(f"Failed to subscribe to feed: {str(e)}", exc_info=True)
            return None, str(e)

    async def get_feeds(self, organization_id: int) -> List[ThreatFeed]:
        """List subscribed threat feeds with decrypted in-memory credentials.

        Detaches ORM objects from the SQLAlchemy session before assigning
        plaintext secrets so a subsequent flush/commit cannot overwrite encrypted
        ciphertext in the database.
        """
        feeds = await self.feed_repo.list_active_feeds(organization_id)
        from app.core.config import settings
        for feed in feeds:
            try:
                self.session.expunge(feed)
            except Exception:
                pass
            if feed.api_key:
                feed.api_key = decrypt_field(feed.api_key, settings.SECRET_KEY) or feed.api_key
            if feed.password_encrypted:
                feed.password_encrypted = decrypt_field(feed.password_encrypted, settings.SECRET_KEY) or feed.password_encrypted
        return feeds

    async def get_stats(self, organization_id: int) -> Dict[str, Any]:
        """Get IOC statistics."""
        stats = await self.ioc_repo.get_stats(organization_id)
        stats["active_feeds"] = await self.feed_repo.get_active_feed_count(organization_id)
        # Total correlations scoped to organization
        result = await self.session.execute(
            sql_select(sql_func.count(IOCRelationship.id))
            .join(IOC, IOC.id == IOCRelationship.source_ioc_id)
            .where(
                IOCRelationship.deleted_at.is_(None),
                IOC.deleted_at.is_(None),
                IOC.organization_id == organization_id,
            )
        )
        stats["total_correlations"] = result.scalar() or 0

        return stats

    # Private helpers

    async def _run_enrichment(self, ioc: IOC, source: str) -> Dict[str, Any]:
        """Query configured threat-intelligence tools via ToolRegistry.

        Returns an honest unavailable response (never fabricated mock data)
        when no configured provider is available or returns a match.
        """
        from app.tools.base.models import ToolExecutionRequest
        from app.tools.registry.registry import ToolRegistry

        now_iso = datetime.now(timezone.utc).isoformat()
        enrichment: Dict[str, Any] = {
            "configured": False,
            "source_used": source,
            "message": "No configured threat-intelligence provider available.",
            "data": {
                "source": source,
                "configured": False,
                "status": "unavailable",
                "reputation": "unknown",
                "reports": [],
                "related_domains": [],
                "last_analysis": now_iso,
            },
        }

        try:
            registry = await ToolRegistry.get_instance()
        except Exception as e:
            enrichment["message"] = f"ToolRegistry unavailable: {e}"
            return enrichment

        src_lower = (source or "auto").strip().lower()
        candidates: List[tuple[str, str, Dict[str, Any]]] = []
        ioc_type_val = ioc.ioc_type.value if hasattr(ioc.ioc_type, "value") else str(ioc.ioc_type)

        if src_lower in ("auto", "abuseipdb") and ioc.ioc_type in (IOCType.IPV4, IOCType.IPV6):
            candidates.append(("abuseipdb", "check_ip", {"ip": ioc.ioc_value}))
        if src_lower in ("auto", "otx", "alienvault"):
            candidates.append(("otx", "lookup_ioc", {"value": ioc.ioc_value, "type": ioc_type_val}))
        if src_lower in ("auto", "misp"):
            candidates.append(("misp", "lookup_ioc", {"value": ioc.ioc_value, "type": ioc_type_val}))

        reports: List[Dict[str, Any]] = []
        tags: set[str] = set()
        used_sources: List[str] = []

        for tool_name, action, params in candidates:
            try:
                tool = await registry.get_tool_by_name(tool_name)
                if not getattr(tool, "_config_ok", True):
                    continue
                req = ToolExecutionRequest(
                    tool_name=tool_name,
                    action=action,
                    parameters=params,
                )
                result = await tool.execute(req)
                status_val = result.status.value if hasattr(result.status, "value") else str(result.status)
                if status_val != "success":
                    continue
                norm = result.normalized_output or {}
                used_sources.append(tool_name)
                reports.append({"source": tool_name, "output": norm})
                if isinstance(norm, dict):
                    if norm.get("country") and "country" not in enrichment:
                        enrichment["country"] = norm["country"]
                    if norm.get("asn_number") and "asn_number" not in enrichment:
                        enrichment["asn_number"] = norm["asn_number"]
                    if norm.get("asn_name") and "asn_name" not in enrichment:
                        enrichment["asn_name"] = norm["asn_name"]
                    if isinstance(norm.get("tags"), list):
                        tags.update(str(t) for t in norm["tags"])
                    score = norm.get("abuseConfidenceScore") or norm.get("score")
                    if isinstance(score, (int, float)) and score >= 50:
                        enrichment["data"]["reputation"] = "malicious"
                    elif isinstance(score, (int, float)) and score > 0 and enrichment["data"]["reputation"] == "unknown":
                        enrichment["data"]["reputation"] = "suspicious"
            except Exception as e:
                logger.debug(f"IOC enrichment tool '{tool_name}' skipped: {e}")

        if used_sources:
            enrichment["configured"] = True
            enrichment["source_used"] = ",".join(used_sources)
            enrichment["message"] = None
            enrichment["data"].update({
                "source": ",".join(used_sources),
                "configured": True,
                "status": "enriched",
                "reports": reports,
            })
            if tags:
                enrichment["tags"] = sorted(tags)

        return enrichment

    async def _find_new_correlations(
        self,
        source: IOC,
        organization_id: int,
        relationship_types: Optional[List[str]] = None,
        min_confidence: float = 0.3,
    ) -> List[Tuple[IOC, str, str, float]]:
        """Find new correlations based on shared attributes."""
        correlations = []

        # Correlation by threat actor
        if source.threat_actor:
            related_iocs, _ = await self.ioc_repo.list_iocs(
                organization_id=organization_id,
                threat_actor=source.threat_actor,
                page=1, limit=100,
            )
            for ioc in related_iocs:
                if ioc.id != source.id:
                    correlations.append((
                        ioc, "same_actor",
                        f"Same threat actor: {source.threat_actor}",
                        0.8,
                    ))

        # Correlation by malware family
        if source.malware_family:
            related_iocs, _ = await self.ioc_repo.list_iocs(
                organization_id=organization_id,
                malware_family=source.malware_family,
                page=1, limit=100,
            )
            for ioc in related_iocs:
                if ioc.id != source.id and not any(c[0].id == ioc.id for c in correlations):
                    correlations.append((
                        ioc, "same_malware",
                        f"Same malware family: {source.malware_family}",
                        0.75,
                    ))

        # Deduplicate by target IOC id
        seen = set()
        unique = []
        for target, rtype, reason, conf in correlations:
            if target.id not in seen:
                seen.add(target.id)
                unique.append((target, rtype, reason, conf))

        return unique
