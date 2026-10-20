from app.core.config import get_settings
from app.database.init_db import init_database
from app.database.session import AsyncSessionLocal, engine
from app.repositories.model_config import save_default_model_config


async def seed_default_model_config() -> None:
    """保存当前.env中的非敏感模型配置。"""

    await init_database()

    settings = get_settings()

    async with AsyncSessionLocal() as session:
        model_config = await save_default_model_config(
            session=session,
            settings=settings,
        )

        print("模型配置保存成功")
        print(f"ID：{model_config.id}")
        print(f"名称：{model_config.name}")
        print(f"提供商：{model_config.provider}")
        print(f"Base URL：{model_config.base_url}")
        print(f"模型：{model_config.model_name}")
        print(f"密钥来源：{model_config.api_key_env_name}")

    await engine.dispose()