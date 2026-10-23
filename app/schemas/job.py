from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


JobStatus = Literal[
    "collected",
    "shortlisted",
    "applied",
    "interviewing",
    "offered",
    "ignored",
]

class JobTextImportRequest(BaseModel):
    """Raw job text submitted for AI extraction."""

    raw_text: str = Field(
        min_length=20,
        max_length=50000,
    )
    source_platform: str | None = Field(
        default=None,
        max_length=100,
    )
    source_url: str | None = Field(
        default=None,
        max_length=1000,
    )

class JobCreate(BaseModel):
    """Data required to create a job."""

    title: str = Field(min_length=1, max_length=200)
    company: str = Field(min_length=1, max_length=200)
    location: str | None = Field(default=None, max_length=200)

    salary_min: int | None = Field(default=None, ge=0)
    salary_max: int | None = Field(default=None, ge=0)
    salary_period: str | None = Field(default=None, max_length=50)
    currency: str = Field(default="CNY", max_length=20)

    description: str | None = None
    requirements: list[str] = Field(default_factory=list)
    benefits: list[str] = Field(default_factory=list)

    source_platform: str | None = Field(
        default=None,
        max_length=100,
    )
    source_url: str | None = Field(default=None, max_length=1000)
    external_id: str | None = Field(default=None, max_length=200)

    employment_type: str | None = Field(
        default=None,
        max_length=100,
    )
    experience_level: str | None = Field(
        default=None,
        max_length=100,
    )
    education_level: str | None = Field(
        default=None,
        max_length=100,
    )

    status: JobStatus = "collected"
    published_at: datetime | None = None
    raw_data: dict | None = None


class JobUpdate(BaseModel):
    """Fields that can be changed on an existing job."""

    title: str | None = Field(default=None, min_length=1, max_length=200)
    company: str | None = Field(default=None, min_length=1, max_length=200)
    location: str | None = Field(default=None, max_length=200)

    salary_min: int | None = Field(default=None, ge=0)
    salary_max: int | None = Field(default=None, ge=0)
    salary_period: str | None = Field(default=None, max_length=50)
    currency: str | None = Field(default=None, max_length=20)

    description: str | None = None
    requirements: list[str] | None = None
    benefits: list[str] | None = None

    source_platform: str | None = Field(default=None, max_length=100)
    source_url: str | None = Field(default=None, max_length=1000)
    external_id: str | None = Field(default=None, max_length=200)

    employment_type: str | None = Field(default=None, max_length=100)
    experience_level: str | None = Field(default=None, max_length=100)
    education_level: str | None = Field(default=None, max_length=100)

    status: JobStatus | None = None
    published_at: datetime | None = None
    raw_data: dict | None = None


class JobResponse(JobCreate):
    """Job data returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime