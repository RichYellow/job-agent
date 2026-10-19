from pydantic import BaseModel, Field


class LLMTestRequest(BaseModel):
    """模型连接测试请求。"""

    message: str = Field(
        default="你好，请回复：JobPilot 模型连接成功。",
        min_length=1,
        max_length=2000,
    )


class LLMTestResponse(BaseModel):
    """模型连接测试结果。"""

    success: bool
    model: str
    reply: str