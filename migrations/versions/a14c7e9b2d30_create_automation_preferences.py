"""create automation preferences

Revision ID: a14c7e9b2d30
Revises: d4f6a8b2c501
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "a14c7e9b2d30"
down_revision: str | None = "d4f6a8b2c501"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "automation_preferences",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("constraints_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("automation_preferences")
