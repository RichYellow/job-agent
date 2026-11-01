from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


AutomationTaskStatus = Literal[
    "draft",
    "ready",
    "running",
    "waiting_user",
    "succeeded",
    "failed",
    "skipped",
    "cancelled",
]
AutomationMode = Literal["semi_auto", "full_auto"]
AutomationTaskActionName = Literal[
    "start",
    "continue",
    "skip",
    "cancel",
]


class AutomationConstraints(BaseModel):
    model_config = ConfigDict(extra="forbid")

    include_keywords: list[str] = Field(default_factory=list)
    exclude_keywords: list[str] = Field(default_factory=list)
    locations: list[str] = Field(default_factory=list)
    remote_preference: str | None = Field(default=None, max_length=50)
    salary_min: int | None = Field(default=None, ge=0)
    salary_max: int | None = Field(default=None, ge=0)
    experience_levels: list[str] = Field(default_factory=list)
    education_levels: list[str] = Field(default_factory=list)
    employment_types: list[str] = Field(default_factory=list)
    company_blacklist: list[str] = Field(default_factory=list)
    posted_within_days: int | None = Field(default=None, gt=0)
    match_threshold: int = Field(default=70, ge=0, le=100)


class AutomationTaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: AutomationMode
    resume_id: int = Field(gt=0)
    job_id: int | None = Field(default=None, gt=0)
    target_url: str | None = Field(
        default=None,
        max_length=1000,
    )
    adapter_key: str | None = Field(
        default=None,
        max_length=100,
    )
    constraints: AutomationConstraints = Field(
        default_factory=AutomationConstraints
    )
    max_submissions: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_mode_requirements(self):
        if self.mode == "semi_auto" and self.job_id is None:
            raise ValueError("半自动任务必须选择目标岗位")
        if self.mode == "full_auto" and self.max_submissions is None:
            raise ValueError("全自动任务必须设置单次最大投递数量")
        return self


class AutomationTaskAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: AutomationTaskActionName


class AutomationTaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    mode: AutomationMode
    resume_id: int
    job_id: int | None
    status: AutomationTaskStatus
    current_step: str | None
    target_url: str | None
    adapter_key: str | None
    attempt_count: int
    constraints: dict = Field(validation_alias="constraints_json")
    max_submissions: int | None
    success_count: int
    waiting_reason: str | None
    error_code: str | None
    created_at: datetime
    updated_at: datetime


class AutomationTaskEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_id: int
    sequence: int
    event_type: str
    message: str | None
    metadata_json: dict
    created_at: datetime
