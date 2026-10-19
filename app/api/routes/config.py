from fastapi import APIRouter

from app.core.config import get_settings

router = APIRouter(
    prefix="/api/config",
    tags=["config"],
)


@router.get("/status")
async def get_config_status() -> dict[str, str | bool]:
    """检查模型配置是否完整，但不返回 API Key。"""

    settings = get_settings()

    api_key = settings.llm_api_key.get_secret_value()

    api_key_configured = bool(
        api_key
        and api_key != "your-api-key-here"
    )

    model_configured = bool(
        settings.llm_model
        and settings.llm_model != "your-model-name"
    )

    return {
        "configured": api_key_configured and model_configured,
        "base_url": settings.llm_base_url,
        "model": settings.llm_model,
        "api_key_configured": api_key_configured,
        "model_configured": model_configured,
    }