"""add screenshot consent

Revision ID: d82e4f6a7b91
Revises: c31d4e5f6a70
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "d82e4f6a7b91"
down_revision: str | None = "c31d4e5f6a70"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "model_configs",
        sa.Column("screenshot_consent_origin", sa.String(length=500), nullable=True),
    )
    op.add_column(
        "model_configs",
        sa.Column("screenshot_consent_version", sa.Integer(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("model_configs", "screenshot_consent_version")
    op.drop_column("model_configs", "screenshot_consent_origin")
