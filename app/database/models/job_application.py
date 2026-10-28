from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


def utc_now() -> datetime:
    """Return the current UTC time."""

    return datetime.now(timezone.utc)


class JobApplication(Base):
    """One confirmed application made with a resume for a job."""

    __tablename__ = "job_applications"

    __table_args__ = (
        CheckConstraint(
            "status IN ('submitted', 'contacting', 'interviewing', "
            "'offered', 'rejected', 'closed')",
            name="ck_job_applications_status",
        ),
        CheckConstraint(
            "source IN ('manual', 'semi_auto', 'full_auto')",
            name="ck_job_applications_source",
        ),
        UniqueConstraint(
            "resume_id",
            "job_id",
            name="uq_job_applications_resume_job",
        ),
        UniqueConstraint(
            "idempotency_key",
            name="uq_job_applications_idempotency_key",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True,
    )

    resume_id: Mapped[int] = mapped_column(
        ForeignKey("resumes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    job_id: Mapped[int] = mapped_column(
        ForeignKey("jobs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="submitted",
        index=True,
    )

    source: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="manual",
        index=True,
    )

    channel: Mapped[str | None] = mapped_column(
        String(100),
        nullable=False,
        default="未记录",
    )

    idempotency_key: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    application_url: Mapped[str | None] = mapped_column(
        String(1000),
        nullable=True,
    )

    cover_letter: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    applied_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    next_follow_up_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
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
