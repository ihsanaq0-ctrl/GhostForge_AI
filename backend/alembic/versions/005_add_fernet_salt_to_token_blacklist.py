"""Add fernet_salt column to token_blacklist — additive, non-destructive.

RESERVED — NOT YET WIRED TO ANY CODE PATH.
The column is nullable and nothing reads or writes it at this time.
It was added ahead of a planned per-token cryptographic salt feature.
Do not remove it (it costs nothing), but do not change existing
encrypt/decrypt logic to depend on it until the feature is implemented.

Revision ID: 005
Revises: 004
Create Date: 2026-07-23
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "005"
down_revision: Union[str, None] = "004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add fernet_salt column to token_blacklist — nullable, additive only."""
    op.add_column(
        "token_blacklist",
        sa.Column("fernet_salt", sa.String(64), nullable=True),
    )


def downgrade() -> None:
    """Remove fernet_salt column from token_blacklist."""
    op.drop_column("token_blacklist", "fernet_salt")