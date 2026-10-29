from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


PROTOCOL_VERSION = 1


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
    adapter_key: str
    authorized_at: datetime


class BrowserConnectionStatus(BrowserExtensionModel):
    protocol_version: Literal[1] = PROTOCOL_VERSION
    connected: bool = False
    authorized_tab: AuthorizedTabState | None = None
    last_heartbeat_at: datetime | None = None


class ProtocolEnvelope(BrowserExtensionModel):
    protocol_version: Literal[1] = PROTOCOL_VERSION
    message_id: str = Field(min_length=1, max_length=100)
    message_type: str = Field(min_length=1, max_length=100)
    task_id: int | None = Field(default=None, gt=0)
    tab_session_id: str | None = Field(default=None, max_length=100)
    timestamp: datetime
    payload: dict = Field(default_factory=dict)
