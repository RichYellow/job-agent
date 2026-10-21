from app.core.config import get_settings
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.repositories.model_config import get_default_model_config
from app.schemas.model_config import ModelConfigResponse


router = APIRouter(
    prefix="/api/model-config",
    tags=["model-config"],
)


@router.get("", response_model=ModelConfigResponse)
async def read_model_config(
    session: AsyncSession = Depends(get_db),
) -> ModelConfigResponse:
    """Read the default model configuration without returning its API key."""

    model_config = await get_default_model_config(session)

    if model_config is None:
        raise HTTPException(
            status_code=404,
            detail="默认模型配置不存在，请先初始化模型配置",
        )

    settings = get_settings()
    api_key = settings.llm_api_key.get_secret_value().strip()
    api_key_configured = bool(
        api_key and api_key != "your-api-key-here"
    )
    model_configured = bool(
        model_config.model_name
        and model_config.model_name != "your-model-name"
    )

    return ModelConfigResponse(
        id=model_config.id,
        name=model_config.name,
        provider=model_config.provider,
        base_url=model_config.base_url,
        model_name=model_config.model_name,
        is_active=model_config.is_active,
        api_key_configured=api_key_configured,
        model_configured=model_configured,
        configured=api_key_configured and model_configured,
    )