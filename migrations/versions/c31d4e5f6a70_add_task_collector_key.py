"""add task collector key

Revision ID: c31d4e5f6a70
Revises: a14c7e9b2d30
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "c31d4e5f6a70"
down_revision: str | None = "a14c7e9b2d30"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "application_tasks",
        sa.Column("collector_key", sa.String(length=100), nullable=True),
    )
    op.execute(
        "UPDATE application_tasks "
        "SET collector_key = adapter_key "
        "WHERE collector_key IS NULL AND adapter_key IS NOT NULL"
    )


def downgrade() -> None:
    op.drop_column("application_tasks", "collector_key")
