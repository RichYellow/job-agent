from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.database.models import ModelConfig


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

    if model_config is None:
        model_config = ModelConfig(
            name="默认模型",
            provider="openai-compatible",
            base_url=settings.llm_base_url,
            model_name=settings.llm_model,
            api_key_env_name="LLM_API_KEY",
            is_active=True,
        )

        session.add(model_config)

    else:
        model_config.provider = "openai-compatible"
        model_config.base_url = settings.llm_base_url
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
) -> ModelConfig:
    """更新默认模型的接口地址和模型名称。"""

    model_config = await get_default_model_config(session)

    if model_config is None:
        model_config = ModelConfig(
            name="默认模型",
            provider="openai-compatible",
            base_url=base_url.rstrip("/"),
            model_name=model_name.strip(),
            api_key_env_name="LLM_API_KEY",
            is_active=True,
        )
        session.add(model_config)
    else:
        model_config.base_url = base_url.rstrip("/")
        model_config.model_name = model_name.strip()

    await session.commit()
    await session.refresh(model_config)

    return model_config
