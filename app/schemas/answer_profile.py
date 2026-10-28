from datetime import datetime

from pydantic import BaseModel, ConfigDict


AnswerValue = str | bool | int | float | list[str]


class AnswerProfileUpdate(BaseModel):
    value: AnswerValue
    auto_fill_allowed: bool = False


class AnswerProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    field_key: str
    value_json: AnswerValue
    source: str
    verified_at: datetime
    sensitivity: str
    auto_fill_allowed: bool
    created_at: datetime
    updated_at: datetime
