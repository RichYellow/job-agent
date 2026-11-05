"""add model timeout

Revision ID: b1e6d8c4a2f7
Revises: f93b6c1d2e40
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "b1e6d8c4a2f7"
down_revision: str | None = "f93b6c1d2e40"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("model_configs") as batch_op:
        batch_op.add_column(
            sa.Column(
                "timeout_seconds",
                sa.Float(),
                nullable=False,
                server_default="60",
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("model_configs") as batch_op:
        batch_op.drop_column("timeout_seconds")
