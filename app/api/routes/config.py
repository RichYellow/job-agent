from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.repositories.model_config import (
    get_default_model_config,
    is_model_api_key_configured,
)

router = APIRouter(
    prefix="/api/config",
    tags=["config"],
)


@router.get("/status")
async def get_config_status(
    session: AsyncSession = Depends(get_db),
) -> dict[str, str | bool]:
    """检查模型配置是否完整，但不返回 API Key。"""

    model_config = await get_default_model_config(session)
    api_key_configured = bool(
        model_config
        and is_model_api_key_configured(model_config)
    )
    model_configured = bool(
        model_config
        and model_config.model_name
        and model_config.model_name != "your-model-name"
    )

    return {
        "configured": api_key_configured and model_configured,
        "base_url": model_config.base_url if model_config else "",
        "model": model_config.model_name if model_config else "",
        "api_key_configured": api_key_configured,
        "model_configured": model_configured,
    }
