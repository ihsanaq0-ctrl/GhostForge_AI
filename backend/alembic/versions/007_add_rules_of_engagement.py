"""Create rules_of_engagement table.

Adds a new table for storing approved targets (IPs, CIDRs, domains)
that agents are authorized to scan/test during an engagement.

Revision ID: 007
Revises: 006
Create Date: 2026-07-28
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "007"
down_revision: Union[str, None] = "006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table("rules_of_engagement",
        # Surrogate PK
        sa.Column("id", sa.Integer(), nullable=False),

        # Organization tenant
        sa.Column("organization_id", sa.Integer(),
                  sa.ForeignKey("organizations.id"),
                  nullable=False, index=True),

        # Target specification
        sa.Column("target", sa.String(500), nullable=False),
        sa.Column("target_type", sa.String(20), nullable=False),  # ip, cidr, domain

        # Active status
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),

        # Soft-delete pattern (matching other models)
        sa.Column("created_at", sa.DateTime(timezone=True),
                  nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  nullable=False, server_default=sa.text("now()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),

        sa.PrimaryKeyConstraint("id"),
    )

    # Org-scoped queries for active targets
    op.create_index(
        "ix_rules_of_engagement_org_active",
        "rules_of_engagement",
        ["organization_id", "is_active"],
        postgresql_where=sa.text("deleted_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_rules_of_engagement_org_active", table_name="rules_of_engagement")
    op.drop_table("rules_of_engagement")
