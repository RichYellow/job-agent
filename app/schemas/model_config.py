from pydantic import BaseModel, Field, SecretStr

class ModelConfigUpdate(BaseModel):
    """Model configuration fields that users can update."""

    base_url: str = Field(min_length=1, max_length=500)
    model_name: str = Field(
        min_length=1,
        max_length=200,
    )
    api_key: SecretStr | None = Field(
        default=None,
        min_length=1,
        max_length=1000,
    )
    allow_page_screenshots: bool = False


class ModelConfigResponse(BaseModel):
    """安全返回给客户端的模型配置摘要。"""

    id: int
    name: str
    provider: str
    base_url: str
    model_name: str
    is_active: bool
    api_key_configured: bool
    model_configured: bool
    configured: bool
    allow_page_screenshots: bool
