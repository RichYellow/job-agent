from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    JSON,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ApplicationAnswerProfile(Base):
    """A locally stored answer explicitly confirmed by the user."""

    __tablename__ = "application_answer_profiles"
    __table_args__ = (
        CheckConstraint(
            "sensitivity IN ('standard', 'personal', "
            "'sensitive', 'restricted')",
            name="ck_answer_profiles_sensitivity",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True,
    )
    field_key: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        unique=True,
        index=True,
    )
    value_json: Mapped[object] = mapped_column(
        JSON,
        nullable=False,
    )
    source: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="user_confirmed",
    )
    verified_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )
    sensitivity: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )
    auto_fill_allowed: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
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
