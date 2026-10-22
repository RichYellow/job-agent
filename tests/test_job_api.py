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
async def job_api_client(tmp_path):
    """Create an isolated database for job API tests."""

    database_path = tmp_path / "test_job_api.db"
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


async def test_job_crud_and_status_filter(job_api_client):
    first_response = await job_api_client.post(
        "/api/jobs",
        json={
            "title": "AI Agent 开发工程师",
            "company": "示例科技",
            "location": "重庆",
            "salary_min": 15000,
            "salary_max": 25000,
            "description": "负责智能体工作流开发。",
            "requirements": ["Python", "FastAPI", "LLM"],
            "status": "collected",
        },
    )

    assert first_response.status_code == 201
    first_job_id = first_response.json()["id"]

    second_response = await job_api_client.post(
        "/api/jobs",
        json={
            "title": "Java 开发工程师",
            "company": "另一家公司",
            "status": "ignored",
        },
    )

    assert second_response.status_code == 201
    second_job_id = second_response.json()["id"]

    filtered_response = await job_api_client.get(
        "/api/jobs",
        params={"status": "collected"},
    )

    assert filtered_response.status_code == 200
    assert len(filtered_response.json()) == 1
    assert filtered_response.json()[0]["id"] == first_job_id

    detail_response = await job_api_client.get(
        f"/api/jobs/{first_job_id}"
    )

    assert detail_response.status_code == 200
    assert detail_response.json()["title"] == (
        "AI Agent 开发工程师"
    )

    update_response = await job_api_client.patch(
        f"/api/jobs/{first_job_id}",
        json={
            "status": "shortlisted",
            "salary_min": 18000,
        },
    )

    assert update_response.status_code == 200
    assert update_response.json()["status"] == "shortlisted"
    assert update_response.json()["salary_min"] == 18000

    delete_response = await job_api_client.delete(
        f"/api/jobs/{second_job_id}"
    )

    assert delete_response.status_code == 204
    assert delete_response.content == b""

    missing_response = await job_api_client.get(
        f"/api/jobs/{second_job_id}"
    )

    assert missing_response.status_code == 404
    assert missing_response.json() == {
        "detail": "岗位不存在"
    }