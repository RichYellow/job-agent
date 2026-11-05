from pydantic import BaseModel, ConfigDict, Field, SecretStr

class ModelConfigUpdate(BaseModel):
    """Model configuration fields that users can update."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
    )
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
    timeout_seconds: float = Field(default=60.0, gt=0, le=300)
    allow_page_screenshots: bool = False


class ModelConfigCreate(ModelConfigUpdate):
    """Create one named model configuration."""

    name: str = Field(min_length=1, max_length=100)


class ModelConfigResponse(BaseModel):
    """安全返回给客户端的模型配置摘要。"""

    id: int
    name: str
    provider: str
    base_url: str
    model_name: str
    timeout_seconds: float
    is_active: bool
    api_key_configured: bool
    model_configured: bool
    configured: bool
    allow_page_screenshots: bool
