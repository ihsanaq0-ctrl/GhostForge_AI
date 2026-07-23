"""Multi-tenant data isolation utilities.

Provides helper functions to scope database queries to the current
organization. All data-accessing endpoints should use these to prevent
cross-tenant data leakage.

Current state:
- Case model has `organization_id` → ✅ Scoped in repository
- Alert model MISSING `organization_id` → Add via Alembic migration
- IOC model MISSING `organization_id` → Add via Alembic migration
- Approval model → Check before wiring

Future work:
1. Add `organization_id` column to alerts + iocs tables
2. Update all GET/list endpoints to filter by org_id
3. Update all CREATE endpoints to stamp org_id from auth context
4. Add index on (organization_id, created_at) for common query pattern
"""

import logging
from typing import Any, Dict, Optional

from sqlalchemy import Select

logger = logging.getLogger("ghostforge.tenant")


def scope_to_org(
    query: Select,
    org_id: Optional[int],
    model_class: Any,
) -> Select:
    """Scope a SQLAlchemy query to the current organization.

    Args:
        query: The SQLAlchemy Select statement.
        org_id: Organization ID from auth context. If None, no scoping (superuser).
        model_class: The model class that has an organization_id column.

    Returns:
        The scoped query if org_id is set, or the original query for superusers.
    """
    if org_id is None:
        return query
    return query.where(model_class.organization_id == org_id)


def stamp_org_payload(
    payload: Dict[str, Any],
    org_id: Optional[int],
) -> Dict[str, Any]:
    """Add organization_id to a create payload if not already set.

    Args:
        payload: The create/insert payload dict.
        org_id: Organization ID from auth context.

    Returns:
        The payload with organization_id set.
    """
    if org_id is not None and "organization_id" not in payload:
        payload["organization_id"] = org_id
    return payload
