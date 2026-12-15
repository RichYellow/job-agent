import importlib
from datetime import datetime, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import (
    async_sessionmaker,
    create_async_engine,
)

from app.database.base import Base
from app.database.models import Job, JobApplication, Resume
from app.database.session import get_db
from app.main import app


@pytest.fixture
async def application_context(tmp_path):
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

        session.add_all(
            [
                Job(
                    title="Python 开发工程师",
                    company="测试公司",
                    requirements=["Python"],
                    status="collected",
                ),
                Job(
                    title="AI Agent 工程师",
                    company="示例公司",
                    requirements=["LLM"],
                    status="collected",
                ),
            ]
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
            yield client, session_factory

    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


async def test_manual_backfill_creates_confirmed_application(
    application_context,
):
    client, _ = application_context
    response = await client.post(
        "/api/job-applications",
        json={
            "resume_id": 1,
            "job_id": 1,
            "channel": "Boss直聘",
            "applied_at": "2026-10-28T12:00:00Z",
            "notes": "用户已在站外完成投递",
        },
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["source"] == "manual"
    assert payload["status"] == "submitted"
    assert payload["channel"] == "Boss直聘"
    assert payload["applied_at"] == "2026-10-28T12:00:00Z"


@pytest.mark.parametrize(
    "payload",
    [
        {
            "resume_id": 1,
            "job_id": 1,
            "applied_at": "2026-10-28T12:00:00Z",
        },
        {
            "resume_id": 1,
            "job_id": 1,
            "channel": "官网",
        },
        {
            "resume_id": 1,
            "job_id": 1,
            "channel": "官网",
            "applied_at": "2026-10-28T12:00:00Z",
            "source": "full_auto",
        },
    ],
)
async def test_manual_backfill_rejects_missing_facts_or_spoofed_source(
    application_context,
    payload,
):
    client, _ = application_context
    response = await client.post("/api/job-applications", json=payload)
    assert response.status_code == 422


async def test_application_follow_up_uses_approved_statuses(
    application_context,
):
    client, _ = application_context
    created = await client.post(
        "/api/job-applications",
        json={
            "resume_id": 1,
            "job_id": 1,
            "channel": "内推",
            "applied_at": "2026-10-28T12:00:00Z",
        },
    )
    application_id = created.json()["id"]

    updated = await client.patch(
        f"/api/job-applications/{application_id}",
        json={
            "status": "contacting",
            "notes": "招聘方已发起沟通",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "contacting"

    invalid = await client.patch(
        f"/api/job-applications/{application_id}",
        json={"status": "planned"},
    )
    assert invalid.status_code == 422

    listed = await client.get(
        "/api/job-applications",
        params={"status": "contacting"},
    )
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [application_id]


async def test_confirmed_submission_is_idempotent(
    application_context,
):
    _, session_factory = application_context
    submission_module = importlib.import_module(
        "app.services.application_submission"
    )
    create_confirmed_application = (
        submission_module.create_confirmed_application
    )
    applied_at = datetime(2026, 10, 28, 12, 0, tzinfo=timezone.utc)

    async with session_factory() as session:
        first, first_created = await create_confirmed_application(
            session,
            resume_id=1,
            job_id=2,
            source="semi_auto",
            channel="本地模拟站点",
            applied_at=applied_at,
            idempotency_key="task:7:job:2",
        )
        second, second_created = await create_confirmed_application(
            session,
            resume_id=1,
            job_id=2,
            source="semi_auto",
            channel="本地模拟站点",
            applied_at=applied_at,
            idempotency_key="task:7:job:2",
        )
        count = await session.scalar(
            select(func.count(JobApplication.id))
        )

    assert first_created is True
    assert second_created is False
    assert second.id == first.id
    assert count == 1


async def test_application_can_be_deleted(
    application_context,
):
    client, _ = application_context
    created = await client.post(
        "/api/job-applications",
        json={
            "resume_id": 1,
            "job_id": 1,
            "channel": "官网",
            "applied_at": "2026-10-28T12:00:00Z",
        },
    )
    application_id = created.json()["id"]

    deleted = await client.delete(
        f"/api/job-applications/{application_id}"
    )
    assert deleted.status_code == 204

    missing = await client.get(
        f"/api/job-applications/{application_id}"
    )
    assert missing.status_code == 404


async def test_application_url_syncs_with_job_source_url(
    application_context,
):
    client, session_factory = application_context
    async with session_factory() as session:
        job = await session.get(Job, 1)
        assert job is not None
        job.source_url = "https://www.zhipin.com/job_detail/job1.html"
        await session.commit()

    created = await client.post(
        "/api/job-applications",
        json={
            "resume_id": 1,
            "job_id": 1,
            "channel": "Boss直聘",
            "applied_at": "2026-10-28T12:00:00Z",
        },
    )
    assert created.status_code == 201
    assert (
        created.json()["application_url"]
        == "https://www.zhipin.com/job_detail/job1.html"
    )

    updated = await client.patch(
        f"/api/job-applications/{created.json()['id']}",
        json={
            "application_url": "https://www.zhipin.com/job_detail/job1-new.html",
        },
    )
    assert updated.status_code == 200
    assert (
        updated.json()["application_url"]
        == "https://www.zhipin.com/job_detail/job1-new.html"
    )

    async with session_factory() as session:
        refreshed_job = await session.get(Job, 1)
        assert refreshed_job is not None
        assert (
            refreshed_job.source_url
            == "https://www.zhipin.com/job_detail/job1-new.html"
        )


async def test_closed_status_merges_into_rejected(
    application_context,
):
    client, session_factory = application_context
    created = await client.post(
        "/api/job-applications",
        json={
            "resume_id": 1,
            "job_id": 2,
            "channel": "官网",
            "applied_at": "2026-10-28T12:00:00Z",
        },
    )
    application_id = created.json()["id"]

    async with session_factory() as session:
        record = await session.get(JobApplication, application_id)
        assert record is not None
        record.status = "closed"
        await session.commit()

    listed = await client.get(
        "/api/job-applications",
        params={"status": "rejected"},
    )
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["id"] == application_id
    assert listed.json()[0]["status"] == "rejected"

    patched = await client.patch(
        f"/api/job-applications/{application_id}",
        json={"status": "closed"},
    )
    assert patched.status_code == 200
    assert patched.json()["status"] == "rejected"
