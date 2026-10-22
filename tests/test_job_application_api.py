import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    async_sessionmaker,
    create_async_engine,
)

from app.database.base import Base
from app.database.models import Job, Resume
from app.database.session import get_db
from app.main import app


@pytest.fixture
async def application_api_client(tmp_path):
    database_path = tmp_path / "test_job_application.db"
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
            Resume(
                resume_name="测试简历",
                full_name="测试用户",
                skills=["Python"],
                education=[],
                work_experience=[],
                project_experience=[],
                is_default=True,
            )
        )

        session.add(
            Job(
                title="Python 开发工程师",
                company="测试公司",
                requirements=["Python"],
                status="collected",
            )
        )

        await session.commit()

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


async def test_job_application_crud(application_api_client):
    create_response = await application_api_client.post(
        "/api/job-applications",
        json={
            "resume_id": 1,
            "job_id": 1,
            "status": "submitted",
            "channel": "manual",
            "notes": "测试投递",
        },
    )

    assert create_response.status_code == 201
    assert create_response.json()["status"] == "submitted"
    assert create_response.json()["applied_at"] is not None

    application_id = create_response.json()["id"]

    duplicate_response = await application_api_client.post(
        "/api/job-applications",
        json={
            "resume_id": 1,
            "job_id": 1,
        },
    )

    assert duplicate_response.status_code == 409

    list_response = await application_api_client.get(
        "/api/job-applications",
        params={
            "resume_id": 1,
            "status": "submitted",
        },
    )

    assert list_response.status_code == 200
    assert len(list_response.json()) == 1

    update_response = await application_api_client.patch(
        f"/api/job-applications/{application_id}",
        json={
            "status": "interviewing",
            "notes": "已收到面试通知",
        },
    )

    assert update_response.status_code == 200
    assert update_response.json()["status"] == "interviewing"
    assert update_response.json()["notes"] == "已收到面试通知"

    delete_response = await application_api_client.delete(
        f"/api/job-applications/{application_id}"
    )

    assert delete_response.status_code == 204

    missing_response = await application_api_client.get(
        f"/api/job-applications/{application_id}"
    )

    assert missing_response.status_code == 404