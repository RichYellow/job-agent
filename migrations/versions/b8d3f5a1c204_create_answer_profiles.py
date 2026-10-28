"""create application answer profiles

Revision ID: b8d3f5a1c204
Revises: 7a1c4e2b9d10
Create Date: 2026-10-28
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b8d3f5a1c204"
down_revision: Union[str, Sequence[str], None] = "7a1c4e2b9d10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "application_answer_profiles",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("field_key", sa.String(length=100), nullable=False),
        sa.Column("value_json", sa.JSON(), nullable=False),
        sa.Column("source", sa.String(length=50), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sensitivity", sa.String(length=20), nullable=False),
        sa.Column("auto_fill_allowed", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "sensitivity IN ('standard', 'personal', "
            "'sensitive', 'restricted')",
            name="ck_answer_profiles_sensitivity",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_application_answer_profiles_field_key",
        "application_answer_profiles",
        ["field_key"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_application_answer_profiles_field_key",
        table_name="application_answer_profiles",
    )
    op.drop_table("application_answer_profiles")
