from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


ApplicationStatus = Literal[
    "planned",
    "submitted",
    "viewed",
    "interviewing",
    "offered",
    "rejected",
    "withdrawn",
]


class JobApplicationCreate(BaseModel):
    resume_id: int = Field(gt=0)
    job_id: int = Field(gt=0)
    status: ApplicationStatus = "planned"
    channel: str | None = Field(default=None, max_length=100)
    application_url: str | None = Field(
        default=None,
        max_length=1000,
    )
    cover_letter: str | None = None
    notes: str | None = None
    applied_at: datetime | None = None
    next_follow_up_at: datetime | None = None


class JobApplicationUpdate(BaseModel):
    status: ApplicationStatus | None = None
    channel: str | None = Field(default=None, max_length=100)
    application_url: str | None = Field(
        default=None,
        max_length=1000,
    )
    cover_letter: str | None = None
    notes: str | None = None
    applied_at: datetime | None = None
    next_follow_up_at: datetime | None = None


class JobApplicationResponse(JobApplicationCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime