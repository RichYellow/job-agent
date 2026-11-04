import json
import pytest
from httpx import ASGITransport, AsyncClient, Response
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

async def test_update_model_config_persists_changes(api_client):
    client, session_factory = api_client

    async with session_factory() as session:
        session.add(
            ModelConfig(
                name="默认模型",
                provider="openai-compatible",
                base_url="https://old.example.com/v1",
                model_name="old-model",
                api_key_env_name="LLM_API_KEY",
                is_active=True,
            )
        )
        await session.commit()

    response = await client.put(
        "/api/model-config",
        json={
            "base_url": "https://new.example.com/v1/",
            "model_name": " new-model ",
            "allow_page_screenshots": False,
        },
    )

    assert response.status_code == 200
    assert response.json()["base_url"] == (
        "https://new.example.com/v1"
    )
    assert response.json()["model_name"] == "new-model"

    get_response = await client.get("/api/model-config")

    assert get_response.status_code == 200
    assert get_response.json()["base_url"] == (
        "https://new.example.com/v1"
    )
    assert get_response.json()["model_name"] == "new-model"


async def test_screenshot_consent_is_explicit_and_origin_bound(api_client):
    client, session_factory = api_client

    enabled = await client.put(
        "/api/model-config",
        json={
            "base_url": "https://api.example.com/v1/chat/completions",
            "model_name": "vision-model",
            "allow_page_screenshots": True,
        },
    )

    assert enabled.status_code == 200
    assert enabled.json()["allow_page_screenshots"] is True
    async with session_factory() as session:
        config = await session.get(ModelConfig, enabled.json()["id"])
        assert config.screenshot_consent_origin == "https://api.example.com"
        assert config.screenshot_consent_version == 1

    same_origin = await client.put(
        "/api/model-config",
        json={
            "base_url": "https://api.example.com/other/path",
            "model_name": "vision-model",
            "allow_page_screenshots": True,
        },
    )
    assert same_origin.status_code == 200
    assert same_origin.json()["allow_page_screenshots"] is True

    changed_origin = await client.put(
        "/api/model-config",
        json={
            "base_url": "https://other.example.com/v1",
            "model_name": "vision-model",
            "allow_page_screenshots": False,
        },
    )
    assert changed_origin.status_code == 200
    assert changed_origin.json()["allow_page_screenshots"] is False
    async with session_factory() as session:
        config = await session.get(ModelConfig, changed_origin.json()["id"])
        assert config.screenshot_consent_origin is None
        assert config.screenshot_consent_version is None


async def test_model_config_rejects_endpoint_credentials(api_client):
    client, _ = api_client

    response = await client.put(
        "/api/model-config",
        json={
            "base_url": "https://user:secret@api.example.com/v1",
            "model_name": "test-model",
            "allow_page_screenshots": True,
        },
    )

    assert response.status_code == 422
    assert "secret" not in response.text


async def test_update_model_config_rejects_invalid_url(api_client):
    client, _ = api_client

    response = await client.put(
        "/api/model-config",
        json={
            "base_url": "not-a-valid-url",
            "model_name": "test-model",
        },
    )

    assert response.status_code == 422

async def test_llm_api_uses_database_model_config(
    api_client,
    monkeypatch,
    respx_mock,
):
    client, session_factory = api_client

    monkeypatch.setenv("LLM_API_KEY", "fake-test-api-key")
    get_settings.cache_clear()

    async with session_factory() as session:
        session.add(
            ModelConfig(
                name="默认模型",
                provider="openai-compatible",
                base_url="https://database.example.com/v1",
                model_name="database-model",
                api_key_env_name="LLM_API_KEY",
                is_active=True,
            )
        )
        await session.commit()

    mocked_request = respx_mock.post(
        "https://database.example.com/v1/chat/completions"
    ).mock(
        return_value=Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": "数据库配置调用成功"
                        }
                    }
                ]
            },
        )
    )

    response = await client.post(
        "/api/llm/test",
        json={"message": "测试数据库配置"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "model": "database-model",
        "reply": "数据库配置调用成功",
    }
    assert mocked_request.called

    request_body = json.loads(
        mocked_request.calls[0].request.content
    )
    assert request_body["model"] == "database-model"


async def test_settings_page_shows_model_configuration(api_client):
    client, _ = api_client
    response = await client.get("/ui/settings")
    assert response.status_code == 200
    assert "大模型与 API 设置" in response.text
    assert "js/model_settings.js" in response.text
    assert 'id="allow-page-screenshots"' in response.text
    assert "当前授权岗位页的可见截图" in response.text


async def test_update_model_config_creates_missing_config_and_api_key(
    api_client,
    monkeypatch,
    tmp_path,
):
    client, _ = api_client
    env_path = tmp_path / ".env"
    monkeypatch.setattr(
        "app.services.env_config.ENV_FILE_PATH",
        env_path,
    )

    response = await client.put(
        "/api/model-config",
        json={
            "base_url": "https://api.example.com/v1",
            "model_name": "example-model",
            "api_key": "secret-test-key",
        },
    )

    assert response.status_code == 200
    assert response.json()["api_key_configured"] is True
    assert "secret-test-key" not in response.text
    assert "secret-test-key" in env_path.read_text(encoding="utf-8")
