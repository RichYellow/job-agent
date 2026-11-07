"""add job match source snapshots

Revision ID: 51f0a2c7d9ab
Revises: b1e6d8c4a2f7
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "51f0a2c7d9ab"
down_revision: str | None = "b1e6d8c4a2f7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("job_matches") as batch_op:
        batch_op.add_column(
            sa.Column(
                "job_source_platform_snapshot",
                sa.String(length=100),
                nullable=True,
            )
        )
        batch_op.add_column(
            sa.Column(
                "job_source_url_snapshot",
                sa.String(length=1000),
                nullable=True,
            )
        )
    op.execute(
        """
        UPDATE job_matches
        SET
            job_source_platform_snapshot = (
                SELECT jobs.source_platform
                FROM jobs
                WHERE jobs.id = job_matches.job_id
            ),
            job_source_url_snapshot = (
                SELECT jobs.source_url
                FROM jobs
                WHERE jobs.id = job_matches.job_id
            )
        """
    )


def downgrade() -> None:
    with op.batch_alter_table("job_matches") as batch_op:
        batch_op.drop_column("job_source_url_snapshot")
        batch_op.drop_column("job_source_platform_snapshot")
