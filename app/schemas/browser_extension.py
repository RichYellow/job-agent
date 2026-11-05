from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


PROTOCOL_VERSION = 1
ALLOWED_MESSAGE_TYPES = {
    "ack",
    "heartbeat",
    "tab_authorized",
    "tab_unavailable",
    "tab_revoked",
    "inspect_form",
    "form_inspected",
    "fill_form",
    "form_filled",
    "inspect_job",
    "job_inspected",
    "collect_job_page",
    "job_page_collected",
    "fill_message",
    "message_filled",
    "page_changed",
    "pause_task",
    "submission_confirmed",
    "task_error",
}
TAB_SESSION_MESSAGE_TYPES = {
    "tab_authorized",
    "tab_unavailable",
    "tab_revoked",
    "inspect_form",
    "form_inspected",
    "fill_form",
    "form_filled",
    "inspect_job",
    "job_inspected",
    "collect_job_page",
    "job_page_collected",
    "fill_message",
    "message_filled",
    "page_changed",
    "submission_confirmed",
    "task_error",
}


class BrowserExtensionModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PairingChallenge(BrowserExtensionModel):
    code: str = Field(pattern=r"^\d{6}$")
    expires_at: datetime


class PairingRequest(BrowserExtensionModel):
    code: str = Field(pattern=r"^\d{6}$")


class PairingResponse(BrowserExtensionModel):
    token: str = Field(min_length=32)
    expires_at: datetime


class AuthorizedTabState(BrowserExtensionModel):
    tab_session_id: str
    tab_id: int
    url: str
    title: str
    collector_key: str | None = None
    adapter_key: str | None = None
    authorized_at: datetime

    @model_validator(mode="after")
    def derive_legacy_collector(self):
        if self.collector_key is None and self.adapter_key:
            self.collector_key = self.adapter_key
        if self.collector_key is None:
            raise ValueError("授权标签页缺少采集器标识")
        return self


class BrowserConnectionStatus(BrowserExtensionModel):
    protocol_version: Literal[1] = PROTOCOL_VERSION
    connected: bool = False
    authorized_tab: AuthorizedTabState | None = None
    last_heartbeat_at: datetime | None = None


class BrowserResumeOption(BrowserExtensionModel):
    id: int
    resume_name: str
    target_position: str | None
    is_default: bool


class PageIdentityChange(BrowserExtensionModel):
    task_id: int = Field(gt=0)
    tab_session_id: str = Field(min_length=1, max_length=100)
    previous_page_identity: str = Field(min_length=1, max_length=100)
    page_identity: str = Field(min_length=1, max_length=100)
    url: str = Field(min_length=1, max_length=1000)


class ProtocolEnvelope(BrowserExtensionModel):
    protocol_version: Literal[1] = PROTOCOL_VERSION
    message_id: str = Field(min_length=1, max_length=100)
    message_type: str = Field(min_length=1, max_length=100)
    task_id: int | None = Field(default=None, gt=0)
    tab_session_id: str | None = Field(default=None, max_length=100)
    timestamp: datetime
    payload: dict = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_protocol_message(self):
        if self.message_type not in ALLOWED_MESSAGE_TYPES:
            raise ValueError("不支持的浏览器协议消息类型")
        if (
            self.message_type in TAB_SESSION_MESSAGE_TYPES
            and not self.tab_session_id
        ):
            raise ValueError("页面消息缺少标签页会话")
        return self
