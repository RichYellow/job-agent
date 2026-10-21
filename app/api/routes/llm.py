from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.database.session import get_db
from app.repositories.model_config import get_default_model_config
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
    session: AsyncSession = Depends(get_db),
) -> LLMTestResponse:
    """测试数据库中的默认模型配置是否能够正常调用。"""

    model_config = await get_default_model_config(session)

    if model_config is None:
        raise HTTPException(
            status_code=404,
            detail="默认模型配置不存在，请先初始化模型配置",
        )

    settings = get_settings()

    client = OpenAICompatibleClient(
        settings,
        base_url=model_config.base_url,
        model=model_config.model_name,
    )

    try:
        reply = await client.generate(request.message)

    except LLMClientError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.message,
        ) from exc

    return LLMTestResponse(
        success=True,
        model=model_config.model_name,
        reply=reply,
    )