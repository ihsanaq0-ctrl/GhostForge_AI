"""Reconcile Alembic schema with all SQLAlchemy ORM models.

Adds missing columns and tables created in Phases 2-4 so `alembic upgrade head`
produces a complete schema matching `Base.metadata` without needing runtime DDL:
- `users`: `tokens_valid_after`, normalized `locked_until`
- `token_blacklist`: nullable `token_hash`, widened `token_type`/`reason`, unique `jti`
- `rules_of_engagement`: `action_classes`, `valid_from`, `valid_until`, `created_by`,
  `description`, `scope_hash`
- `approval_requests`: `scope_hash`, `tool_name`, `tool_action`, `risk_level`, `roe_id`
- `experience_records`: `organization_id` FK
- `iocs`: per-organization unique `(organization_id, ioc_hash)` replacing global unique
- new tables: `campaigns`, `deployments`, `rl_experiences`

Revision ID: 009
Revises: 008
Create Date: 2026-12-05
"""

from typing import Optional, Sequence, Union

from alembic import context, op
import sqlalchemy as sa

revision: str = "009"
down_revision: Union[str, None] = "008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _col_names(inspector: Optional[sa.Inspector], table: str, default: set[str]) -> set[str]:
    if inspector is None:
        return default
    return {col["name"] for col in inspector.get_columns(table)}


def _index_names(inspector: Optional[sa.Inspector], table: str, default: set[str]) -> set[str]:
    if inspector is None:
        return default
    return {idx["name"] for idx in inspector.get_indexes(table)}


def upgrade() -> None:
    bind = op.get_bind()
    offline = context.is_offline_mode()
    inspector: Optional[sa.Inspector] = None if offline else sa.inspect(bind)
    tables = (
        {
            "users",
            "token_blacklist",
            "rules_of_engagement",
            "approval_requests",
            "experience_records",
            "iocs",
        }
        if inspector is None
        else set(inspector.get_table_names())
    )
    is_postgres = bind.dialect.name == "postgresql"

    # ── 1. users ──────────────────────────────────────────────────────────
    if "users" in tables:
        user_cols = _col_names(inspector, "users", {"id", "email", "locked_until"})
        if "tokens_valid_after" not in user_cols:
            op.add_column(
                "users",
                sa.Column("tokens_valid_after", sa.DateTime(timezone=True), nullable=True),
            )
        if "password_reset_token" not in user_cols:
            op.add_column(
                "users",
                sa.Column("password_reset_token", sa.String(255), nullable=True),
            )
        if "password_reset_expires" not in user_cols:
            op.add_column(
                "users",
                sa.Column("password_reset_expires", sa.DateTime(timezone=True), nullable=True),
            )
        if is_postgres:
            op.execute(
                """
                DO $$
                BEGIN
                    IF EXISTS (
                        SELECT 1 FROM information_schema.columns
                        WHERE table_name='users' AND column_name='locked_until'
                        AND data_type = 'character varying'
                    ) THEN
                        ALTER TABLE users ALTER COLUMN locked_until TYPE TIMESTAMPTZ
                            USING locked_until::TIMESTAMPTZ;
                    END IF;
                END $$;
                """
            )

    # ── 2. token_blacklist ────────────────────────────────────────────────
    if "token_blacklist" in tables:
        tb_cols = _col_names(
            inspector,
            "token_blacklist",
            {"id", "token_hash", "token_type", "reason", "jti"},
        )
        tb_idx = _index_names(
            inspector,
            "token_blacklist",
            {"ix_token_blacklist_id", "ix_token_blacklist_jti"},
        )
        if "jti" not in tb_cols:
            op.add_column("token_blacklist", sa.Column("jti", sa.String(36), nullable=True))
        if is_postgres:
            if "token_hash" in tb_cols:
                op.alter_column("token_blacklist", "token_hash", nullable=True)
            op.alter_column("token_blacklist", "token_type", type_=sa.String(50))
            op.alter_column("token_blacklist", "reason", type_=sa.String(255))
        if "ix_token_blacklist_jti" in tb_idx:
            op.drop_index("ix_token_blacklist_jti", table_name="token_blacklist")
        op.create_index("ix_token_blacklist_jti", "token_blacklist", ["jti"], unique=True)

    # ── 3. rules_of_engagement ────────────────────────────────────────────
    if "rules_of_engagement" in tables:
        roe_cols = _col_names(
            inspector,
            "rules_of_engagement",
            {"id", "organization_id", "target", "target_type", "is_active"},
        )
        roe_idx = _index_names(
            inspector,
            "rules_of_engagement",
            {"ix_rules_of_engagement_org_active"},
        )
        with op.batch_alter_table("rules_of_engagement") as batch_op:
            if "action_classes" not in roe_cols:
                batch_op.add_column(
                    sa.Column(
                        "action_classes", sa.JSON(), nullable=False, server_default="[]"
                    )
                )
            if "valid_from" not in roe_cols:
                batch_op.add_column(
                    sa.Column("valid_from", sa.DateTime(timezone=True), nullable=True)
                )
            if "valid_until" not in roe_cols:
                batch_op.add_column(
                    sa.Column("valid_until", sa.DateTime(timezone=True), nullable=True)
                )
            if "created_by" not in roe_cols:
                batch_op.add_column(sa.Column("created_by", sa.Integer(), nullable=True))
                batch_op.create_foreign_key(
                    "fk_roe_created_by_users",
                    "users",
                    ["created_by"],
                    ["id"],
                )
            if "description" not in roe_cols:
                batch_op.add_column(sa.Column("description", sa.Text(), nullable=True))
            if "scope_hash" not in roe_cols:
                batch_op.add_column(sa.Column("scope_hash", sa.String(64), nullable=True))
        if "ix_rules_of_engagement_scope_hash" not in roe_idx:
            op.create_index(
                "ix_rules_of_engagement_scope_hash",
                "rules_of_engagement",
                ["scope_hash"],
            )

    # ── 4. approval_requests ──────────────────────────────────────────────
    if "approval_requests" in tables:
        app_cols = _col_names(
            inspector, "approval_requests", {"id", "title", "status", "requested_by"}
        )
        app_idx = _index_names(inspector, "approval_requests", set())
        with op.batch_alter_table("approval_requests") as batch_op:
            if "scope_hash" not in app_cols:
                batch_op.add_column(sa.Column("scope_hash", sa.String(64), nullable=True))
            if "tool_name" not in app_cols:
                batch_op.add_column(sa.Column("tool_name", sa.String(128), nullable=True))
            if "tool_action" not in app_cols:
                batch_op.add_column(sa.Column("tool_action", sa.String(128), nullable=True))
            if "risk_level" not in app_cols:
                batch_op.add_column(sa.Column("risk_level", sa.String(20), nullable=True))
            if "roe_id" not in app_cols:
                batch_op.add_column(sa.Column("roe_id", sa.Integer(), nullable=True))
                batch_op.create_foreign_key(
                    "fk_approval_roe_id",
                    "rules_of_engagement",
                    ["roe_id"],
                    ["id"],
                )
        if "ix_approval_requests_scope_hash" not in app_idx:
            op.create_index(
                "ix_approval_requests_scope_hash", "approval_requests", ["scope_hash"]
            )

    # ── 5. experience_records ─────────────────────────────────────────────
    if "experience_records" in tables:
        exp_cols = _col_names(
            inspector, "experience_records", {"id", "task_id", "decision_id"}
        )
        exp_idx = _index_names(inspector, "experience_records", set())
        if "organization_id" not in exp_cols:
            with op.batch_alter_table("experience_records") as batch_op:
                batch_op.add_column(
                    sa.Column("organization_id", sa.Integer(), nullable=True)
                )
                batch_op.create_foreign_key(
                    "fk_experience_records_org_id",
                    "organizations",
                    ["organization_id"],
                    ["id"],
                )
        if "ix_experience_records_organization_id" not in exp_idx:
            op.create_index(
                "ix_experience_records_organization_id",
                "experience_records",
                ["organization_id"],
            )

    # ── 6. iocs per-org hash unique constraint ────────────────────────────
    if "iocs" in tables:
        ioc_idx = _index_names(inspector, "iocs", {"ix_iocs_ioc_hash"})
        if "ix_iocs_ioc_hash" in ioc_idx:
            op.drop_index("ix_iocs_ioc_hash", table_name="iocs")
        op.create_index("ix_iocs_ioc_hash", "iocs", ["ioc_hash"], unique=False)
        if "idx_ioc_org_hash" not in ioc_idx:
            op.create_index(
                "idx_ioc_org_hash",
                "iocs",
                ["organization_id", "ioc_hash"],
                unique=True,
            )

    # ── 7. campaigns ──────────────────────────────────────────────────────
    if "campaigns" not in tables:
        op.create_table(
            "campaigns",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column(
                "organization_id",
                sa.Integer(),
                sa.ForeignKey("organizations.id"),
                nullable=False,
            ),
            sa.Column("name", sa.String(255), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("state", sa.String(30), nullable=False, server_default="draft"),
            sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column(
                "approval_id",
                sa.Integer(),
                sa.ForeignKey("approval_requests.id"),
                nullable=True,
            ),
            sa.Column(
                "roe_id",
                sa.Integer(),
                sa.ForeignKey("rules_of_engagement.id"),
                nullable=True,
            ),
            sa.Column("target", sa.String(500), nullable=False),
            sa.Column("target_type", sa.String(20), nullable=False),
            sa.Column("action_classes", sa.JSON(), nullable=True),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("result_summary", sa.JSON(), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("CURRENT_TIMESTAMP"),
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("CURRENT_TIMESTAMP"),
            ),
            sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_campaigns_organization_id", "campaigns", ["organization_id"])
        op.create_index("ix_campaigns_state", "campaigns", ["state"])

    # ── 8. deployments ────────────────────────────────────────────────────
    if "deployments" not in tables:
        op.create_table(
            "deployments",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column(
                "organization_id",
                sa.Integer(),
                sa.ForeignKey("organizations.id"),
                nullable=False,
            ),
            sa.Column(
                "campaign_id", sa.Integer(), sa.ForeignKey("campaigns.id"), nullable=True
            ),
            sa.Column("deployment_type", sa.String(50), nullable=False),
            sa.Column("state", sa.String(30), nullable=False, server_default="pending"),
            sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column(
                "approval_id",
                sa.Integer(),
                sa.ForeignKey("approval_requests.id"),
                nullable=True,
            ),
            sa.Column("config", sa.JSON(), nullable=True),
            sa.Column("target", sa.String(500), nullable=True),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("stopped_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("result", sa.JSON(), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("CURRENT_TIMESTAMP"),
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("CURRENT_TIMESTAMP"),
            ),
            sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_deployments_organization_id", "deployments", ["organization_id"])
        op.create_index("ix_deployments_campaign_id", "deployments", ["campaign_id"])
        op.create_index("ix_deployments_state", "deployments", ["state"])

    # ── 9. rl_experiences ─────────────────────────────────────────────────
    if "rl_experiences" not in tables:
        op.create_table(
            "rl_experiences",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("agent_id", sa.String(36), nullable=False),
            sa.Column("decision_id", sa.String(36), nullable=False),
            sa.Column("state_vector", sa.LargeBinary(), nullable=False),
            sa.Column("action_id", sa.Integer(), nullable=False),
            sa.Column("action_type", sa.String(50), nullable=False),
            sa.Column("action_rationale", sa.Text(), nullable=True),
            sa.Column("action_risk_level", sa.String(20), nullable=False, server_default="low"),
            sa.Column("reward", sa.Float(), nullable=False, server_default="0"),
            sa.Column("execution_status", sa.String(20), nullable=False),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("execution_time_ms", sa.Float(), nullable=True),
            sa.Column("next_state_vector", sa.LargeBinary(), nullable=True),
            sa.Column("feedback_was_helpful", sa.Boolean(), nullable=True),
            sa.Column("feedback_was_incorrect", sa.Boolean(), nullable=True),
            sa.Column("feedback_correction", sa.Text(), nullable=True),
            sa.Column("feedback_notes", sa.Text(), nullable=True),
            sa.Column("has_feedback", sa.Boolean(), nullable=False, server_default="false"),
            sa.Column("policy_version", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("training_included", sa.Boolean(), nullable=False, server_default="false"),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("CURRENT_TIMESTAMP"),
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("CURRENT_TIMESTAMP"),
            ),
            sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_rl_experiences_agent_id", "rl_experiences", ["agent_id"])
        op.create_index(
            "ix_rl_experiences_decision_id", "rl_experiences", ["decision_id"], unique=True
        )


def downgrade() -> None:
    op.drop_table("rl_experiences")
    op.drop_table("deployments")
    op.drop_table("campaigns")
    op.drop_index("idx_ioc_org_hash", table_name="iocs")
    op.drop_index("ix_iocs_ioc_hash", table_name="iocs")
    op.create_index("ix_iocs_ioc_hash", "iocs", ["ioc_hash"], unique=True)
    op.drop_index("ix_experience_records_organization_id", table_name="experience_records")
    with op.batch_alter_table("experience_records") as batch_op:
        batch_op.drop_constraint("fk_experience_records_org_id", type_="foreignkey")
        batch_op.drop_column("organization_id")
    op.drop_index("ix_approval_requests_scope_hash", table_name="approval_requests")
    with op.batch_alter_table("approval_requests") as batch_op:
        batch_op.drop_constraint("fk_approval_roe_id", type_="foreignkey")
        for col in ("roe_id", "risk_level", "tool_action", "tool_name", "scope_hash"):
            batch_op.drop_column(col)
    op.drop_index("ix_rules_of_engagement_scope_hash", table_name="rules_of_engagement")
    with op.batch_alter_table("rules_of_engagement") as batch_op:
        batch_op.drop_constraint("fk_roe_created_by_users", type_="foreignkey")
        for col in ("scope_hash", "description", "created_by", "valid_until", "valid_from", "action_classes"):
            batch_op.drop_column(col)
    op.drop_column("users", "password_reset_expires")
    op.drop_column("users", "password_reset_token")
    op.drop_column("users", "tokens_valid_after")
