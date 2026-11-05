from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from urllib.parse import urlsplit

from app.core.config import Settings
from app.database.models import ModelConfig


SCREENSHOT_CONSENT_VERSION = 1


def model_endpoint_origin(base_url: str) -> str:
    """Return a credential-free normalized HTTP(S) origin."""

    parsed = urlsplit(base_url)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username
        or parsed.password
    ):
        raise ValueError("模型接口地址必须是无认证信息的 HTTP(S) 地址")
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError("模型接口端口无效") from exc
    hostname = parsed.hostname.lower()
    if ":" in hostname:
        hostname = f"[{hostname}]"
    default_port = 443 if parsed.scheme == "https" else 80
    port_suffix = f":{port}" if port and port != default_port else ""
    return f"{parsed.scheme}://{hostname}{port_suffix}"


def is_screenshot_upload_allowed(config: ModelConfig) -> bool:
    try:
        current_origin = model_endpoint_origin(config.base_url)
    except ValueError:
        return False
    return (
        config.screenshot_consent_version == SCREENSHOT_CONSENT_VERSION
        and config.screenshot_consent_origin == current_origin
    )


async def get_default_model_config(
    session: AsyncSession,
) -> ModelConfig | None:
    """读取名称为“默认模型”的配置。"""

    statement = select(ModelConfig).where(
        ModelConfig.name == "默认模型"
    )

    result = await session.execute(statement)

    return result.scalar_one_or_none()


async def save_default_model_config(
    session: AsyncSession,
    settings: Settings,
) -> ModelConfig:
    """新增或更新默认模型配置。"""

    model_config = await get_default_model_config(session)

    normalized_base_url = settings.llm_base_url.rstrip("/")
    new_origin = model_endpoint_origin(normalized_base_url)
    if model_config is None:
        model_config = ModelConfig(
            name="默认模型",
            provider="openai-compatible",
            base_url=normalized_base_url,
            model_name=settings.llm_model,
            api_key_env_name="LLM_API_KEY",
            is_active=True,
        )

        session.add(model_config)

    else:
        if model_config.screenshot_consent_origin != new_origin:
            model_config.screenshot_consent_origin = None
            model_config.screenshot_consent_version = None
        model_config.provider = "openai-compatible"
        model_config.base_url = normalized_base_url
        model_config.model_name = settings.llm_model
        model_config.api_key_env_name = "LLM_API_KEY"
        model_config.is_active = True

    await session.commit()
    await session.refresh(model_config)

    return model_config

async def update_default_model_config(
    session: AsyncSession,
    base_url: str,
    model_name: str,
    allow_page_screenshots: bool = False,
) -> ModelConfig:
    """更新默认模型的接口地址和模型名称。"""

    normalized_base_url = base_url.rstrip("/")
    origin = model_endpoint_origin(normalized_base_url)
    model_config = await get_default_model_config(session)

    if model_config is None:
        model_config = ModelConfig(
            name="默认模型",
            provider="openai-compatible",
            base_url=normalized_base_url,
            model_name=model_name.strip(),
            api_key_env_name="LLM_API_KEY",
            is_active=True,
        )
        session.add(model_config)
    else:
        model_config.base_url = normalized_base_url
        model_config.model_name = model_name.strip()

    if allow_page_screenshots:
        model_config.screenshot_consent_origin = origin
        model_config.screenshot_consent_version = SCREENSHOT_CONSENT_VERSION
    else:
        model_config.screenshot_consent_origin = None
        model_config.screenshot_consent_version = None

    await session.commit()
    await session.refresh(model_config)

    return model_config
