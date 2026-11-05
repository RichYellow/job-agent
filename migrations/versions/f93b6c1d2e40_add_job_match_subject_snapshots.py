"""add job match subject snapshots

Revision ID: f93b6c1d2e40
Revises: d82e4f6a7b91
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "f93b6c1d2e40"
down_revision: str | None = "d82e4f6a7b91"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("job_matches") as batch_op:
        batch_op.add_column(
            sa.Column(
                "resume_name_snapshot",
                sa.String(length=200),
                nullable=True,
            )
        )
        batch_op.add_column(
            sa.Column(
                "job_title_snapshot",
                sa.String(length=200),
                nullable=True,
            )
        )
        batch_op.add_column(
            sa.Column(
                "job_company_snapshot",
                sa.String(length=200),
                nullable=True,
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("job_matches") as batch_op:
        batch_op.drop_column("job_company_snapshot")
        batch_op.drop_column("job_title_snapshot")
        batch_op.drop_column("resume_name_snapshot")
