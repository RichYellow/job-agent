"""add resume layout settings column

Revision ID: 8c2f4a9e1b30
Revises: 51f0a2c7d9ab
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "8c2f4a9e1b30"
down_revision: str | None = "51f0a2c7d9ab"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("resumes") as batch_op:
        batch_op.add_column(
            sa.Column(
                "layout_settings",
                sa.JSON(),
                nullable=True,
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("resumes") as batch_op:
        batch_op.drop_column("layout_settings")
