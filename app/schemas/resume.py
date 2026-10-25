from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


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