from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.database.models import ModelConfig
from app.database.session import get_db
from app.repositories.model_config import (
    get_default_model_config,
    is_screenshot_upload_allowed,
    update_default_model_config,
)
from app.schemas.model_config import (
    ModelConfigResponse,
    ModelConfigUpdate,
)
from app.services.env_config import save_llm_api_key


router = APIRouter(
    prefix="/api/model-config",
    tags=["model-config"],
)


def build_model_config_response(
    model_config: ModelConfig,
) -> ModelConfigResponse:
    """Build a safe response without exposing the API key."""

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
        allow_page_screenshots=is_screenshot_upload_allowed(model_config),
    )


@router.get("", response_model=ModelConfigResponse)
async def read_model_config(
    session: AsyncSession = Depends(get_db),
) -> ModelConfigResponse:
    """Read the default model configuration."""

    model_config = await get_default_model_config(session)

    if model_config is None:
        raise HTTPException(
            status_code=404,
            detail="默认模型配置不存在，请先初始化模型配置",
        )

    return build_model_config_response(model_config)


@router.put("", response_model=ModelConfigResponse)
async def update_model_config(
    request: ModelConfigUpdate,
    session: AsyncSession = Depends(get_db),
) -> ModelConfigResponse:
    """Update the default model configuration."""

    try:
        model_config = await update_default_model_config(
            session=session,
            base_url=request.base_url,
            model_name=request.model_name,
            allow_page_screenshots=request.allow_page_screenshots,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail="模型接口地址无效或包含不允许的认证信息",
        ) from exc

    if request.api_key is not None:
        try:
            save_llm_api_key(
                request.api_key.get_secret_value()
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail=str(exc),
            ) from exc
        get_settings.cache_clear()

    return build_model_config_response(model_config)
