from datetime import datetime
from typing import Literal
from urllib.parse import urlsplit, urlunsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.universal_job import clean_evidence_text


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
    "generate_message",
    "fill_message",
    "confirm_job",
]


class UniversalJobConfirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    company: str | None = Field(default=None, min_length=1, max_length=200)
    location: str | None = Field(default=None, max_length=200)
    salary_text: str | None = Field(default=None, max_length=100)
    salary_min: int | None = Field(default=None, ge=0)
    salary_max: int | None = Field(default=None, ge=0)
    experience_level: str | None = Field(default=None, max_length=100)
    education_level: str | None = Field(default=None, max_length=100)
    employment_type: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=20000)
    requirements: list[str] | None = Field(default=None, max_length=50)

    @field_validator(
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
    def sanitize_text(cls, value: str | None) -> str | None:
        return clean_evidence_text(value) if value is not None else None

    @field_validator("requirements", mode="before")
    @classmethod
    def sanitize_requirements(cls, value):
        if not isinstance(value, list):
            return value
        return [clean_evidence_text(item) if isinstance(item, str) else item for item in value]

    @field_validator("requirements")
    @classmethod
    def validate_requirements(cls, value: list[str] | None):
        if value is not None and any(not item or len(item) > 500 for item in value):
            raise ValueError("岗位要求必须是 1 到 500 字符的可见文本")
        return value

    @model_validator(mode="after")
    def validate_confirmation(self):
        if not self.model_fields_set:
            raise ValueError("至少确认一个岗位字段")
        if (
            self.salary_min is not None
            and self.salary_max is not None
            and self.salary_min > self.salary_max
        ):
            raise ValueError("最低薪资不能高于最高薪资")
        return self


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
    collector_key: str | None = Field(
        default=None,
        max_length=100,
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
        if self.collector_key is None and self.adapter_key:
            self.collector_key = self.adapter_key
        if self.mode == "semi_auto" and self.job_id is None:
            if not self.target_url or not self.collector_key:
                raise ValueError("半自动岗位读取任务必须提供地址和采集器")
            if self.adapter_key == "mock":
                raise ValueError("模拟表单任务必须选择目标岗位")
        if self.collector_key == "universal":
            parsed = urlsplit(self.target_url or "")
            if (
                parsed.scheme.casefold() != "https"
                or not parsed.hostname
                or parsed.username is not None
                or parsed.password is not None
            ):
                raise ValueError("通用岗位采集必须使用有效的 HTTPS 地址")
            self.target_url = urlunsplit(
                (
                    "https",
                    parsed.netloc.lower(),
                    parsed.path or "/",
                    parsed.query,
                    "",
                )
            )
        if self.mode == "full_auto" and self.max_submissions is None:
            raise ValueError("全自动任务必须设置单次最大投递数量")
        return self


class AutomationTaskAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: AutomationTaskActionName
    message: str | None = Field(default=None, min_length=1, max_length=500)
    job_fields: UniversalJobConfirmation | None = None

    @model_validator(mode="after")
    def validate_action_message(self):
        if self.action == "fill_message" and self.message is None:
            raise ValueError("填入消息操作必须提供消息")
        if self.action != "fill_message" and self.message is not None:
            raise ValueError("只有填入消息操作可以提供消息")
        if self.action == "confirm_job" and self.job_fields is None:
            raise ValueError("确认岗位操作必须提供岗位字段")
        if self.action != "confirm_job" and self.job_fields is not None:
            raise ValueError("只有确认岗位操作可以提供岗位字段")
        return self


class AutomationTaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    mode: AutomationMode
    resume_id: int
    job_id: int | None
    status: AutomationTaskStatus
    current_step: str | None
    target_url: str | None
    collector_key: str | None
    adapter_key: str | None
    attempt_count: int
    constraints: dict = Field(validation_alias="constraints_json")
    draft: dict = Field(validation_alias="draft_payload_json")
    max_submissions: int | None
    success_count: int
    waiting_reason: str | None
    error_code: str | None
    created_at: datetime
    updated_at: datetime


class AutomationTaskPage(BaseModel):
    items: list[AutomationTaskResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class AutomationTaskEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_id: int
    sequence: int
    event_type: str
    message: str | None
    metadata_json: dict
    created_at: datetime


class AutomationEventCleanupResponse(BaseModel):
    deleted_events: int = Field(ge=0)
    affected_tasks: int = Field(ge=0)
    deleted_tasks: int = Field(ge=0)
