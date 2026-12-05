"""FastAPI dependencies package."""

from app.dependencies.auth import (
    AuthContext,
    get_current_user,
    get_current_organization,
    require_permission,
    require_org_access,
    require_org_admin,
    require_path_org_access,
    require_path_org_admin,
    get_auth_context,
    resolve_org_scope,
)
from app.dependencies.database import get_db, AsyncSessionLocal, engine
from app.dependencies.orchestrator import get_orchestrator
from app.dependencies.memory import get_memory_manager
from app.dependencies.learning import get_experience_store, get_feedback_service

__all__ = [
    "AuthContext",
    "get_current_user",
    "get_current_organization",
    "require_permission",
    "require_org_access",
    "require_org_admin",
    "require_path_org_access",
    "require_path_org_admin",
    "get_auth_context",
    "resolve_org_scope",
    "get_db",
    "AsyncSessionLocal",
    "engine",
    "get_orchestrator",
    "get_memory_manager",
    "get_experience_store",
    "get_feedback_service",
]
