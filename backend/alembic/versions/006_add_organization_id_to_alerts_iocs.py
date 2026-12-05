"""Add organization_id column to alerts, iocs, and related tables.

Adds nullable organization_id (Integer) to 6 tables that are missing
tenant isolation. Index on cases.organization_id already exists — not
duplicated.

Revision ID: 006
Revises: 005
Create Date: 2026-07-27
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "006"
down_revision: Union[str, None] = "005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── alerts ────────────────────────────────────────────────────────────
    op.add_column("alerts", sa.Column("organization_id", sa.Integer(), nullable=True))
    op.create_index(
        "ix_alerts_organization_id", "alerts", ["organization_id"],
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # ── iocs ──────────────────────────────────────────────────────────────
    op.add_column("iocs", sa.Column("organization_id", sa.Integer(), nullable=True))
    op.create_index(
        "ix_iocs_organization_id", "iocs", ["organization_id"],
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # ── alert_notes ───────────────────────────────────────────────────────
    op.add_column("alert_notes", sa.Column("organization_id", sa.Integer(), nullable=True))
    op.create_index(
        "ix_alert_notes_organization_id", "alert_notes", ["organization_id"],
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # ── alert_mitre_mappings ──────────────────────────────────────────────
    op.add_column("alert_mitre_mappings", sa.Column("organization_id", sa.Integer(), nullable=True))
    op.create_index(
        "ix_alert_mitre_mappings_organization_id", "alert_mitre_mappings", ["organization_id"],
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # ── threat_feeds ──────────────────────────────────────────────────────
    op.add_column("threat_feeds", sa.Column("organization_id", sa.Integer(), nullable=True))
    op.create_index(
        "ix_threat_feeds_organization_id", "threat_feeds", ["organization_id"],
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # ── approval_requests ─────────────────────────────────────────────────
    op.add_column("approval_requests", sa.Column("organization_id", sa.Integer(), nullable=True))
    op.create_index(
        "ix_approval_requests_organization_id", "approval_requests", ["organization_id"],
        postgresql_where=sa.text("deleted_at IS NULL"),
    )



def downgrade() -> None:
    # Drop indexes first
    op.drop_index("ix_approval_requests_organization_id", table_name="approval_requests")
    op.drop_index("ix_threat_feeds_organization_id", table_name="threat_feeds")
    op.drop_index("ix_alert_mitre_mappings_organization_id", table_name="alert_mitre_mappings")
    op.drop_index("ix_alert_notes_organization_id", table_name="alert_notes")
    op.drop_index("ix_iocs_organization_id", table_name="iocs")
    op.drop_index("ix_alerts_organization_id", table_name="alerts")

    # Drop columns
    op.drop_column("approval_requests", "organization_id")
    op.drop_column("threat_feeds", "organization_id")
    op.drop_column("alert_mitre_mappings", "organization_id")
    op.drop_column("alert_notes", "organization_id")
    op.drop_column("iocs", "organization_id")
    op.drop_column("alerts", "organization_id")
