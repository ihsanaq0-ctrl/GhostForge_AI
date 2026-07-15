"""Audit logging utilities and decorators."""

import logging
from typing import Optional, Any, Callable
from functools import wraps
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog
from app.repositories.base import BaseRepository

logger = logging.getLogger(__name__)


class AuditLogRepository(BaseRepository[AuditLog]):
    """Repository for AuditLog model."""

    def __init__(self, session: AsyncSession):
        """Initialize AuditLogRepository."""
        super().__init__(session, AuditLog)


async def create_audit_log(
    session: AsyncSession,
    action: str,
    resource_type: str,
    resource_id: Optional[int] = None,
    user_id: Optional[int] = None,
    organization_id: Optional[int] = None,
    old_value: Optional[str] = None,
    new_value: Optional[str] = None,
    status: str = "success",
    error_message: Optional[str] = None,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> AuditLog:
    """
    Create an audit log entry.

    Args:
        session: Database session
        action: Action name (e.g., "user_login", "role_created")
        resource_type: Type of resource affected (e.g., "User", "Organization")
        resource_id: ID of resource affected
        user_id: User who performed action
        organization_id: Organization context
        old_value: Previous value (for updates)
        new_value: New value (for updates)
        status: Status (success/failure)
        error_message: Error message if failed
        ip_address: Request IP address
        user_agent: Request user agent

    Returns:
        Created AuditLog
    """
    repo = AuditLogRepository(session)
    return await repo.create({
        "action": action,
        "resource_type": resource_type,
        "resource_id": resource_id,
        "user_id": user_id,
        "organization_id": organization_id,
        "old_value": old_value,
        "new_value": new_value,
        "status": status,
        "error_message": error_message,
        "ip_address": ip_address,
        "user_agent": user_agent,
    })


def audit_action(action: str, resource_type: str):
    """
    Decorator to automatically create audit logs for actions.

    Args:
        action: Action name
        resource_type: Resource type

    Returns:
        Decorated function
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> Any:
            try:
                result = await func(*args, **kwargs)

                # Extract context from kwargs
                session = kwargs.get("db")
                user_id = kwargs.get("user_id")
                organization_id = kwargs.get("organization_id")
                resource_id = kwargs.get("resource_id")

                if session:
                    await create_audit_log(
                        session=session,
                        action=action,
                        resource_type=resource_type,
                        resource_id=resource_id,
                        user_id=user_id,
                        organization_id=organization_id,
                        new_value=str(result)[:5000] if result else None,
                        status="success",
                    )

                return result
            except Exception as e:
                # Log failure
                session = kwargs.get("db")
                if session:
                    await create_audit_log(
                        session=session,
                        action=action,
                        resource_type=resource_type,
                        user_id=kwargs.get("user_id"),
                        organization_id=kwargs.get("organization_id"),
                        resource_id=kwargs.get("resource_id"),
                        status="failure",
                        error_message=str(e)[:1000],
                    )
                raise

        return wrapper

    return decorator
