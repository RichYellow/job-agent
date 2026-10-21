import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    async_sessionmaker,
    create_async_engine,
)

from app.database.base import Base
from app.database.session import get_db
from app.main import app


@pytest.fixture
async def resume_api_client(tmp_path):
    """Create an isolated database for resume API tests."""

    database_path = tmp_path / "test_resume_api.db"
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
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            yield client

    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


async def test_create_list_and_get_resumes(resume_api_client):
    first_response = await resume_api_client.post(
        "/api/resumes",
        json={
            "resume_name": "第一份简历",
            "full_name": "测试用户",
            "target_position": "Python 开发工程师",
            "skills": ["Python", "FastAPI"],
            "is_default": False,
        },
    )

    assert first_response.status_code == 201
    assert first_response.json()["id"] == 1
    assert first_response.json()["is_default"] is True

    second_response = await resume_api_client.post(
        "/api/resumes",
        json={
            "resume_name": "第二份简历",
            "full_name": "测试用户",
            "target_position": "AI Agent 开发工程师",
            "skills": ["Python", "LLM"],
            "is_default": True,
        },
    )

    assert second_response.status_code == 201
    assert second_response.json()["id"] == 2
    assert second_response.json()["is_default"] is True

    list_response = await resume_api_client.get(
        "/api/resumes"
    )

    assert list_response.status_code == 200

    resumes = list_response.json()

    assert len(resumes) == 2
    assert resumes[0]["id"] == 2
    assert resumes[0]["is_default"] is True
    assert resumes[1]["id"] == 1
    assert resumes[1]["is_default"] is False

    detail_response = await resume_api_client.get(
        "/api/resumes/2"
    )

    assert detail_response.status_code == 200
    assert detail_response.json()["resume_name"] == "第二份简历"


async def test_get_resume_returns_404_when_missing(
    resume_api_client,
):
    response = await resume_api_client.get(
        "/api/resumes/999"
    )

    assert response.status_code == 404
    assert response.json() == {
        "detail": "简历不存在"
    }