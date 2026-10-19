from fastapi import APIRouter, HTTPException

from app.core.config import get_settings
from app.schemas.llm import LLMTestRequest, LLMTestResponse
from app.services.llm_client import (
    LLMClientError,
    OpenAICompatibleClient,
)

router = APIRouter(
    prefix="/api/llm",
    tags=["llm"],
)


@router.post(
    "/test",
    response_model=LLMTestResponse,
)
async def test_llm_connection(
    request: LLMTestRequest,
) -> LLMTestResponse:
    """测试当前模型配置是否能够正常调用。"""

    settings = get_settings()
    client = OpenAICompatibleClient(settings)

    try:
        reply = await client.generate(request.message)

    except LLMClientError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.message,
        ) from exc

    return LLMTestResponse(
        success=True,
        model=settings.llm_model,
        reply=reply,
    )