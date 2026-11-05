from types import SimpleNamespace

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database.base import Base
from app.database.models.model_config import ModelConfig
from app.repositories.model_config import (
    ModelConfigValidationError,
    activate_model_config,
    create_model_config,
    delete_model_config,
    get_default_model_config,
    is_screenshot_upload_allowed,
    list_model_configs,
    save_default_model_config,
    update_default_model_config,
)


@pytest.fixture
async def database_session(tmp_path):
    """
    每个测试使用独立的临时 SQLite 数据库。

    测试结束后，pytest 会自动清理临时文件，
    不会影响 data/jobpilot.db。
    """
    database_path = tmp_path / "test_jobpilot.db"
    database_url = (
        f"sqlite+aiosqlite:///{database_path.resolve().as_posix()}"
    )

    engine = create_async_engine(database_url)
    session_factory = async_sessionmaker(
        bind=engine,
        expire_on_commit=False,
    )

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    async with session_factory() as session:
        yield session

    await engine.dispose()


def make_settings(
    base_url: str = "https://api.example.com/v1",
    model: str = "test-model",
):
    """
    创建测试专用配置，不读取真实 .env，也不包含真实 API Key。
    """
    return SimpleNamespace(
        llm_base_url=base_url,
        llm_model=model,
    )


async def test_save_default_model_config_creates_record(database_session):
    settings = make_settings()

    model_config = await save_default_model_config(
        database_session,
        settings,
    )

    assert model_config.id is not None
    assert model_config.name == "默认模型"
    assert model_config.provider == "openai-compatible"
    assert model_config.base_url == "https://api.example.com/v1"
    assert model_config.model_name == "test-model"
    assert model_config.api_key_env_name == "LLM_API_KEY"
    assert model_config.is_active is True


async def test_get_default_model_config_returns_saved_record(
    database_session,
):
    settings = make_settings()

    saved_config = await save_default_model_config(
        database_session,
        settings,
    )
    loaded_config = await get_default_model_config(database_session)

    assert loaded_config is not None
    assert loaded_config.id == saved_config.id
    assert loaded_config.name == "默认模型"


async def test_save_default_model_config_does_not_duplicate_record(
    database_session,
):
    settings = make_settings()

    first_config = await save_default_model_config(
        database_session,
        settings,
    )
    second_config = await save_default_model_config(
        database_session,
        settings,
    )

    result = await database_session.execute(
        select(func.count()).select_from(ModelConfig)
    )
    record_count = result.scalar_one()

    assert record_count == 1
    assert first_config.id == second_config.id


async def test_save_default_model_config_updates_existing_record(
    database_session,
):
    first_settings = make_settings(
        base_url="https://old.example.com/v1",
        model="old-model",
    )
    updated_settings = make_settings(
        base_url="https://new.example.com/v1",
        model="new-model",
    )

    original_config = await save_default_model_config(
        database_session,
        first_settings,
    )
    updated_config = await save_default_model_config(
        database_session,
        updated_settings,
    )

    assert updated_config.id == original_config.id
    assert updated_config.base_url == "https://new.example.com/v1"
    assert updated_config.model_name == "new-model"


async def test_repository_binds_consent_to_normalized_origin(database_session):
    config = await update_default_model_config(
        database_session,
        base_url="https://API.Example.com:443/v1/chat/completions",
        model_name="vision-model",
        allow_page_screenshots=True,
    )

    assert config.screenshot_consent_origin == "https://api.example.com"
    assert config.screenshot_consent_version == 1
    assert is_screenshot_upload_allowed(config) is True

    config.base_url = "https://api.example.com/another/path"
    assert is_screenshot_upload_allowed(config) is True
    config.base_url = "https://other.example.com/v1"
    assert is_screenshot_upload_allowed(config) is False


async def test_settings_origin_change_clears_existing_consent(database_session):
    config = await update_default_model_config(
        database_session,
        base_url="https://api.example.com/v1",
        model_name="vision-model",
        allow_page_screenshots=True,
    )
    assert is_screenshot_upload_allowed(config) is True

    config = await save_default_model_config(
        database_session,
        make_settings(base_url="https://other.example.com/v1"),
    )

    assert config.screenshot_consent_origin is None
    assert config.screenshot_consent_version is None
    assert is_screenshot_upload_allowed(config) is False


async def test_multiple_model_configs_support_active_switching(
    database_session,
):
    first = await create_model_config(
        database_session,
        name="Model A",
        base_url="https://a.example.com/v1",
        model_name="model-a",
        api_key_env_name="TEST_MODEL_KEY_A",
        timeout_seconds=120,
    )
    second = await create_model_config(
        database_session,
        name="Model B",
        base_url="https://b.example.com/v1",
        model_name="model-b",
        api_key_env_name="TEST_MODEL_KEY_B",
        timeout_seconds=180,
    )

    assert first.is_active is True
    assert second.is_active is False
    assert first.timeout_seconds == 120
    assert second.timeout_seconds == 180

    activated = await activate_model_config(database_session, second.id)
    assert activated.is_active is True

    configs = await list_model_configs(database_session)
    assert [config.name for config in configs] == ["Model B", "Model A"]
    assert (await get_default_model_config(database_session)).id == second.id

    deleted_env = await delete_model_config(database_session, second.id)
    assert deleted_env == "TEST_MODEL_KEY_B"
    remaining = await get_default_model_config(database_session)
    assert remaining is not None
    assert remaining.id == first.id
    assert remaining.is_active is True


async def test_cannot_delete_last_model_config(database_session):
    config = await create_model_config(
        database_session,
        name="Only Model",
        base_url="https://only.example.com/v1",
        model_name="only-model",
        api_key_env_name="TEST_MODEL_KEY_ONLY",
    )

    with pytest.raises(ModelConfigValidationError, match="至少保留"):
        await delete_model_config(database_session, config.id)


async def test_seed_does_not_replace_existing_active_model(database_session):
    active = await create_model_config(
        database_session,
        name="Custom Active",
        base_url="https://custom.example.com/v1",
        model_name="custom-model",
        api_key_env_name="TEST_MODEL_KEY_CUSTOM",
    )

    default = await save_default_model_config(
        database_session,
        make_settings(),
    )

    assert default.is_active is False
    assert (await get_default_model_config(database_session)).id == active.id
