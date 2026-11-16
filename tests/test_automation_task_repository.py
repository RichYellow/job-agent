import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database.base import Base
from app.database.models import Job, Resume
from app.repositories import automation_task as repository


MOCK_URL = "http://127.0.0.1:8000/ui/mock-application"


@pytest.fixture
async def automation_repository_session(tmp_path):
    database_url = (
        "sqlite+aiosqlite:///"
        f"{(tmp_path / 'automation-task-repository.db').resolve().as_posix()}"
    )
    engine = create_async_engine(database_url)
    session_factory = async_sessionmaker(
        bind=engine,
        expire_on_commit=False,
    )

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    try:
        async with session_factory() as session:
            session.add(
                Resume(
                    resume_name="测试简历",
                    full_name="测试用户",
                    email="user@example.com",
                    phone="13800000000",
                    location="重庆",
                    skills=[],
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
                    requirements=[],
                    source_url=MOCK_URL,
                    status="collected",
                )
            )
            await session.commit()
            yield session
    finally:
        await engine.dispose()


async def test_unrelated_integrity_error_is_not_reported_as_active_task(
    automation_repository_session,
):
    session = automation_repository_session

    with pytest.raises(IntegrityError):
        await repository.create_automation_task(
            session=session,
            mode="semi_auto",
            resume_id=1,
            job_id=1,
            target_url=MOCK_URL,
            adapter_key="mock",
            constraints_json={},
            max_submissions=0,
        )


async def test_unique_active_task_race_is_reported_as_active_task(
    automation_repository_session,
    monkeypatch,
):
    session = automation_repository_session
    arguments = {
        "session": session,
        "mode": "semi_auto",
        "resume_id": 1,
        "job_id": 1,
        "target_url": MOCK_URL,
        "adapter_key": "mock",
        "constraints_json": {},
        "max_submissions": None,
    }
    await repository.create_automation_task(**arguments)

    original_lookup = repository.get_active_task_for_target
    lookup_count = 0

    async def simulate_concurrent_creation(*args, **kwargs):
        nonlocal lookup_count
        lookup_count += 1
        if lookup_count == 1:
            return None
        return await original_lookup(*args, **kwargs)

    monkeypatch.setattr(
        repository,
        "get_active_task_for_target",
        simulate_concurrent_creation,
    )

    with pytest.raises(repository.ActiveAutomationTaskError):
        await repository.create_automation_task(**arguments)

    assert lookup_count == 2
