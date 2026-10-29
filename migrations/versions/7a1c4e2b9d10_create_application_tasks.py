"""create application tasks and events

Revision ID: 7a1c4e2b9d10
Revises: f58a9a38912a
Create Date: 2026-10-28
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "7a1c4e2b9d10"
down_revision: Union[str, Sequence[str], None] = "f58a9a38912a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "application_tasks",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("application_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("current_step", sa.String(length=100), nullable=True),
        sa.Column("target_url", sa.String(length=1000), nullable=True),
        sa.Column("adapter_key", sa.String(length=100), nullable=True),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("waiting_reason", sa.String(length=100), nullable=True),
        sa.Column("error_code", sa.String(length=100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('draft', 'ready', 'running', "
            "'waiting_review', 'blocked', 'submitted', "
            "'failed', 'cancelled')",
            name="ck_application_tasks_status",
        ),
        sa.ForeignKeyConstraint(
            ["application_id"],
            ["job_applications.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_application_tasks_application_id",
        "application_tasks",
        ["application_id"],
    )
    op.create_index(
        "ix_application_tasks_status",
        "application_tasks",
        ["status"],
    )
    op.create_index(
        "uq_application_tasks_active_application",
        "application_tasks",
        ["application_id"],
        unique=True,
        sqlite_where=sa.text(
            "status IN ('draft', 'ready', 'running', "
            "'waiting_review', 'blocked')"
        ),
    )

    op.create_table(
        "application_task_events",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("task_id", sa.Integer(), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=100), nullable=False),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["application_tasks.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "task_id",
            "sequence",
            name="uq_application_task_events_sequence",
        ),
    )
    op.create_index(
        "ix_application_task_events_task_id",
        "application_task_events",
        ["task_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_application_task_events_task_id",
        table_name="application_task_events",
    )
    op.drop_table("application_task_events")
    op.drop_index(
        "uq_application_tasks_active_application",
        table_name="application_tasks",
    )
    op.drop_index(
        "ix_application_tasks_status",
        table_name="application_tasks",
    )
    op.drop_index(
        "ix_application_tasks_application_id",
        table_name="application_tasks",
    )
    op.drop_table("application_tasks")
