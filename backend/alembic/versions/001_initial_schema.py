"""Initial database schema - all Phase 1 models.

Revision ID: 001
Revises:
Create Date: 2026-06-30
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ---------- Core ----------
    op.create_table("users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("username", sa.String(255), nullable=False),
        sa.Column("full_name", sa.String(255), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("is_verified", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("is_superuser", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("mfa_enabled", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("mfa_secret", sa.String(255), nullable=True),
        sa.Column("last_login_at", sa.String(255), nullable=True),
        sa.Column("last_login_ip", sa.String(45), nullable=True),
        sa.Column("failed_login_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("locked_until", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_user_email_active", "users", ["email", "is_active"])
    op.create_index("idx_user_username_active", "users", ["username", "is_active"])
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_id", "users", ["id"])
    op.create_index("ix_users_is_active", "users", ["is_active"])
    op.create_index("ix_users_is_superuser", "users", ["is_superuser"])
    op.create_index("ix_users_username", "users", ["username"], unique=True)

    op.create_table("organizations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("slug", sa.String(255), nullable=False),
        sa.Column("description", sa.String(1000), nullable=True),
        sa.Column("logo_url", sa.String(255), nullable=True),
        sa.Column("website", sa.String(255), nullable=True),
        sa.Column("max_users", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("max_teams", sa.Integer(), nullable=False, server_default="50"),
        sa.Column("max_projects", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("max_api_keys", sa.Integer(), nullable=False, server_default="1000"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_organization_name", "organizations", ["name"])
    op.create_index("ix_organizations_id", "organizations", ["id"])
    op.create_index("ix_organizations_slug", "organizations", ["slug"], unique=True)
    op.create_index("idx_organization_slug_active", "organizations", ["slug", "deleted_at"])

    # ---------- Roles & Permissions ----------
    op.create_table("permissions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.String(1000), nullable=False),
        sa.Column("resource", sa.String(100), nullable=False),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_permissions_id", "permissions", ["id"])
    op.create_index("ix_permissions_name", "permissions", ["name"], unique=True)
    op.create_index("idx_permission_resource_action", "permissions", ["resource", "action"], unique=True)

    op.create_table("roles",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.String(1000), nullable=False),
        sa.Column("is_system", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_roles_id", "roles", ["id"])
    op.create_index("ix_roles_name", "roles", ["name"], unique=True)

    op.create_table("role_permission_associations",
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("permission_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["permission_id"], ["permissions.id"],),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"],),
        sa.PrimaryKeyConstraint("role_id", "permission_id"),
    )

    op.create_table("organization_roles",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.String(1000), nullable=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"],),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"],),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_org_role_org_id", "organization_roles", ["organization_id"])
    op.create_index("idx_org_role_organization_role", "organization_roles", ["organization_id", "role_id"], unique=True)
    op.create_index("ix_organization_roles_id", "organization_roles", ["id"])
    op.create_index("ix_organization_roles_organization_id", "organization_roles", ["organization_id"])
    op.create_index("ix_organization_roles_role_id", "organization_roles", ["role_id"])

    # ---------- Teams ----------
    op.create_table("teams",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("slug", sa.String(255), nullable=False),
        sa.Column("description", sa.String(1000), nullable=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("max_members", sa.Integer(), nullable=False, server_default="50"),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"],),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_team_org_slug", "teams", ["organization_id", "slug"], unique=True)
    op.create_index("idx_team_organization", "teams", ["organization_id"])
    op.create_index("ix_teams_id", "teams", ["id"])
    op.create_index("ix_teams_name", "teams", ["name"])

    op.create_table("team_members",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("team_id", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(50), nullable=False, server_default="member"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["team_id"], ["teams.id"],),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"],),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_team_member_team", "team_members", ["team_id"])
    op.create_index("idx_team_member_user_team", "team_members", ["user_id", "team_id"], unique=True)
    op.create_index("ix_team_members_team_id", "team_members", ["team_id"])

    # ---------- Organization Members ----------
    op.create_table("organization_members",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("role_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"],),
        sa.ForeignKeyConstraint(["role_id"], ["organization_roles.id"],),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"],),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_org_member_org", "organization_members", ["organization_id"])
    op.create_index("idx_org_member_user_org", "organization_members", ["user_id", "organization_id"], unique=True)

    # ---------- Projects ----------
    op.create_table("projects",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("slug", sa.String(255), nullable=False),
        sa.Column("description", sa.String(1000), nullable=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("team_id", sa.Integer(), nullable=True),
        sa.Column("project_type", sa.String(50), nullable=False, server_default="purple_team"),
        sa.Column("status", sa.String(50), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"],),
        sa.ForeignKeyConstraint(["team_id"], ["teams.id"],),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_project_org_slug", "projects", ["organization_id", "slug"], unique=True)
    op.create_index("idx_project_organization", "projects", ["organization_id"])
    op.create_index("idx_project_status", "projects", ["status"])
    op.create_index("idx_project_team", "projects", ["team_id"])

    op.create_table("environments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("slug", sa.String(255), nullable=False),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("environment_type", sa.String(50), nullable=False, server_default="development"),
        sa.Column("config_data", sa.String(5000), nullable=True),
        sa.Column("secrets_encrypted", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"],),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_environment_project_slug", "environments", ["project_id", "slug"], unique=True)
    op.create_index("idx_environment_project", "environments", ["project_id"])
    op.create_index("idx_environment_type", "environments", ["environment_type"])

    # ---------- API Keys ----------
    op.create_table("api_keys",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("key_hash", sa.String(255), nullable=False),
        sa.Column("key_prefix", sa.String(10), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("scopes", sa.String(1000), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("expires_at", sa.String(255), nullable=True),
        sa.Column("last_used_at", sa.String(255), nullable=True),
        sa.Column("last_used_ip", sa.String(45), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"],),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_api_key_prefix", "api_keys", ["key_prefix"])
    op.create_index("idx_api_key_user_active", "api_keys", ["user_id", "is_active"])
    op.create_index("ix_api_keys_key_hash", "api_keys", ["key_hash"], unique=True)

    # ---------- Token Blacklist ----------
    op.create_table("token_blacklist",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("token_hash", sa.String(255), nullable=False),
        sa.Column("token_type", sa.String(20), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("reason", sa.String(50), nullable=True),
        sa.Column("expires_at", sa.String(255), nullable=False),
        sa.Column("revoked_at", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_token_blacklist_id", "token_blacklist", ["id"])
    op.create_index("ix_token_blacklist_token_hash", "token_blacklist", ["token_hash"])
    op.create_index("ix_token_blacklist_user_id", "token_blacklist", ["user_id"])

    # ---------- Audit Logs ----------
    op.create_table("audit_logs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("organization_id", sa.Integer(), nullable=True),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("resource_type", sa.String(100), nullable=False),
        sa.Column("resource_id", sa.Integer(), nullable=True),
        sa.Column("old_value", sa.String(5000), nullable=True),
        sa.Column("new_value", sa.String(5000), nullable=True),
        sa.Column("status", sa.String(50), nullable=False, server_default="success"),
        sa.Column("error_message", sa.String(1000), nullable=True),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.Column("user_agent", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"],),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"],),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_audit_log_action_timestamp", "audit_logs", ["action", "created_at"])
    op.create_index("idx_audit_log_organization", "audit_logs", ["organization_id"])
    op.create_index("idx_audit_log_resource_type", "audit_logs", ["resource_type", "resource_id"])
    op.create_index("idx_audit_log_user_organization", "audit_logs", ["user_id", "organization_id"])

    # ---------- Phase 1.2: Alerts ----------
    op.create_table("alerts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("alert_hash", sa.String(255), nullable=False),
        sa.Column("source", sa.String(100), nullable=False),
        sa.Column("source_id", sa.String(255), nullable=True),
        sa.Column("severity", sa.String(20), nullable=False, server_default="medium"),
        sa.Column("status", sa.String(20), nullable=False, server_default="new"),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("description", sa.String(2000), nullable=True),
        sa.Column("event_data", postgresql.JSON(), nullable=False, server_default="{}"),
        sa.Column("mitre_tactics", postgresql.JSON(), nullable=True),
        sa.Column("mitre_techniques", postgresql.JSON(), nullable=True),
        sa.Column("assigned_to", sa.Integer(), nullable=True),
        sa.Column("case_id", sa.Integer(), nullable=True),
        sa.Column("confidence", sa.Integer(), nullable=False, server_default="50"),
        sa.Column("is_false_positive", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("fp_reason", sa.String(255), nullable=True),
        sa.Column("fp_feedback", sa.String(1000), nullable=True),
        sa.Column("event_timestamp", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_alert_assigned_case", "alerts", ["assigned_to", "case_id"])
    op.create_index("idx_alert_fp", "alerts", ["is_false_positive", "created_at"])
    op.create_index("idx_alert_severity_status", "alerts", ["severity", "status"])
    op.create_index("idx_alert_source_timestamp", "alerts", ["source", "event_timestamp"])
    op.create_index("ix_alerts_alert_hash", "alerts", ["alert_hash"])
    op.create_index("ix_alerts_assigned_to", "alerts", ["assigned_to"])
    op.create_index("ix_alerts_case_id", "alerts", ["case_id"])
    op.create_index("ix_alerts_id", "alerts", ["id"])
    op.create_index("ix_alerts_is_false_positive", "alerts", ["is_false_positive"])
    op.create_index("ix_alerts_severity", "alerts", ["severity"])
    op.create_index("ix_alerts_source", "alerts", ["source"])
    op.create_index("ix_alerts_status", "alerts", ["status"])
    op.create_index("ix_alerts_event_timestamp", "alerts", ["event_timestamp"])

    op.create_table("alert_notes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("alert_id", sa.Integer(), nullable=False),
        sa.Column("author_id", sa.Integer(), nullable=False),
        sa.Column("content", sa.String(2000), nullable=False),
        sa.Column("note_type", sa.String(50), nullable=False, server_default="investigation"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["alert_id"], ["alerts.id"],),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_alert_note_alert", "alert_notes", ["alert_id", "created_at"])
    op.create_index("idx_alert_note_author", "alert_notes", ["author_id"])

    op.create_table("alert_mitre_mappings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("alert_id", sa.Integer(), nullable=False),
        sa.Column("tactic", sa.String(100), nullable=False),
        sa.Column("technique_id", sa.String(20), nullable=False),
        sa.Column("technique_name", sa.String(255), nullable=False),
        sa.Column("confidence", sa.Integer(), nullable=False, server_default="50"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["alert_id"], ["alerts.id"],),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_mitre_alert_tactic", "alert_mitre_mappings", ["alert_id", "tactic"])
    op.create_index("idx_mitre_technique", "alert_mitre_mappings", ["technique_id"])

    # ---------- Phase 1.3: Cases ----------
    op.create_table("cases",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="new"),
        sa.Column("severity", sa.String(20), nullable=False, server_default="medium"),
        sa.Column("assigned_to", sa.Integer(), nullable=True),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=True),
        sa.Column("mitre_tactics", postgresql.JSON(), nullable=True),
        sa.Column("mitre_techniques", postgresql.JSON(), nullable=True),
        sa.Column("threat_actors", postgresql.JSON(), nullable=True),
        sa.Column("ioc_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["assigned_to"], ["users.id"],),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"],),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"],),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_case_assigned_org", "cases", ["assigned_to", "organization_id"])
    op.create_index("idx_case_created_by", "cases", ["created_by"])
    op.create_index("idx_case_status_severity", "cases", ["status", "severity"])

    op.create_table("case_alerts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("alert_id", sa.Integer(), nullable=False),
        sa.Column("link_reason", sa.String(500), nullable=True),
        sa.Column("linked_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["alert_id"], ["alerts.id"],),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"],),
        sa.ForeignKeyConstraint(["linked_by"], ["users.id"],),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_case_alert_unique", "case_alerts", ["case_id", "alert_id"], unique=True)

    op.create_table("case_notes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("author_id", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("note_type", sa.String(50), nullable=False, server_default="investigation"),
        sa.Column("is_internal", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["author_id"], ["users.id"],),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"],),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_case_note_case_author", "case_notes", ["case_id", "author_id"])

    op.create_table("case_timeline",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("actor_id", sa.Integer(), nullable=True),
        sa.Column("action", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("entry_type", sa.String(50), nullable=False, server_default="system"),
        sa.Column("related_entity_type", sa.String(50), nullable=True),
        sa.Column("related_entity_id", sa.Integer(), nullable=True),
        sa.Column("metadata_json", postgresql.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"],),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"],),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_timeline_case_action", "case_timeline", ["case_id", "action"])
    op.create_index("idx_timeline_case_type", "case_timeline", ["case_id", "entry_type"])

    op.create_table("case_evidence",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("uploaded_by", sa.Integer(), nullable=False),
        sa.Column("file_name", sa.String(500), nullable=False),
        sa.Column("file_path", sa.String(1000), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("mime_type", sa.String(100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("evidence_type", sa.String(50), nullable=False, server_default="file"),
        sa.Column("hash_sha256", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"],),
        sa.ForeignKeyConstraint(["uploaded_by"], ["users.id"],),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_evidence_case", "case_evidence", ["case_id"])
    op.create_index("idx_evidence_type", "case_evidence", ["evidence_type"])

    # ---------- Phase 1.4: IOCs ----------
    op.create_table("iocs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("ioc_value", sa.String(1000), nullable=False),
        sa.Column("ioc_type", sa.String(50), nullable=False),
        sa.Column("ioc_hash", sa.String(64), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("threat_actor", sa.String(500), nullable=True),
        sa.Column("malware_family", sa.String(500), nullable=True),
        sa.Column("confidence", sa.Integer(), nullable=False, server_default="50"),
        sa.Column("severity", sa.String(50), nullable=False, server_default="medium"),
        sa.Column("tlp_level", sa.String(10), nullable=False, server_default="amber"),
        sa.Column("status", sa.String(20), nullable=False, server_default="new"),
        sa.Column("source", sa.String(50), nullable=False, server_default="manual"),
        sa.Column("source_ref", sa.String(500), nullable=True),
        sa.Column("tags", postgresql.JSON(), nullable=True),
        sa.Column("kill_chain_phase", sa.String(100), nullable=True),
        sa.Column("enrichment_data", postgresql.JSON(), nullable=True),
        sa.Column("enrichment_source", sa.String(100), nullable=True),
        sa.Column("enrichment_error", sa.String(500), nullable=True),
        sa.Column("last_enriched_at", sa.String(255), nullable=True),
        sa.Column("first_seen", sa.String(255), nullable=True),
        sa.Column("last_seen", sa.String(255), nullable=True),
        sa.Column("related_alert_ids", postgresql.JSON(), nullable=True),
        sa.Column("country", sa.String(100), nullable=True),
        sa.Column("asn_number", sa.Integer(), nullable=True),
        sa.Column("asn_name", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_ioc_malware", "iocs", ["malware_family"])
    op.create_index("idx_ioc_severity_confidence", "iocs", ["severity", "confidence"])
    op.create_index("idx_ioc_status_type", "iocs", ["status", "ioc_type"])
    op.create_index("idx_ioc_threat_actor", "iocs", ["threat_actor"])
    op.create_index("idx_ioc_type_value", "iocs", ["ioc_type", "ioc_value"])
    op.create_index("ix_iocs_ioc_hash", "iocs", ["ioc_hash"], unique=True)
    op.create_index("ix_iocs_ioc_value", "iocs", ["ioc_value"])

    op.create_table("ioc_relationships",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("source_ioc_id", sa.Integer(), nullable=False),
        sa.Column("target_ioc_id", sa.Integer(), nullable=False),
        sa.Column("relationship_type", sa.String(50), nullable=False, server_default="related"),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0.5"),
        sa.Column("correlation_reason", sa.String(500), nullable=True),
        sa.Column("discovered_by", sa.String(100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["source_ioc_id"], ["iocs.id"],),
        sa.ForeignKeyConstraint(["target_ioc_id"], ["iocs.id"],),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_ioc_rel_pair", "ioc_relationships", ["source_ioc_id", "target_ioc_id"], unique=True)

    op.create_table("threat_feeds",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("feed_type", sa.String(50), nullable=False),
        sa.Column("url", sa.String(1000), nullable=False),
        sa.Column("api_key", sa.String(500), nullable=True),
        sa.Column("username", sa.String(255), nullable=True),
        sa.Column("password_encrypted", sa.String(500), nullable=True),
        sa.Column("poll_interval_minutes", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("last_polled_at", sa.String(255), nullable=True),
        sa.Column("next_poll_at", sa.String(255), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("filter_tlp_max", sa.String(10), nullable=False, server_default="red"),
        sa.Column("filter_types", postgresql.JSON(), nullable=True),
        sa.Column("total_ingested", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_ingested_at", sa.String(255), nullable=True),
        sa.Column("error_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_feed_active_type", "threat_feeds", ["is_active", "feed_type"])

    # ---------- Phase 1.5: Approvals ----------
    op.create_table("approval_workflows",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("action_type", sa.String(50), nullable=False),
        sa.Column("required_votes", sa.Integer(), nullable=False),
        sa.Column("required_roles", postgresql.JSON(), nullable=False),
        sa.Column("allow_self_approval", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("auto_expire_hours", sa.Integer(), nullable=False, server_default="48"),
        sa.Column("escalation_role", sa.String(100), nullable=True),
        sa.Column("escalation_hours", sa.Integer(), nullable=False, server_default="24"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_approval_workflows_action_type", "approval_workflows", ["action_type"])
    op.create_index("ix_approval_workflows_name", "approval_workflows", ["name"], unique=True)

    op.create_table("approval_requests",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("action_type", sa.String(50), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("requested_by", sa.Integer(), nullable=False),
        sa.Column("workflow_id", sa.Integer(), nullable=True),
        sa.Column("target_type", sa.String(100), nullable=True),
        sa.Column("target_id", sa.Integer(), nullable=True),
        sa.Column("context_data", postgresql.JSON(), nullable=True),
        sa.Column("risk_justification", sa.Text(), nullable=True),
        sa.Column("required_votes", sa.Integer(), nullable=False),
        sa.Column("required_roles", postgresql.JSON(), nullable=False, server_default="[]"),
        sa.Column("approved_votes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("denied_votes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("expires_at", sa.String(255), nullable=True),
        sa.Column("decided_at", sa.String(255), nullable=True),
        sa.Column("decided_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["decided_by"], ["users.id"],),
        sa.ForeignKeyConstraint(["requested_by"], ["users.id"],),
        sa.ForeignKeyConstraint(["workflow_id"], ["approval_workflows.id"],),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_approval_expires", "approval_requests", ["expires_at", "status"])
    op.create_index("idx_approval_requestor", "approval_requests", ["requested_by", "status"])
    op.create_index("idx_approval_status_type", "approval_requests", ["status", "action_type"])
    op.create_index("idx_approval_target", "approval_requests", ["target_type", "target_id"])

    op.create_table("approval_votes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("approval_request_id", sa.Integer(), nullable=False),
        sa.Column("voter_id", sa.Integer(), nullable=False),
        sa.Column("vote", sa.String(10), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("voter_role", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["approval_request_id"], ["approval_requests.id"],),
        sa.ForeignKeyConstraint(["voter_id"], ["users.id"],),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_vote_unique", "approval_votes", ["approval_request_id", "voter_id"], unique=True)


def downgrade() -> None:
    op.drop_table("approval_votes")
    op.drop_table("approval_requests")
    op.drop_table("approval_workflows")
    op.drop_table("threat_feeds")
    op.drop_table("ioc_relationships")
    op.drop_table("iocs")
    op.drop_table("case_evidence")
    op.drop_table("case_timeline")
    op.drop_table("case_notes")
    op.drop_table("case_alerts")
    op.drop_table("cases")
    op.drop_table("alert_mitre_mappings")
    op.drop_table("alert_notes")
    op.drop_table("alerts")
    op.drop_table("audit_logs")
    op.drop_table("token_blacklist")
    op.drop_table("api_keys")
    op.drop_table("environments")
    op.drop_table("projects")
    op.drop_table("organization_members")
    op.drop_table("team_members")
    op.drop_table("teams")
    op.drop_table("organization_roles")
    op.drop_table("role_permission_associations")
    op.drop_table("roles")
    op.drop_table("permissions")
    op.drop_table("organizations")
    op.drop_table("users")
