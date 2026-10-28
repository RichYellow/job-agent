"""add internal draft payload to application tasks

Revision ID: d4f6a8b2c501
Revises: c9e4a2d7f130
Create Date: 2026-10-29
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d4f6a8b2c501"
down_revision: Union[str, Sequence[str], None] = "c9e4a2d7f130"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "application_tasks",
        sa.Column(
            "draft_payload_json",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
    )
    op.execute(
        sa.text(
            """
            UPDATE application_tasks
            SET draft_payload_json = json_extract(
                    constraints_json,
                    '$.legacy_plan'
                ),
                constraints_json = json_remove(
                    constraints_json,
                    '$.legacy_plan'
                )
            WHERE json_type(
                constraints_json,
                '$.legacy_plan'
            ) = 'object'
            """
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            """
            UPDATE application_tasks
            SET constraints_json = json_set(
                constraints_json,
                '$.legacy_plan',
                json(draft_payload_json)
            )
            WHERE draft_payload_json <> '{}'
            """
        )
    )
    op.drop_column("application_tasks", "draft_payload_json")
