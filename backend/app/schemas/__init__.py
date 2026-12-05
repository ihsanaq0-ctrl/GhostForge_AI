"""Pydantic schemas package."""

from app.schemas.user import (
    UserBase,
    UserCreate,
    UserUpdate,
    UserResponse,
    UserDetailResponse,
    UserListResponse,
)
from app.schemas.organization import (
    OrganizationBase,
    OrganizationCreate,
    OrganizationResponse,
    OrganizationDetailResponse,
    OrganizationMemberResponse,
    OrganizationMemberDetailResponse,
)
from app.schemas.role import (
    PermissionBase,
    PermissionCreate,
    PermissionResponse,
    RoleBase,
    RoleCreate,
    RoleResponse,
    RoleDetailResponse,
    OrganizationRoleResponse,
)
from app.schemas.team import (
    TeamBase,
    TeamCreate,
    TeamResponse,
    TeamDetailResponse,
    TeamMemberResponse,
    TeamMemberAddRequest,
)
from app.schemas.project import (
    ProjectBase,
    ProjectCreate,
    ProjectResponse,
    ProjectDetailResponse,
    EnvironmentBase,
    EnvironmentCreate,
    EnvironmentResponse,
)
from app.schemas.apikey import (
    APIKeyBase,
    APIKeyCreate,
    APIKeyResponse,
    APIKeyCreateResponse,
    APIKeyListResponse,
)
from app.schemas.auditlog import (
    AuditLogCreate,
    AuditLogResponse,
    AuditLogDetailResponse,
    AuditLogListResponse,
)
from app.schemas.auth import (
    LoginRequest,
    TokenPair,
    TokenResponse,
    RefreshTokenRequest,
    CurrentUserResponse,
)
from app.schemas.integration import (
    IntegrationInfo,
    IntegrationListResponse,
    IntegrationExecuteRequest,
    IntegrationExecuteResponse,
    IntegrationHealthResponse,
    NotificationRequest,
    NotificationResponse,
)
from app.schemas.agent import (
    AgentInfo,
    AgentListResponse,
    AgentExecuteRequest,
    AgentExecuteResponse,
    CollaborateRequest,
    CollaborateResponse,
    CollaborationStatusResponse,
    AgentResultResponse,
)
from app.schemas.alert import (
    AlertIngestRequest,
    AlertIngestRequestList,
    AlertIngestResponse,
    AlertDetailResponse,
    AlertListResponse,
    AlertListPaginatedResponse,
    AlertStatusUpdateRequest,
    AlertNoteAddRequest,
    AlertFalsePositiveRequest,
    AlertStatsResponse,
)
from app.schemas.red_team import (
    CampaignCreate,
    PayloadGenerate,
    C2ConfigCreate,
    PurpleTeamExerciseCreate,
)

__all__ = [
    # User schemas
    "UserBase",
    "UserCreate",
    "UserUpdate",
    "UserResponse",
    "UserDetailResponse",
    "UserListResponse",
    # Organization schemas
    "OrganizationBase",
    "OrganizationCreate",
    "OrganizationResponse",
    "OrganizationDetailResponse",
    "OrganizationMemberResponse",
    "OrganizationMemberDetailResponse",
    # Role schemas
    "PermissionBase",
    "PermissionCreate",
    "PermissionResponse",
    "RoleBase",
    "RoleCreate",
    "RoleResponse",
    "RoleDetailResponse",
    "OrganizationRoleResponse",
    # Team schemas
    "TeamBase",
    "TeamCreate",
    "TeamResponse",
    "TeamDetailResponse",
    "TeamMemberResponse",
    "TeamMemberAddRequest",
    # Project schemas
    "ProjectBase",
    "ProjectCreate",
    "ProjectResponse",
    "ProjectDetailResponse",
    "EnvironmentBase",
    "EnvironmentCreate",
    "EnvironmentResponse",
    # API Key schemas
    "APIKeyBase",
    "APIKeyCreate",
    "APIKeyResponse",
    "APIKeyCreateResponse",
    "APIKeyListResponse",
    # Audit Log schemas
    "AuditLogCreate",
    "AuditLogResponse",
    "AuditLogDetailResponse",
    "AuditLogListResponse",
    # Auth schemas
    "LoginRequest",
    "TokenPair",
    "TokenResponse",
    "RefreshTokenRequest",
    "CurrentUserResponse",
    # Agent schemas
    "AgentInfo",
    "AgentListResponse",
    "AgentExecuteRequest",
    "AgentExecuteResponse",
    "CollaborateRequest",
    "CollaborateResponse",
    "CollaborationStatusResponse",
    "AgentResultResponse",
    # Integration schemas
    "IntegrationInfo",
    "IntegrationListResponse",
    "IntegrationExecuteRequest",
    "IntegrationExecuteResponse",
    "IntegrationHealthResponse",
    "NotificationRequest",
    "NotificationResponse",
    # Alert schemas
    "AlertIngestRequest",
    "AlertIngestRequestList",
    "AlertIngestResponse",
    "AlertDetailResponse",
    "AlertListResponse",
    "AlertListPaginatedResponse",
    "AlertStatusUpdateRequest",
    "AlertNoteAddRequest",
    "AlertFalsePositiveRequest",
    "AlertStatsResponse",
    # Red Team schemas
    "CampaignCreate",
    "PayloadGenerate",
    "C2ConfigCreate",
    "PurpleTeamExerciseCreate",
]
