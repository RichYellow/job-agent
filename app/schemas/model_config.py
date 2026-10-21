from pydantic import BaseModel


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