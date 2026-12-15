from datetime import datetime, timezone
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)


ApplicationStatus = Literal[
    "submitted",
    "contacting",
    "interviewing",
    "offered",
    "rejected",
]
ApplicationSource = Literal["manual", "semi_auto", "full_auto"]


def normalize_application_status(value: object) -> object:
    if value == "closed":
        return "rejected"
    return value


class ManualJobApplicationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    resume_id: int = Field(gt=0)
    job_id: int = Field(gt=0)
    channel: str = Field(min_length=1, max_length=100)
    application_url: str | None = Field(
        default=None,
        max_length=1000,
    )
    cover_letter: str | None = None
    notes: str | None = None
    applied_at: datetime


class JobApplicationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ApplicationStatus | None = None
    application_url: str | None = Field(
        default=None,
        max_length=1000,
    )
    cover_letter: str | None = None
    notes: str | None = None
    next_follow_up_at: datetime | None = None

    @field_validator("status", mode="before")
    @classmethod
    def merge_closed_into_rejected(cls, value: object) -> object:
        return normalize_application_status(value)


class JobApplicationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    resume_id: int
    job_id: int
    status: ApplicationStatus
    source: ApplicationSource
    channel: str
    application_url: str | None
    cover_letter: str | None
    notes: str | None
    applied_at: datetime
    next_follow_up_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @field_validator("status", mode="before")
    @classmethod
    def merge_closed_into_rejected(cls, value: object) -> object:
        return normalize_application_status(value)

    @field_validator(
        "applied_at",
        "next_follow_up_at",
        "created_at",
        "updated_at",
        mode="after",
    )
    @classmethod
    def assume_naive_datetimes_are_utc(
        cls,
        value: datetime | None,
    ) -> datetime | None:
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value
