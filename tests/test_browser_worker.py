import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database.base import Base
from app.database.models import Job, Resume
from app.repositories.automation_task import (
    create_automation_task,
    list_automation_task_events,
    transition_automation_task,
)
from app.workers.browser_worker import (
    BrowserWorkerError,
    process_browser_task,
    validate_worker_target_url,
)


def test_worker_rejects_external_url():
    with pytest.raises(BrowserWorkerError):
        validate_worker_target_url("https://example.com/apply")


async def test_worker_records_form_inspection(tmp_path):
    database_url = (
        "sqlite+aiosqlite:///"
        f"{(tmp_path / 'worker.db').resolve().as_posix()}"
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
                skills=[],
                education=[],
                work_experience=[],
                project_experience=[],
                is_default=True,
            )
        )
        session.add(
            Job(
                title="测试岗位",
                company="测试公司",
                requirements=[],
                status="collected",
            )
        )
        await session.commit()

        task = await create_automation_task(
            session=session,
            mode="semi_auto",
            resume_id=1,
            job_id=1,
            target_url=(
                "http://127.0.0.1:8000/ui/mock-application"
            ),
            adapter_key="mock",
            constraints_json={},
            max_submissions=None,
        )
        task = await transition_automation_task(
            session,
            task,
            "running",
            None,
            None,
            None,
            None,
        )

        async def fake_inspector(url: str, headless: bool):
            assert url.endswith("/ui/mock-application")
            assert headless is True
            return [
                {
                    "tag": "input",
                    "type": "text",
                    "name": "full_name",
                    "label": "姓名",
                    "required": True,
                    "options": [],
                }
            ]

        await process_browser_task(
            session,
            task.id,
            inspector=fake_inspector,
            headless=True,
        )
        await session.refresh(task)
        assert task.status == "waiting_user"
        assert task.waiting_reason == "form_ready"

        events = await list_automation_task_events(session, task.id)
        event_types = [event.event_type for event in events]
        assert "navigation_started" in event_types
        assert "form_inspected" in event_types

    await engine.dispose()
