from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.schemas.automation_task import AutomationConstraints


class AutomationPreferenceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    constraints: AutomationConstraints


class AutomationPreferenceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    constraints: AutomationConstraints
    updated_at: datetime | None
