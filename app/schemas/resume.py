from datetime import datetime
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


HEX_COLOR_PATTERN = re.compile(r"^#[0-9a-fA-F]{6}$")
PHOTO_DATA_URL_PATTERN = re.compile(
    r"^data:image/(?:jpeg|jpg|png|webp);base64,[A-Za-z0-9+/=]+$"
)
MAX_PHOTO_DATA_URL_LENGTH = 450_000

ResumeSectionName = Literal[
    "summary",
    "skills",
    "education",
    "work_experience",
    "project_experience",
]

ResumeTemplateName = Literal[
    "professional",
    "modern",
    "minimal",
]

ResumePhotoShape = Literal["rect", "rounded"]


class ResumeLayoutSettings(BaseModel):
    """User-customized visual layout preferences for one resume."""

    template: ResumeTemplateName = "professional"
    accent_color: str | None = Field(default=None, max_length=7)
    section_order: list[ResumeSectionName] | None = None
    show_photo: bool = False
    photo_shape: ResumePhotoShape = "rounded"
    photo_data_url: str | None = None

    @field_validator("accent_color")
    @classmethod
    def validate_accent_color(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().lower()
        if not normalized:
            return None
        if not HEX_COLOR_PATTERN.match(normalized):
            raise ValueError("主题色必须是 #RRGGBB 十六进制格式")
        return normalized

    @field_validator("section_order")
    @classmethod
    def validate_section_order(
        cls,
        value: list[ResumeSectionName] | None,
    ) -> list[ResumeSectionName] | None:
        if value is None:
            return None
        deduplicated: list[ResumeSectionName] = []
        for item in value:
            if item not in deduplicated:
                deduplicated.append(item)
        return deduplicated or None

    @field_validator("photo_data_url")
    @classmethod
    def validate_photo_data_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            return None
        if len(normalized) > MAX_PHOTO_DATA_URL_LENGTH:
            raise ValueError("证件照数据过大，请压缩后重新上传")
        if not PHOTO_DATA_URL_PATTERN.match(normalized):
            raise ValueError("仅支持 JPG、PNG 或 WebP 格式的证件照")
        return normalized


class EducationItem(BaseModel):
    """One education experience."""

    school: str = Field(min_length=1, max_length=200)
    major: str | None = Field(default=None, max_length=200)
    degree: str | None = Field(default=None, max_length=100)
    start_date: str | None = Field(default=None, max_length=50)
    end_date: str | None = Field(default=None, max_length=50)
    description: str | None = None


class WorkExperienceItem(BaseModel):
    """One work experience."""

    company: str = Field(min_length=1, max_length=200)
    position: str = Field(min_length=1, max_length=200)
    start_date: str | None = Field(default=None, max_length=50)
    end_date: str | None = Field(default=None, max_length=50)
    description: str | None = None
    achievements: list[str] = Field(default_factory=list)


class ProjectExperienceItem(BaseModel):
    """One project experience."""

    name: str = Field(min_length=1, max_length=200)
    role: str | None = Field(default=None, max_length=200)
    start_date: str | None = Field(default=None, max_length=50)
    end_date: str | None = Field(default=None, max_length=50)
    description: str | None = None
    technologies: list[str] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)


class ResumeCreate(BaseModel):
    """Data required to create a resume."""

    resume_name: str = Field(min_length=1, max_length=100)
    full_name: str = Field(min_length=1, max_length=100)
    phone: str | None = Field(default=None, max_length=50)
    email: str | None = Field(default=None, max_length=200)
    location: str | None = Field(default=None, max_length=200)
    target_position: str | None = Field(
        default=None,
        max_length=200,
    )
    summary: str | None = None
    skills: list[str] = Field(default_factory=list)
    education: list[EducationItem] = Field(default_factory=list)
    work_experience: list[WorkExperienceItem] = Field(
        default_factory=list
    )
    project_experience: list[ProjectExperienceItem] = Field(
        default_factory=list
    )
    raw_text: str | None = None
    layout_settings: ResumeLayoutSettings | None = None
    is_default: bool = False

class ResumeUpdate(BaseModel):
    """Fields that can be changed on an existing resume."""

    resume_name: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
    )
    full_name: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
    )
    phone: str | None = Field(default=None, max_length=50)
    email: str | None = Field(default=None, max_length=200)
    location: str | None = Field(default=None, max_length=200)
    target_position: str | None = Field(
        default=None,
        max_length=200,
    )
    summary: str | None = None
    skills: list[str] | None = None
    education: list[EducationItem] | None = None
    work_experience: list[WorkExperienceItem] | None = None
    project_experience: list[ProjectExperienceItem] | None = None
    raw_text: str | None = None
    layout_settings: ResumeLayoutSettings | None = None
    is_default: bool | None = None
    
class ResumeResponse(ResumeCreate):
    """Resume data returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime

class ResumeTailorRequest(BaseModel):
    """Request an AI-tailored resume preview."""

    resume_id: int = Field(gt=0)
    job_id: int = Field(gt=0)
    job_match_id: int | None = Field(
        default=None,
        gt=0,
    )


class ResumeTailorAnalysis(BaseModel):
    """Structured tailored-resume result returned by the model."""

    tailored_resume: ResumeCreate
    optimization_notes: list[str] = Field(
        default_factory=list
    )
    fact_warnings: list[str] = Field(
        default_factory=list
    )
    cover_letter: str | None = None


class ResumeTailorResponse(ResumeTailorAnalysis):
    """AI-tailored resume preview that has not been saved."""

    original_resume_id: int
    job_id: int
    job_match_id: int | None = None

class ResumeLayoutPlan(BaseModel):
    """Structured layout plan generated by the AI designer."""

    template: ResumeTemplateName = "professional"

    density: Literal[
        "compact",
        "standard",
        "comfortable",
    ] = "standard"

    target_pages: int = Field(
        default=1,
        ge=1,
        le=2,
    )

    section_order: list[ResumeSectionName] = Field(
        default_factory=lambda: [
            "education",
            "work_experience",
            "project_experience",
            "skills",
            "summary",
        ]
    )

    font_scale: float = Field(
        default=1.0,
        ge=0.85,
        le=1.05,
    )

    spacing_scale: float = Field(
        default=1.0,
        ge=0.75,
        le=1.15,
    )

    highlighted_project_indexes: list[int] = Field(
        default_factory=list
    )

    optimized_resume: ResumeCreate

    design_notes: list[str] = Field(
        default_factory=list
    )


class ResumeQualityMetrics(BaseModel):
    """Deterministic quality measurements from the rendered PDF."""

    page_count: int = Field(ge=1)

    has_blank_page: bool = False

    has_horizontal_overflow: bool = False

    minimum_font_size: float | None = None

    last_page_usage_ratio: float | None = Field(
        default=None,
        ge=0,
        le=1,
    )

    missing_required_fields: list[str] = Field(
        default_factory=list
    )


class ResumeReviewResult(BaseModel):
    """Structured review returned by the AI reviewer."""

    passed: bool

    score: int = Field(
        ge=0,
        le=100,
    )

    visual_score: int = Field(
        ge=0,
        le=100,
    )

    content_score: int = Field(
        ge=0,
        le=100,
    )

    ats_score: int = Field(
        ge=0,
        le=100,
    )

    hard_failures: list[str] = Field(
        default_factory=list
    )

    suggestions: list[str] = Field(
        default_factory=list
    )

    review_summary: str

class ResumeHighlightResult(BaseModel):
    """Keywords selected by AI for visual emphasis."""

    keywords: list[str] = Field(
        min_length=1,
        max_length=18,
    )