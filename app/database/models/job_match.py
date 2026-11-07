from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


def utc_now() -> datetime:
    """Return the current UTC time."""

    return datetime.now(timezone.utc)


class JobMatch(Base):
    """AI analysis result between one resume and one job."""

    __tablename__ = "job_matches"

    __table_args__ = (
        UniqueConstraint(
            "resume_id",
            "job_id",
            name="uq_job_matches_resume_job",
        ),
        CheckConstraint(
            "score >= 0 AND score <= 100",
            name="ck_job_matches_score_range",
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

    resume_name_snapshot: Mapped[str | None] = mapped_column(
        String(200),
        nullable=True,
    )

    job_title_snapshot: Mapped[str | None] = mapped_column(
        String(200),
        nullable=True,
    )

    job_company_snapshot: Mapped[str | None] = mapped_column(
        String(200),
        nullable=True,
    )

    job_source_platform_snapshot: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    job_source_url_snapshot: Mapped[str | None] = mapped_column(
        String(1000),
        nullable=True,
    )

    score: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    recommendation: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    summary: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    strengths: Mapped[list[str]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )

    gaps: Mapped[list[str]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )

    suggestions: Mapped[list[str]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )

    model_name: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    raw_response: Mapped[str | None] = mapped_column(
        Text,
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
