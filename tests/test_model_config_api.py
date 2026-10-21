import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings
from app.database.base import Base
from app.database.models import ModelConfig
from app.database.session import get_db
from app.main import app


@pytest.fixture
async def api_client(tmp_path):
    """为接口测试创建独立的临时数据库。"""

    database_path = tmp_path / "test_model_config_api.db"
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

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    try:
        transport = ASGITransport(app=app)

        async with AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            yield client, session_factory

    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
        await engine.dispose()


async def test_get_model_config_does_not_expose_api_key(
    api_client,
    monkeypatch,
):
    client, session_factory = api_client
    fake_api_key = "secret-key-must-not-appear"

    monkeypatch.setenv("LLM_API_KEY", fake_api_key)
    get_settings.cache_clear()

    async with session_factory() as session:
        session.add(
            ModelConfig(
                name="默认模型",
                provider="openai-compatible",
                base_url="https://api.example.com/v1",
                model_name="test-model",
                api_key_env_name="LLM_API_KEY",
                is_active=True,
            )
        )
        await session.commit()

    response = await client.get("/api/model-config")

    assert response.status_code == 200
    assert response.json()["model_name"] == "test-model"
    assert response.json()["api_key_configured"] is True
    assert response.json()["configured"] is True
    assert fake_api_key not in response.text
    assert "api_key" not in response.json()


async def test_get_model_config_returns_404_when_missing(api_client):
    client, _ = api_client

    response = await client.get("/api/model-config")

    assert response.status_code == 404
    assert response.json() == {
        "detail": "默认模型配置不存在，请先初始化模型配置"
    }