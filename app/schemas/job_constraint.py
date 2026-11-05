from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


ConstraintStatus = Literal["pass", "fail", "unknown"]


class ConstraintModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class JobConstraintCandidate(ConstraintModel):
    title: str = Field(min_length=1, max_length=200)
    company: str = Field(min_length=1, max_length=200)
    location: str | None = Field(default=None, max_length=200)
    salary_min: int | None = Field(default=None, ge=0)
    salary_max: int | None = Field(default=None, ge=0)
    experience_level: str | None = Field(default=None, max_length=100)
    education_level: str | None = Field(default=None, max_length=100)
    employment_type: str | None = Field(default=None, max_length=100)


class ConstraintCheck(ConstraintModel):
    key: str = Field(min_length=1, max_length=100)
    status: ConstraintStatus
    expected: str | None = None
    actual: str | None = None
    reason: str = Field(min_length=1)


class JobConstraintEvaluation(ConstraintModel):
    passed: bool
    needs_confirmation: bool
    checks: list[ConstraintCheck] = Field(default_factory=list)
    fail_reasons: list[str] = Field(default_factory=list)
    unknown_reasons: list[str] = Field(default_factory=list)
