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
async def job_import_client(tmp_path, monkeypatch):
    database_path = tmp_path / "test_job_import.db"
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
        session.add(
            ModelConfig(
                name="默认模型",
                provider="openai-compatible",
                base_url="https://model.example.com/v1",
                model_name="test-model",
                api_key_env_name="LLM_API_KEY",
                is_active=True,
            )
        )
        await session.commit()

    monkeypatch.setenv(
        "LLM_API_KEY",
        "fake-job-import-key",
    )
    get_settings.cache_clear()

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            yield client

    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
        await engine.dispose()


async def test_import_job_from_raw_text(
    job_import_client,
    respx_mock,
):
    respx_mock.post(
        "https://model.example.com/v1/chat/completions"
    ).mock(
        return_value=Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": """
                            {
                              "title": "Python开发工程师",
                              "company": "测试公司",
                              "location": "重庆",
                              "salary_min": 15000,
                              "salary_max": 25000,
                              "salary_period": "month",
                              "currency": "CNY",
                              "description": "负责Python开发",
                              "requirements": ["Python", "FastAPI"],
                              "benefits": ["五险一金"],
                              "source_platform": null,
                              "source_url": null,
                              "external_id": null,
                              "employment_type": "full-time",
                              "experience_level": "1-3年",
                              "education_level": "本科",
                              "status": "collected",
                              "published_at": null,
                              "raw_data": null
                            }
                            """
                        }
                    }
                ]
            },
        )
    )

    original_text = (
        "测试公司招聘Python开发工程师，工作地点重庆，"
        "薪资15K-25K，要求熟悉Python和FastAPI。"
    )

    response = await job_import_client.post(
        "/api/jobs/import-text",
        json={
            "raw_text": original_text,
            "source_platform": "manual-text",
            "source_url": "https://jobs.example.com/123",
        },
    )

    assert response.status_code == 201

    job = response.json()

    assert job["title"] == "Python开发工程师"
    assert job["salary_min"] == 15000
    assert job["salary_max"] == 25000
    assert job["source_platform"] == "manual-text"
    assert job["source_url"] == "https://jobs.example.com/123"
    assert job["raw_data"]["original_text"] == original_text

    list_response = await job_import_client.get("/api/jobs")

    assert list_response.status_code == 200
    assert len(list_response.json()) == 1