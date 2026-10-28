"""separate application records from automation tasks

Revision ID: c9e4a2d7f130
Revises: b8d3f5a1c204
Create Date: 2026-10-28
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c9e4a2d7f130"
down_revision: Union[str, Sequence[str], None] = "b8d3f5a1c204"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


LEGACY_ACTIVE_STATUSES = (
    "'draft', 'ready', 'running', 'waiting_review', 'blocked'"
)
NEW_ACTIVE_STATUSES = "'draft', 'ready', 'running', 'waiting_user'"


def _create_application_tasks_v2() -> None:
    op.create_table(
        "application_tasks_v2",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("mode", sa.String(length=20), nullable=False),
        sa.Column("resume_id", sa.Integer(), nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("current_step", sa.String(length=100), nullable=True),
        sa.Column("target_url", sa.String(length=1000), nullable=True),
        sa.Column("adapter_key", sa.String(length=100), nullable=True),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("constraints_json", sa.JSON(), nullable=False),
        sa.Column("max_submissions", sa.Integer(), nullable=True),
        sa.Column("success_count", sa.Integer(), nullable=False),
        sa.Column("waiting_reason", sa.String(length=100), nullable=True),
        sa.Column("error_code", sa.String(length=100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "mode IN ('semi_auto', 'full_auto')",
            name="ck_application_tasks_mode",
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'ready', 'running', 'waiting_user', "
            "'succeeded', 'failed', 'skipped', 'cancelled')",
            name="ck_application_tasks_status",
        ),
        sa.CheckConstraint(
            "max_submissions IS NULL OR max_submissions > 0",
            name="ck_application_tasks_max_submissions",
        ),
        sa.ForeignKeyConstraint(
            ["resume_id"], ["resumes.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["job_id"], ["jobs.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )


def _create_application_task_events_v2() -> None:
    op.create_table(
        "application_task_events_v2",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("task_id", sa.Integer(), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=100), nullable=False),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["application_tasks_v2.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "task_id",
            "sequence",
            name="uq_application_task_events_sequence",
        ),
    )


def _create_job_applications_v2() -> None:
    op.create_table(
        "job_applications_v2",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("resume_id", sa.Integer(), nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("channel", sa.String(length=100), nullable=False),
        sa.Column("idempotency_key", sa.String(length=255), nullable=True),
        sa.Column("application_url", sa.String(length=1000), nullable=True),
        sa.Column("cover_letter", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "next_follow_up_at", sa.DateTime(timezone=True), nullable=True
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('submitted', 'contacting', 'interviewing', "
            "'offered', 'rejected', 'closed')",
            name="ck_job_applications_status",
        ),
        sa.CheckConstraint(
            "source IN ('manual', 'semi_auto', 'full_auto')",
            name="ck_job_applications_source",
        ),
        sa.ForeignKeyConstraint(
            ["job_id"], ["jobs.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["resume_id"], ["resumes.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "resume_id",
            "job_id",
            name="uq_job_applications_resume_job",
        ),
        sa.UniqueConstraint(
            "idempotency_key",
            name="uq_job_applications_idempotency_key",
        ),
    )


def upgrade() -> None:
    _create_application_tasks_v2()

    op.execute(
        sa.text(
            """
            INSERT INTO application_tasks_v2 (
                id, mode, resume_id, job_id, status, current_step,
                target_url, adapter_key, attempt_count,
                constraints_json, max_submissions, success_count,
                waiting_reason, error_code, created_at, updated_at
            )
            SELECT
                task.id,
                'semi_auto',
                application.resume_id,
                application.job_id,
                CASE task.status
                    WHEN 'waiting_review' THEN 'waiting_user'
                    WHEN 'blocked' THEN 'waiting_user'
                    WHEN 'submitted' THEN 'succeeded'
                    ELSE task.status
                END,
                task.current_step,
                COALESCE(task.target_url, application.application_url),
                task.adapter_key,
                task.attempt_count,
                CASE
                    WHEN application.status = 'planned' THEN json_object(
                        'legacy_plan', json_object(
                            'channel', application.channel,
                            'cover_letter', application.cover_letter,
                            'notes', application.notes
                        )
                    )
                    ELSE '{}'
                END,
                NULL,
                CASE WHEN task.status = 'submitted' THEN 1 ELSE 0 END,
                task.waiting_reason,
                task.error_code,
                task.created_at,
                task.updated_at
            FROM application_tasks AS task
            JOIN job_applications AS application
                ON application.id = task.application_id
            """
        )
    )
    op.execute(
        sa.text(
            """
            INSERT INTO application_tasks_v2 (
                mode, resume_id, job_id, status, current_step,
                target_url, adapter_key, attempt_count,
                constraints_json, max_submissions, success_count,
                waiting_reason, error_code, created_at, updated_at
            )
            SELECT
                'semi_auto',
                application.resume_id,
                application.job_id,
                'draft',
                'migrated_plan',
                application.application_url,
                NULL,
                0,
                json_object(
                    'legacy_plan', json_object(
                        'channel', application.channel,
                        'cover_letter', application.cover_letter,
                        'notes', application.notes
                    )
                ),
                NULL,
                0,
                NULL,
                NULL,
                application.created_at,
                application.updated_at
            FROM job_applications AS application
            WHERE application.status = 'planned'
              AND NOT EXISTS (
                  SELECT 1
                  FROM application_tasks AS task
                  WHERE task.application_id = application.id
              )
            """
        )
    )

    _create_application_task_events_v2()
    op.execute(
        sa.text(
            """
            INSERT INTO application_task_events_v2 (
                id, task_id, sequence, event_type,
                message, metadata_json, created_at
            )
            SELECT
                event.id,
                event.task_id,
                event.sequence,
                event.event_type,
                event.message,
                event.metadata_json,
                event.created_at
            FROM application_task_events AS event
            """
        )
    )
    op.execute(
        sa.text(
            """
            INSERT INTO application_task_events_v2 (
                task_id, sequence, event_type,
                message, metadata_json, created_at
            )
            SELECT
                task.id,
                1,
                'legacy_plan_migrated',
                '旧投递计划已迁移到自动投递中心',
                '{"status":"draft"}',
                task.created_at
            FROM application_tasks_v2 AS task
            WHERE NOT EXISTS (
                SELECT 1
                FROM application_task_events_v2 AS event
                WHERE event.task_id = task.id
            )
            """
        )
    )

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
    op.rename_table("application_tasks_v2", "application_tasks")
    op.rename_table(
        "application_task_events_v2", "application_task_events"
    )

    op.create_index(
        "ix_application_tasks_mode",
        "application_tasks",
        ["mode"],
    )
    op.create_index(
        "ix_application_tasks_resume_id",
        "application_tasks",
        ["resume_id"],
    )
    op.create_index(
        "ix_application_tasks_job_id",
        "application_tasks",
        ["job_id"],
    )
    op.create_index(
        "ix_application_tasks_status",
        "application_tasks",
        ["status"],
    )
    op.create_index(
        "uq_application_tasks_active_semi_job",
        "application_tasks",
        ["resume_id", "job_id", "mode"],
        unique=True,
        sqlite_where=sa.text(
            "mode = 'semi_auto' AND job_id IS NOT NULL AND "
            f"status IN ({NEW_ACTIVE_STATUSES})"
        ),
    )
    op.create_index(
        "ix_application_task_events_task_id",
        "application_task_events",
        ["task_id"],
    )

    _create_job_applications_v2()
    op.execute(
        sa.text(
            """
            INSERT INTO job_applications_v2 (
                id, resume_id, job_id, status, source, channel,
                idempotency_key, application_url, cover_letter, notes,
                applied_at, next_follow_up_at, created_at, updated_at
            )
            SELECT
                id,
                resume_id,
                job_id,
                CASE status
                    WHEN 'viewed' THEN 'contacting'
                    WHEN 'withdrawn' THEN 'closed'
                    ELSE status
                END,
                'manual',
                COALESCE(NULLIF(channel, ''), '未记录'),
                NULL,
                application_url,
                cover_letter,
                notes,
                COALESCE(applied_at, created_at),
                next_follow_up_at,
                created_at,
                updated_at
            FROM job_applications
            WHERE status <> 'planned'
            """
        )
    )

    op.drop_index(
        "ix_job_applications_status", table_name="job_applications"
    )
    op.drop_index(
        "ix_job_applications_resume_id", table_name="job_applications"
    )
    op.drop_index(
        "ix_job_applications_job_id", table_name="job_applications"
    )
    op.drop_table("job_applications")
    op.rename_table("job_applications_v2", "job_applications")
    op.create_index(
        "ix_job_applications_job_id", "job_applications", ["job_id"]
    )
    op.create_index(
        "ix_job_applications_resume_id",
        "job_applications",
        ["resume_id"],
    )
    op.create_index(
        "ix_job_applications_status", "job_applications", ["status"]
    )
    op.create_index(
        "ix_job_applications_source", "job_applications", ["source"]
    )


def downgrade() -> None:
    raise RuntimeError(
        "此迁移会把旧计划记录转换为独立任务，不能无损自动降级"
    )
