"""Create experience_records table for Outcome Learning Engine.

Revision ID: 002
Revises: 001
Create Date: 2026-07-10
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table("experience_records",
        # Identity
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("task_id", sa.String(36), nullable=False),
        sa.Column("decision_id", sa.String(36), nullable=False),
        sa.Column("plan_id", sa.String(36), nullable=False),

        # Task info
        sa.Column("task_type", sa.String(50), nullable=False),
        sa.Column("task_title", sa.String(256), nullable=False),

        # Outcome
        sa.Column("success", sa.Boolean(), nullable=False),
        sa.Column("confidence_score", sa.Float(), nullable=False),
        sa.Column("execution_time_ms", sa.Float(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("findings_summary", sa.Text(), nullable=True),
        sa.Column("recommendation_count", sa.Integer(), nullable=False, server_default="0"),

        # Analyst feedback
        sa.Column("feedback_type", sa.String(20), nullable=True),
        sa.Column("feedback_score", sa.Float(), nullable=True),
        sa.Column("analyst_notes", sa.Text(), nullable=True),
        sa.Column("has_feedback", sa.Boolean(), nullable=False, server_default="false"),

        # Learning state
        sa.Column("improved_since", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("training_included", sa.Boolean(), nullable=False, server_default="false"),

        # Timestamps
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),

        sa.PrimaryKeyConstraint("id"),
    )

    # Indexes
    op.create_index("ix_experience_records_task_id", "experience_records", ["task_id"])
    op.create_index("ix_experience_records_decision_id", "experience_records", ["decision_id"], unique=True)
    op.create_index("ix_experience_records_task_type", "experience_records", ["task_type"])
    op.create_index("ix_experience_records_created_at", "experience_records", ["created_at"])
    op.create_index("ix_experience_records_deleted_at", "experience_records", ["deleted_at"])
    op.create_index("ix_experience_records_type_feedback", "experience_records", ["task_type", "has_feedback"])


def downgrade() -> None:
    op.drop_index("ix_experience_records_type_feedback", table_name="experience_records")
    op.drop_index("ix_experience_records_deleted_at", table_name="experience_records")
    op.drop_index("ix_experience_records_created_at", table_name="experience_records")
    op.drop_index("ix_experience_records_task_type", table_name="experience_records")
    op.drop_index("ix_experience_records_decision_id", table_name="experience_records")
    op.drop_index("ix_experience_records_task_id", table_name="experience_records")
    op.drop_table("experience_records")
