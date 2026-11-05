from uuid import uuid4

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from urllib.parse import urlsplit

from app.core.config import Settings
from app.database.models import ModelConfig
from app.services.env_config import (
    DYNAMIC_MODEL_API_KEY_PREFIX,
    read_env_value,
)


SCREENSHOT_CONSENT_VERSION = 1


class ModelConfigValidationError(ValueError):
    """Raised when a model configuration cannot be saved safely."""


class ModelConfigNotFoundError(LookupError):
    """Raised when a requested model configuration does not exist."""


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


def get_model_api_key(config: ModelConfig) -> str:
    """Resolve one configuration's API key from local environment."""

    return read_env_value(config.api_key_env_name).strip()


def is_model_api_key_configured(config: ModelConfig) -> bool:
    api_key = get_model_api_key(config)
    return bool(api_key and api_key != "your-api-key-here")


def new_model_api_key_env_name() -> str:
    return f"{DYNAMIC_MODEL_API_KEY_PREFIX}{uuid4().hex.upper()}"


def _normalized_model_name(name: str) -> str:
    normalized = name.strip()
    if not normalized:
        raise ModelConfigValidationError("配置名称不能为空")
    if len(normalized) > 100:
        raise ModelConfigValidationError("配置名称不能超过 100 个字符")
    return normalized


async def _ensure_unique_config_name(
    session: AsyncSession,
    name: str,
    *,
    exclude_id: int | None = None,
) -> None:
    statement = select(ModelConfig.id).where(
        func.lower(ModelConfig.name) == name.casefold()
    )
    if exclude_id is not None:
        statement = statement.where(ModelConfig.id != exclude_id)
    if (await session.execute(statement)).scalar_one_or_none() is not None:
        raise ModelConfigValidationError("模型配置名称已存在")


def _set_screenshot_consent(
    config: ModelConfig,
    *,
    allow_page_screenshots: bool,
) -> None:
    if allow_page_screenshots:
        config.screenshot_consent_origin = model_endpoint_origin(
            config.base_url
        )
        config.screenshot_consent_version = SCREENSHOT_CONSENT_VERSION
    else:
        config.screenshot_consent_origin = None
        config.screenshot_consent_version = None


async def get_default_model_config(
    session: AsyncSession,
) -> ModelConfig | None:
    """Return the currently active model configuration."""

    statement = select(ModelConfig).where(
        ModelConfig.is_active.is_(True)
    ).order_by(ModelConfig.id.asc()).limit(1)

    result = await session.execute(statement)

    return result.scalar_one_or_none()


async def get_model_config_by_id(
    session: AsyncSession,
    model_config_id: int,
) -> ModelConfig | None:
    return await session.get(ModelConfig, model_config_id)


async def get_model_config_by_name(
    session: AsyncSession,
    name: str,
) -> ModelConfig | None:
    result = await session.execute(
        select(ModelConfig).where(
            func.lower(ModelConfig.name) == name.casefold()
        )
    )
    return result.scalar_one_or_none()


async def list_model_configs(
    session: AsyncSession,
) -> list[ModelConfig]:
    result = await session.execute(
        select(ModelConfig).order_by(
            ModelConfig.is_active.desc(),
            ModelConfig.created_at.asc(),
            ModelConfig.id.asc(),
        )
    )
    return list(result.scalars().all())


async def create_model_config(
    session: AsyncSession,
    *,
    name: str,
    base_url: str,
    model_name: str,
    api_key_env_name: str,
    timeout_seconds: float = 60.0,
    allow_page_screenshots: bool = False,
) -> ModelConfig:
    normalized_name = _normalized_model_name(name)
    await _ensure_unique_config_name(session, normalized_name)
    normalized_base_url = base_url.rstrip("/")
    origin = model_endpoint_origin(normalized_base_url)
    active_result = await session.execute(
        select(ModelConfig.id)
        .where(ModelConfig.is_active.is_(True))
        .limit(1)
    )
    model_config = ModelConfig(
        name=normalized_name,
        provider="openai-compatible",
        base_url=normalized_base_url,
        model_name=model_name.strip(),
        api_key_env_name=api_key_env_name,
        timeout_seconds=timeout_seconds,
        is_active=active_result.scalar_one_or_none() is None,
    )
    if allow_page_screenshots:
        model_config.screenshot_consent_origin = origin
        model_config.screenshot_consent_version = SCREENSHOT_CONSENT_VERSION
    session.add(model_config)
    await session.commit()
    await session.refresh(model_config)
    return model_config


async def update_model_config(
    session: AsyncSession,
    model_config_id: int,
    *,
    name: str,
    base_url: str,
    model_name: str,
    timeout_seconds: float = 60.0,
    allow_page_screenshots: bool = False,
) -> ModelConfig:
    model_config = await get_model_config_by_id(session, model_config_id)
    if model_config is None:
        raise ModelConfigNotFoundError("模型配置不存在")
    normalized_name = _normalized_model_name(name)
    await _ensure_unique_config_name(
        session,
        normalized_name,
        exclude_id=model_config_id,
    )
    model_config.name = normalized_name
    model_config.base_url = base_url.rstrip("/")
    model_config.model_name = model_name.strip()
    model_config.timeout_seconds = timeout_seconds
    _set_screenshot_consent(
        model_config,
        allow_page_screenshots=allow_page_screenshots,
    )
    await session.commit()
    await session.refresh(model_config)
    return model_config


async def activate_model_config(
    session: AsyncSession,
    model_config_id: int,
) -> ModelConfig:
    model_config = await get_model_config_by_id(session, model_config_id)
    if model_config is None:
        raise ModelConfigNotFoundError("模型配置不存在")
    await session.execute(
        update(ModelConfig).values(is_active=False)
    )
    model_config.is_active = True
    await session.commit()
    await session.refresh(model_config)
    return model_config


async def delete_model_config(
    session: AsyncSession,
    model_config_id: int,
) -> str | None:
    model_config = await get_model_config_by_id(session, model_config_id)
    if model_config is None:
        raise ModelConfigNotFoundError("模型配置不存在")
    count_result = await session.execute(
        select(func.count()).select_from(ModelConfig)
    )
    if count_result.scalar_one() <= 1:
        raise ModelConfigValidationError("至少保留一个模型配置")
    was_active = model_config.is_active
    env_name = model_config.api_key_env_name
    await session.delete(model_config)
    await session.commit()
    if was_active:
        next_result = await session.execute(
            select(ModelConfig).order_by(ModelConfig.id.asc()).limit(1)
        )
        next_config = next_result.scalar_one_or_none()
        if next_config is not None:
            next_config.is_active = True
            await session.commit()
    return env_name


async def save_default_model_config(
    session: AsyncSession,
    settings: Settings,
) -> ModelConfig:
    """新增或更新默认模型配置。"""

    model_config = await get_model_config_by_name(session, "默认模型")

    normalized_base_url = settings.llm_base_url.rstrip("/")
    new_origin = model_endpoint_origin(normalized_base_url)
    timeout_seconds = getattr(
        settings,
        "llm_timeout_seconds",
        60.0,
    )
    if model_config is None:
        active_result = await session.execute(
            select(ModelConfig.id)
            .where(ModelConfig.is_active.is_(True))
            .limit(1)
        )
        model_config = ModelConfig(
            name="默认模型",
            provider="openai-compatible",
            base_url=normalized_base_url,
            model_name=settings.llm_model,
            api_key_env_name="LLM_API_KEY",
            timeout_seconds=timeout_seconds,
            is_active=active_result.scalar_one_or_none() is None,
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
        model_config.timeout_seconds = timeout_seconds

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
