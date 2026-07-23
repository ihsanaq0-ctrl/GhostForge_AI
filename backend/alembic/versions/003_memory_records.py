"""Create memory_records table for MemoryManager persistence.

Revision ID: 003
Revises: 002
Create Date: 2026-07-10
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "003"
down_revision: Union[str, None] = "002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table("memory_records",
        # Surrogate PK
        sa.Column("id", sa.Integer(), nullable=False),

        # Identity (memory_id is the domain key)
        sa.Column("memory_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("memory_type", sa.String(50), nullable=False),
        sa.Column("title", sa.String(256), nullable=False),
        sa.Column("scope", sa.String(50), nullable=False, server_default="organizational"),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("retention_policy", sa.String(20), nullable=False, server_default="medium_term"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),

        # Organization / tenant
        sa.Column("organization_id", sa.String(100), nullable=True),

        # Tags & scoring
        sa.Column("tags", postgresql.ARRAY(sa.String()), nullable=False, server_default="{}"),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0.5"),
        sa.Column("importance_score", sa.Float(), nullable=False, server_default="0.5"),
        sa.Column("access_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_accessed_at", sa.DateTime(timezone=True), nullable=True),

        # Source trace chain
        sa.Column("source_agent_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("source_decision_id", sa.String(100), nullable=True),
        sa.Column("source_tool_execution_id", sa.String(100), nullable=True),

        # Related memories
        sa.Column("related_memory_ids", postgresql.ARRAY(postgresql.UUID(as_uuid=True)), nullable=False, server_default="{}"),

        # Content fields
        sa.Column("content_raw", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("content_structured", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("content_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("content_key_facts", postgresql.ARRAY(sa.String()), nullable=False, server_default="{}"),
        sa.Column("content_embedding_id", sa.String(100), nullable=True),

        # BaseModel timestamps
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),

        sa.PrimaryKeyConstraint("id"),
    )

    # Indexes
    op.create_index("ix_memory_records_memory_id", "memory_records", ["memory_id"], unique=True)
    op.create_index("ix_memory_records_memory_type", "memory_records", ["memory_type"])
    op.create_index("ix_memory_records_scope", "memory_records", ["scope"])
    op.create_index("ix_memory_records_status", "memory_records", ["status"])
    op.create_index("ix_memory_records_organization_id", "memory_records", ["organization_id"])
    op.create_index("ix_memory_records_created_at", "memory_records", ["created_at"])
    op.create_index("ix_memory_records_deleted_at", "memory_records", ["deleted_at"])

    # Composite indexes
    op.create_index("idx_memory_type_status", "memory_records", ["memory_type", "status"],
                    postgresql_where=sa.text("deleted_at IS NULL"))
    op.create_index("idx_memory_org_status", "memory_records", ["organization_id", "status"],
                    postgresql_where=sa.text("deleted_at IS NULL"))

    # GIN index for tag containment queries
    op.create_index("ix_memory_records_tags", "memory_records", ["tags"],
                    postgresql_using="gin")


def downgrade() -> None:
    op.drop_index("ix_memory_records_tags", table_name="memory_records")
    op.drop_index("idx_memory_org_status", table_name="memory_records")
    op.drop_index("idx_memory_type_status", table_name="memory_records")
    op.drop_index("ix_memory_records_deleted_at", table_name="memory_records")
    op.drop_index("ix_memory_records_created_at", table_name="memory_records")
    op.drop_index("ix_memory_records_organization_id", table_name="memory_records")
    op.drop_index("ix_memory_records_status", table_name="memory_records")
    op.drop_index("ix_memory_records_scope", table_name="memory_records")
    op.drop_index("ix_memory_records_memory_type", table_name="memory_records")
    op.drop_index("ix_memory_records_memory_id", table_name="memory_records")
    op.drop_table("memory_records")
