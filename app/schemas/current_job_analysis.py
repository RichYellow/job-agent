import re
import unicodedata
from datetime import datetime
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.universal_job import JobFieldEvidence


FieldConfidence = Literal[
    "explicit",
    "inferred",
    "missing",
    "uncertain",
    "user_confirmed",
]
AnalysisRecommendation = Literal[
    "strong_match",
    "match",
    "weak_match",
    "not_recommended",
    "needs_confirmation",
]


def clean_visible_text(value: str) -> str:
    cleaned = "".join(
        " " if unicodedata.category(character).startswith("C") else character
        for character in value
    )
    return re.sub(r"\s+", " ", cleaned).strip()


class CurrentJobModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BrowserJobSnapshot(CurrentJobModel):
    adapter_key: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,49}$")
    adapter_version: str = Field(min_length=1, max_length=50)
    source_url: str = Field(min_length=1, max_length=1000)
    external_id: str | None = Field(default=None, max_length=200)
    captured_at: datetime
    title: str = Field(min_length=1, max_length=200)
    company: str = Field(min_length=1, max_length=200)
    location: str | None = Field(default=None, max_length=200)
    salary_text: str | None = Field(default=None, max_length=100)
    salary_min: int | None = Field(default=None, ge=0)
    salary_max: int | None = Field(default=None, ge=0)
    experience_level: str | None = Field(default=None, max_length=100)
    education_level: str | None = Field(default=None, max_length=100)
    employment_type: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=20000)
    requirements: list[str] = Field(default_factory=list, max_length=50)
    field_confidence: dict[str, FieldConfidence] = Field(default_factory=dict)
    field_evidence: dict[str, JobFieldEvidence] = Field(default_factory=dict)

    @field_validator(
        "adapter_version",
        "title",
        "company",
        "location",
        "salary_text",
        "experience_level",
        "education_level",
        "employment_type",
        "description",
        "external_id",
    )
    @classmethod
    def sanitize_text(cls, value: str | None) -> str | None:
        return clean_visible_text(value) if value is not None else None

    @field_validator("requirements", mode="before")
    @classmethod
    def sanitize_requirements(cls, value):
        if not isinstance(value, list):
            return value
        return [clean_visible_text(item) if isinstance(item, str) else item for item in value]

    @field_validator("requirements")
    @classmethod
    def validate_requirements(cls, value: list[str]) -> list[str]:
        if any(not item or len(item) > 500 for item in value):
            raise ValueError("岗位要求必须是 1 到 500 字符的可见文本")
        return value

    @field_validator("source_url")
    @classmethod
    def validate_source_url(cls, value: str) -> str:
        parsed = urlsplit(value)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("来源 URL 必须是有效的 HTTP(S) 地址")
        if parsed.username or parsed.password:
            raise ValueError("来源 URL 不得包含认证信息")
        return value

    @field_validator("field_confidence")
    @classmethod
    def validate_confidence(cls, value: dict[str, FieldConfidence]):
        if len(value) > 30:
            raise ValueError("字段置信信息过多")
        if any(not key or len(key) > 100 for key in value):
            raise ValueError("字段置信键无效")
        return value

    @field_validator("field_evidence")
    @classmethod
    def validate_field_evidence(cls, value: dict[str, JobFieldEvidence]):
        if len(value) > 30:
            raise ValueError("字段证据过多")
        if any(not key or len(key) > 100 for key in value):
            raise ValueError("字段证据键无效")
        return value

    @model_validator(mode="after")
    def validate_snapshot(self):
        if not self.title or not self.company or not self.adapter_version:
            raise ValueError("岗位标题、公司和 adapter 版本不能为空")
        if (
            self.salary_min is not None
            and self.salary_max is not None
            and self.salary_min > self.salary_max
        ):
            raise ValueError("最低薪资不能高于最高薪资")
        if self.captured_at.tzinfo is None:
            raise ValueError("captured_at 必须包含时区")
        return self


class CurrentJobAnalysisResult(CurrentJobModel):
    job_id: int = Field(gt=0)
    resume_id: int = Field(gt=0)
    hard_filter_passed: bool
    hard_fail_reasons: list[str] = Field(default_factory=list)
    missing_required_information: list[str] = Field(default_factory=list)
    score: int | None = Field(default=None, ge=0, le=100)
    threshold: int = Field(ge=0, le=100)
    recommendation: AnalysisRecommendation
    recommended: bool
    summary: str
    strengths: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)
    message_draft: str | None = Field(default=None, max_length=500)
    override_allowed: bool = True
    overridden_by_user: bool = False
    analysis_version: str = "current-job-v1"
