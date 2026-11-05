from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


ACTIVE_TASK_STATUSES = (
    "draft",
    "ready",
    "running",
    "waiting_user",
)


class ApplicationTask(Base):
    """A resumable application workflow that precedes a record."""

    __tablename__ = "application_tasks"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'ready', 'running', "
            "'waiting_user', 'succeeded', 'failed', "
            "'skipped', 'cancelled')",
            name="ck_application_tasks_status",
        ),
        CheckConstraint(
            "mode IN ('semi_auto', 'full_auto')",
            name="ck_application_tasks_mode",
        ),
        CheckConstraint(
            "max_submissions IS NULL OR max_submissions > 0",
            name="ck_application_tasks_max_submissions",
        ),
        Index(
            "uq_application_tasks_active_semi_job",
            "resume_id",
            "job_id",
            "mode",
            unique=True,
            sqlite_where=text(
                "mode = 'semi_auto' AND job_id IS NOT NULL AND "
                "status IN ('draft', 'ready', 'running', "
                "'waiting_user')"
            ),
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True,
    )
    mode: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="semi_auto",
        index=True,
    )
    resume_id: Mapped[int] = mapped_column(
        ForeignKey("resumes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    job_id: Mapped[int | None] = mapped_column(
        ForeignKey("jobs.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="draft",
        index=True,
    )
    current_step: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )
    target_url: Mapped[str | None] = mapped_column(
        String(1000),
        nullable=True,
    )
    collector_key: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )
    adapter_key: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )
    attempt_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )
    constraints_json: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )
    draft_payload_json: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )
    max_submissions: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    success_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )
    waiting_reason: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )
    error_code: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )


class ApplicationTaskEvent(Base):
    """An ordered audit event emitted by an automation task."""

    __tablename__ = "application_task_events"
    __table_args__ = (
        UniqueConstraint(
            "task_id",
            "sequence",
            name="uq_application_task_events_sequence",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True,
    )
    task_id: Mapped[int] = mapped_column(
        ForeignKey("application_tasks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sequence: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )
    message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    metadata_json: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )
