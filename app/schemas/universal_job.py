import json
import re
import unicodedata
from datetime import datetime
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


UniversalConfidence = Literal[
    "explicit",
    "inferred",
    "missing",
    "user_confirmed",
]
EvidenceType = Literal[
    "json_ld",
    "visible_text",
    "vision",
    "combined",
    "source_url",
    "user",
]
ExtractionMode = Literal[
    "deterministic",
    "vision",
    "text_fallback",
    "text_model",
]


def clean_evidence_text(value: str) -> str:
    cleaned = "".join(
        " " if unicodedata.category(character).startswith("C") else character
        for character in value
    )
    return re.sub(r"\s+", " ", cleaned).strip()


class UniversalJobModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class UniversalViewport(UniversalJobModel):
    width: int = Field(ge=0, le=20000)
    height: int = Field(ge=0, le=20000)
    device_pixel_ratio: float = Field(default=1, gt=0, le=10)


class SiteJobEvidence(UniversalJobModel):
    provider: Literal["51job"]
    external_id: str | None = Field(default=None, max_length=200)
    title: str = Field(min_length=1, max_length=200)
    company: str = Field(min_length=1, max_length=200)
    location: str | None = Field(default=None, max_length=200)
    salary_text: str | None = Field(default=None, max_length=100)
    experience_level: str | None = Field(default=None, max_length=100)
    education_level: str | None = Field(default=None, max_length=100)
    employment_type: str | None = Field(default=None, max_length=100)
    description: str = Field(max_length=20000)
    requirements: list[str] = Field(default_factory=list, max_length=50)

    @field_validator(
        "external_id",
        "title",
        "company",
        "location",
        "salary_text",
        "experience_level",
        "education_level",
        "employment_type",
        "description",
    )
    @classmethod
    def sanitize_fields(cls, value: str | None) -> str | None:
        return clean_evidence_text(value) if value is not None else None

    @field_validator("requirements", mode="before")
    @classmethod
    def sanitize_requirements(cls, value):
        if not isinstance(value, list):
            return value
        return [
            clean_evidence_text(item) if isinstance(item, str) else item
            for item in value
        ]

    @field_validator("requirements")
    @classmethod
    def validate_requirements(cls, value: list[str]) -> list[str]:
        if any(not item or len(item) > 500 for item in value):
            raise ValueError("站点岗位要求必须是 1 到 500 字符的可见文本")
        return value


class UniversalPageEvidence(UniversalJobModel):
    collector_version: str = Field(min_length=1, max_length=50)
    source_url: str = Field(min_length=1, max_length=1000)
    page_title: str = Field(default="", max_length=500)
    job_postings: list[dict] = Field(default_factory=list, max_length=20)
    site_job: SiteJobEvidence | None = None
    headings: list[str] = Field(default_factory=list, max_length=12)
    visible_text: str = Field(default="", max_length=30000)
    visible_text_truncated: bool = False
    viewport: UniversalViewport
    captured_at: datetime

    @field_validator("source_url")
    @classmethod
    def validate_https_url(cls, value: str) -> str:
        parsed = urlsplit(value)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
        ):
            raise ValueError("通用岗位证据必须来自有效的 HTTPS 页面")
        return value

    @field_validator("page_title", "visible_text")
    @classmethod
    def sanitize_text(cls, value: str) -> str:
        return clean_evidence_text(value)

    @field_validator("headings", mode="before")
    @classmethod
    def sanitize_headings(cls, value):
        if not isinstance(value, list):
            return value
        return [clean_evidence_text(item) if isinstance(item, str) else item for item in value]

    @field_validator("headings")
    @classmethod
    def validate_headings(cls, value: list[str]) -> list[str]:
        if any(not item or len(item) > 300 for item in value):
            raise ValueError("页面标题证据必须是 1 到 300 字符的可见文本")
        return value

    @field_validator("job_postings")
    @classmethod
    def bound_job_postings(cls, value: list[dict]) -> list[dict]:
        if any(
            len(json.dumps(item, ensure_ascii=False, separators=(",", ":"))) > 100000
            for item in value
        ):
            raise ValueError("单条 JobPosting 证据过长")
        return value

    @model_validator(mode="after")
    def validate_capture(self):
        if self.captured_at.tzinfo is None:
            raise ValueError("captured_at 必须包含时区")
        return self


class JobFieldEvidence(UniversalJobModel):
    confidence: UniversalConfidence
    evidence_type: EvidenceType
    excerpt: str | None = Field(default=None, max_length=500)

    @field_validator("excerpt")
    @classmethod
    def sanitize_excerpt(cls, value: str | None) -> str | None:
        return clean_evidence_text(value) if value is not None else None

    @model_validator(mode="after")
    def validate_evidence(self):
        if self.confidence == "missing":
            if self.excerpt:
                raise ValueError("缺失字段不得附带证据摘录")
            return self
        if not self.excerpt:
            raise ValueError("非缺失字段必须附带证据摘录")
        if self.confidence == "user_confirmed" and self.evidence_type != "user":
            raise ValueError("用户确认字段必须使用 user 证据类型")
        return self


class UniversalJobExtraction(UniversalJobModel):
    external_id: str | None = Field(default=None, max_length=200)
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
    field_evidence: dict[str, JobFieldEvidence]

    @field_validator(
        "external_id",
        "title",
        "company",
        "location",
        "salary_text",
        "experience_level",
        "education_level",
        "employment_type",
        "description",
    )
    @classmethod
    def sanitize_fields(cls, value: str | None) -> str | None:
        return clean_evidence_text(value) if value is not None else None

    @field_validator("requirements", mode="before")
    @classmethod
    def sanitize_requirements(cls, value):
        if not isinstance(value, list):
            return value
        return [clean_evidence_text(item) if isinstance(item, str) else item for item in value]

    @field_validator("requirements")
    @classmethod
    def validate_requirements(cls, value: list[str]) -> list[str]:
        if any(not item or len(item) > 500 for item in value):
            raise ValueError("岗位要求必须是 1 到 500 字符的可见文本")
        return value

    @model_validator(mode="after")
    def validate_extraction(self):
        if not self.description and not self.requirements:
            raise ValueError("岗位描述或岗位要求至少需要一项")
        if (
            self.salary_min is not None
            and self.salary_max is not None
            and self.salary_min > self.salary_max
        ):
            raise ValueError("最低薪资不能高于最高薪资")
        allowed_fields = {
            "external_id", "title", "company", "location", "salary_text",
            "salary_min", "salary_max", "experience_level", "education_level",
            "employment_type", "description", "requirements",
        }
        if len(self.field_evidence) > len(allowed_fields):
            raise ValueError("字段证据数量过多")
        if any(key not in allowed_fields for key in self.field_evidence):
            raise ValueError("字段证据包含不支持的字段")
        populated = {
            field_name
            for field_name in allowed_fields
            if getattr(self, field_name) not in (None, "", [])
        }
        missing_evidence = populated - self.field_evidence.keys()
        if missing_evidence:
            raise ValueError(
                "抽取字段缺少证据：" + ", ".join(sorted(missing_evidence))
            )
        for field_name in ("title", "company"):
            evidence = self.field_evidence.get(field_name)
            if evidence is None or evidence.confidence == "missing":
                raise ValueError("岗位标题和公司必须有明确证据")
        return self


class UniversalExtractionResponse(UniversalJobModel):
    extraction: UniversalJobExtraction
    source_url: str = Field(min_length=1, max_length=1000)
    captured_at: datetime
    collector_version: str = Field(min_length=1, max_length=50)
    extraction_mode: ExtractionMode
    used_vision: bool = False
    used_text_fallback: bool = False
    requires_confirmation: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("source_url")
    @classmethod
    def validate_source_url(cls, value: str) -> str:
        parsed = urlsplit(value)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("抽取结果来源必须是有效的 HTTPS 页面")
        return value

    @model_validator(mode="after")
    def validate_response_capture(self):
        if self.captured_at.tzinfo is None:
            raise ValueError("captured_at 必须包含时区")
        return self
