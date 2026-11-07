from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


MatchRecommendation = Literal[
    "strong_match",
    "match",
    "weak_match",
    "not_recommended",
]


class JobMatchRequest(BaseModel):
    """Resume and job selected for AI analysis."""

    resume_id: int = Field(gt=0)
    job_id: int = Field(gt=0)


class JobMatchAnalysis(BaseModel):
    """Structured analysis returned by the language model."""

    score: int = Field(ge=0, le=100)
    recommendation: MatchRecommendation
    summary: str = Field(min_length=1)
    strengths: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)


class JobMatchResponse(JobMatchAnalysis):
    """Saved job matching result returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    resume_id: int
    job_id: int
    resume_name_snapshot: str | None = None
    job_title_snapshot: str | None = None
    job_company_snapshot: str | None = None
    job_source_site: str | None = None
    job_source_url: str | None = None
    model_name: str
    created_at: datetime
    updated_at: datetime
