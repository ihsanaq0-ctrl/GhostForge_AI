"""Add jti column to token_blacklist — additive, non-destructive.

The token_blacklist model already uses jti as its primary identifier, but the
original 001 migration created the table with a token_hash column instead.
This migration adds the jti column without removing the existing token_hash
column, allowing both paths to coexist during transition.

Revision ID: 004
Revises: 003
Create Date: 2026-07-23
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "004"
down_revision: Union[str, None] = "003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add jti column to token_blacklist — nullable, additive only."""
    op.add_column(
        "token_blacklist",
        sa.Column("jti", sa.String(36), nullable=True),
    )
    op.create_index(
        "ix_token_blacklist_jti",
        "token_blacklist",
        ["jti"],
        unique=False,
    )


def downgrade() -> None:
    """Remove jti column and its index — safe reverse."""
    op.drop_index("ix_token_blacklist_jti", table_name="token_blacklist")
    op.drop_column("token_blacklist", "jti")