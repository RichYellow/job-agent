from datetime import datetime, timezone

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database.base import Base
from app.database.models import (
    ApplicationAnswerProfile,
    Job,
    JobApplication,
    Resume,
)
from app.repositories.automation_task import (
    create_automation_task,
    get_automation_task_by_id,
    list_automation_task_events,
    pause_running_tasks_for_browser_loss,
)
from app.repositories.job import get_job_by_id
from app.schemas.browser_extension import AuthorizedTabState, ProtocolEnvelope
from app.schemas.automation_task import UniversalJobConfirmation
from app.services.browser_automation import (
    BrowserAutomationError,
    build_fill_plan,
    confirm_universal_job_for_task,
    fill_message_for_task,
    generate_message_for_task,
    handle_browser_event,
    retry_universal_collection_for_task,
    start_semi_auto_task,
)
from app.services.browser_session import BrowserSessionManager


MOCK_URL = "http://127.0.0.1:8000/ui/mock-application"
BOSS_URL = "https://www.zhipin.com/job_detail/abc123.html"
UNIVERSAL_URL = "https://careers.example.com/jobs/123"


class FakeWebSocket:
    def __init__(self):
        self.sent: list[dict] = []
        self.closed: list[tuple[int, str]] = []

    async def send_json(self, payload: dict) -> None:
        self.sent.append(payload)

    async def close(self, code: int, reason: str) -> None:
        self.closed.append((code, reason))


async def connect_mock_tab(
    manager: BrowserSessionManager,
    websocket: FakeWebSocket,
    *,
    url: str = MOCK_URL,
    adapter_key: str | None = "mock",
    collector_key: str | None = None,
) -> None:
    challenge = await manager.issue_pairing_code()
    token = await manager.redeem_pairing_code(challenge.code)
    await manager.attach_connection(token, websocket)
    await manager.authorize_tab(
        AuthorizedTabState(
            tab_session_id="tab-session-1",
            tab_id=42,
            url=url,
            title="模拟申请",
            collector_key=collector_key,
            adapter_key=adapter_key,
            authorized_at=datetime(2026, 10, 29, tzinfo=timezone.utc),
        )
    )


class QueueClient:
    model = "test-model"

    def __init__(self, *responses: str):
        self.responses = list(responses)

    async def generate(self, _prompt: str) -> str:
        return self.responses.pop(0)


def boss_snapshot(**overrides) -> dict:
    data = {
        "adapter_key": "boss",
        "adapter_version": "1.0.0",
        "source_url": BOSS_URL,
        "external_id": "abc123",
        "captured_at": "2026-11-01T08:30:00+00:00",
        "title": "AI Agent 开发工程师",
        "company": "示例科技",
        "location": "杭州",
        "salary_text": "20-30K",
        "salary_min": 20,
        "salary_max": 30,
        "experience_level": "3-5年",
        "education_level": "本科",
        "employment_type": "全职",
        "description": "负责智能体应用开发。",
        "requirements": ["Python", "LLM"],
        "field_confidence": {"title": "explicit"},
    }
    data.update(overrides)
    return data


def universal_response(**overrides) -> dict:
    extraction = {
        "title": "Python 开发工程师",
        "company": "示例科技",
        "location": "杭州",
        "description": "负责平台研发和系统设计",
        "requirements": ["熟悉 Python"],
        "field_evidence": {
            "title": {"confidence": "explicit", "evidence_type": "vision", "excerpt": "Python 开发工程师"},
            "company": {"confidence": "explicit", "evidence_type": "vision", "excerpt": "示例科技"},
            "location": {"confidence": "explicit", "evidence_type": "vision", "excerpt": "杭州"},
            "description": {"confidence": "explicit", "evidence_type": "vision", "excerpt": "负责平台研发和系统设计"},
            "requirements": {"confidence": "explicit", "evidence_type": "vision", "excerpt": "熟悉 Python"},
        },
    }
    extraction.update(overrides.pop("extraction", {}))
    payload = {
        "extraction": extraction,
        "source_url": UNIVERSAL_URL,
        "captured_at": "2026-11-04T00:00:00+00:00",
        "collector_version": "1.0.0",
        "extraction_mode": "vision",
        "used_vision": True,
        "used_text_fallback": False,
        "requires_confirmation": [],
    }
    payload.update(overrides)
    return payload


@pytest.fixture
async def automation_context(tmp_path):
    database_url = (
        "sqlite+aiosqlite:///"
        f"{(tmp_path / 'browser-automation.db').resolve().as_posix()}"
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
        session.add_all(
            [
                ApplicationAnswerProfile(
                    field_key="portfolio",
                    value_json="https://portfolio.example",
                    sensitivity="standard",
                    auto_fill_allowed=True,
                ),
                ApplicationAnswerProfile(
                    field_key="motivation",
                    value_json="不能自动填写的求职动机",
                    sensitivity="personal",
                    auto_fill_allowed=False,
                ),
            ]
        )
        await session.commit()
        task = await create_automation_task(
            session=session,
            mode="semi_auto",
            resume_id=1,
            job_id=1,
            target_url=MOCK_URL,
            adapter_key="mock",
            constraints_json={},
            max_submissions=None,
        )

    try:
        yield session_factory, task.id
    finally:
        await engine.dispose()


def test_fill_plan_maps_resume_and_allowed_answers_only():
    resume = Resume(
        id=7,
        resume_name="产品简历",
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
    answers = [
        ApplicationAnswerProfile(
            field_key="portfolio",
            value_json="https://portfolio.example",
            sensitivity="standard",
            auto_fill_allowed=True,
        ),
        ApplicationAnswerProfile(
            field_key="motivation",
            value_json="不应自动填写",
            sensitivity="personal",
            auto_fill_allowed=False,
        ),
    ]
    fields = [
        {"name": "full_name", "type": "text", "required": True},
        {"name": "email", "type": "email", "required": True},
        {"name": "phone", "type": "tel", "required": True},
        {"name": "location", "type": "text", "required": True},
        {"name": "portfolio", "type": "url", "required": False},
        {"name": "resume", "type": "file", "required": True},
        {"name": "work_authorization", "type": "select", "required": True},
        {"name": "sponsorship", "type": "select", "required": True},
        {"name": "motivation", "type": "textarea", "required": True},
        {"name": "human_confirmation", "type": "checkbox", "required": True},
        {"name": "unknown_required", "type": "text", "required": True},
    ]

    plan = build_fill_plan(resume, answers, fields)

    assert [action["field_name"] for action in plan.actions] == [
        "full_name",
        "email",
        "phone",
        "location",
        "portfolio",
        "resume",
    ]
    assert plan.actions[-1] == {
        "field_name": "resume",
        "action_type": "file",
        "file_url": "/api/resumes/7/pdf",
        "file_name": "产品简历.pdf",
    }
    assert plan.manual_fields == [
        "work_authorization",
        "sponsorship",
        "motivation",
        "human_confirmation",
        "unknown_required",
    ]
    assert plan.resume_file_url == "/api/resumes/7/pdf"


async def test_start_requires_connected_matching_authorized_tab(
    automation_context,
):
    session_factory, task_id = automation_context

    async with session_factory() as session:
        task = await get_automation_task_by_id(session, task_id)
        with pytest.raises(BrowserAutomationError, match="未连接"):
            await start_semi_auto_task(
                session,
                task,
                BrowserSessionManager(),
            )
        assert task.status == "ready"

    mismatch_manager = BrowserSessionManager()
    mismatch_socket = FakeWebSocket()
    await connect_mock_tab(
        mismatch_manager,
        mismatch_socket,
        url="http://127.0.0.1:8000/ui/jobs",
    )
    async with session_factory() as session:
        task = await get_automation_task_by_id(session, task_id)
        with pytest.raises(BrowserAutomationError, match="不一致"):
            await start_semi_auto_task(session, task, mismatch_manager)
        assert task.status == "ready"


async def test_boss_start_requests_current_job_inspection(automation_context):
    session_factory, _ = automation_context
    manager = BrowserSessionManager()
    websocket = FakeWebSocket()
    await connect_mock_tab(
        manager,
        websocket,
        url=BOSS_URL,
        adapter_key="boss",
    )

    async with session_factory() as session:
        task = await create_automation_task(
            session=session,
            mode="semi_auto",
            resume_id=1,
            job_id=None,
            target_url=BOSS_URL,
            adapter_key="boss",
            constraints_json={"match_threshold": 70},
            max_submissions=None,
        )
        task = await start_semi_auto_task(session, task, manager)

    command = websocket.sent[-1]
    assert task.current_step == "inspect_job"
    assert command["message_type"] == "inspect_job"
    assert command["payload"]["page_identity"] == "boss:abc123"


async def test_universal_task_collects_then_analyzes_without_operation_adapter(
    automation_context,
):
    session_factory, _ = automation_context
    manager = BrowserSessionManager()
    websocket = FakeWebSocket()
    await connect_mock_tab(
        manager,
        websocket,
        url=UNIVERSAL_URL,
        collector_key="universal",
        adapter_key=None,
    )

    async with session_factory() as session:
        task = await create_automation_task(
            session=session,
            mode="semi_auto",
            resume_id=1,
            job_id=None,
            target_url=UNIVERSAL_URL,
            collector_key="universal",
            adapter_key=None,
            constraints_json={"match_threshold": 70},
            max_submissions=None,
        )
        task = await start_semi_auto_task(session, task, manager)
        assert task.current_step == "collect_job_page"
        assert websocket.sent[-1]["message_type"] == "collect_job_page"

        event = ProtocolEnvelope(
            message_id="universal-collected-1",
            message_type="job_page_collected",
            task_id=task.id,
            tab_session_id="tab-session-1",
            timestamp=datetime(2026, 11, 4, tzinfo=timezone.utc),
            payload={
                "page_identity": "universal:1234abcd",
                "extraction_response": universal_response(),
            },
        )
        client = QueueClient(
            '{"score":80,"recommendation":"match","summary":"匹配",'
            '"strengths":["Python"],"gaps":[],"suggestions":[]}',
            "您好，我有 Python 项目经验，希望进一步交流。",
        )
        await handle_browser_event(session, event, manager, model_client=client)
        await session.refresh(task)
        job = await get_job_by_id(session, task.job_id)

        assert job.source_platform == "universal"
        assert job.raw_data["source_domain"] == "careers.example.com"
        assert task.status == "waiting_user"
        assert task.current_step == "analysis_ready"
        assert task.draft_payload_json["page_identity"] == "universal:1234abcd"
        assert task.draft_payload_json["job_summary"]["title"] == "Python 开发工程师"
        assert (
            task.draft_payload_json["job_summary"]["field_evidence"]["title"]["evidence_type"]
            == "vision"
        )
        assert len(
            task.draft_payload_json["job_summary"]["field_evidence"]["title"]["excerpt"]
        ) <= 160
        with pytest.raises(BrowserAutomationError, match="操作适配器"):
            await fill_message_for_task(
                session,
                task,
                manager,
                task.draft_payload_json["analysis"]["message_draft"],
            )

        await handle_browser_event(session, event, manager, model_client=QueueClient())
        jobs_count = await session.scalar(select(func.count()).select_from(Job))
        assert jobs_count == 2
        changed_identity = event.model_copy(
            update={
                "message_id": "universal-collected-changed",
                "payload": {
                    **event.payload,
                    "page_identity": "universal:changed",
                },
            }
        )
        with pytest.raises(BrowserAutomationError, match="身份"):
            await handle_browser_event(
                session,
                changed_identity,
                manager,
                model_client=QueueClient(),
            )


async def test_new_universal_task_supersedes_active_task_for_same_job(
    automation_context,
):
    session_factory, _ = automation_context
    manager = BrowserSessionManager()
    await connect_mock_tab(
        manager,
        FakeWebSocket(),
        url=UNIVERSAL_URL,
        collector_key="universal",
        adapter_key=None,
    )

    async with session_factory() as session:
        first = await create_automation_task(
            session=session,
            mode="semi_auto",
            resume_id=1,
            job_id=None,
            target_url=UNIVERSAL_URL,
            collector_key="universal",
            adapter_key=None,
            constraints_json={"match_threshold": 70},
            max_submissions=None,
        )
        first = await start_semi_auto_task(session, first, manager)
        await handle_browser_event(
            session,
            ProtocolEnvelope(
                message_id="first-universal-collected",
                message_type="job_page_collected",
                task_id=first.id,
                tab_session_id="tab-session-1",
                timestamp=datetime(2026, 11, 4, tzinfo=timezone.utc),
                payload={
                    "page_identity": "universal:1234abcd",
                    "extraction_response": universal_response(),
                },
            ),
            manager,
            model_client=QueueClient(
                '{"score":80,"recommendation":"match","summary":"匹配",'
                '"strengths":["Python"],"gaps":[],"suggestions":[]}',
                "您好，希望进一步交流。",
            ),
        )
        await session.refresh(first)
        assert first.status == "waiting_user"
        assert first.job_id is not None

        replacement = await create_automation_task(
            session=session,
            mode="semi_auto",
            resume_id=1,
            job_id=None,
            target_url=UNIVERSAL_URL,
            collector_key="universal",
            adapter_key=None,
            constraints_json={"match_threshold": 70},
            max_submissions=None,
        )
        replacement = await start_semi_auto_task(
            session,
            replacement,
            manager,
        )
        await handle_browser_event(
            session,
            ProtocolEnvelope(
                message_id="replacement-universal-collected",
                message_type="job_page_collected",
                task_id=replacement.id,
                tab_session_id="tab-session-1",
                timestamp=datetime(2026, 11, 4, 1, tzinfo=timezone.utc),
                payload={
                    "page_identity": "universal:1234abcd",
                    "extraction_response": universal_response(),
                },
            ),
            manager,
            model_client=QueueClient(
                '{"score":80,"recommendation":"match","summary":"匹配",'
                '"strengths":["Python"],"gaps":[],"suggestions":[]}',
                "您好，希望进一步交流。",
            ),
        )

        await session.refresh(replacement)
        first = await get_automation_task_by_id(session, first.id)
        assert replacement.status == "waiting_user"
        assert replacement.job_id == first.job_id
        assert first.status == "cancelled"
        assert first.current_step == "superseded"


@pytest.mark.parametrize("missing_hard_field", [False, True])
async def test_universal_low_confidence_or_required_missing_field_needs_confirmation(
    automation_context,
    missing_hard_field,
):
    session_factory, _ = automation_context
    manager = BrowserSessionManager()
    await connect_mock_tab(
        manager,
        FakeWebSocket(),
        url=UNIVERSAL_URL,
        collector_key="universal",
        adapter_key=None,
    )
    response = universal_response()
    constraints = {}
    if missing_hard_field:
        response["extraction"]["field_evidence"]["education_level"] = {
            "confidence": "missing",
            "evidence_type": "visible_text",
            "excerpt": None,
        }
        response["requires_confirmation"] = ["education_level"]
        constraints = {"education_levels": ["本科"]}
    else:
        response["extraction"]["field_evidence"]["title"] = {
            "confidence": "inferred",
            "evidence_type": "vision",
            "excerpt": "Python 开发工程师",
        }
        response["requires_confirmation"] = ["title"]

    async with session_factory() as session:
        task = await create_automation_task(
            session=session,
            mode="semi_auto",
            resume_id=1,
            job_id=None,
            target_url=UNIVERSAL_URL,
            collector_key="universal",
            adapter_key=None,
            constraints_json=constraints,
            max_submissions=None,
        )
        await start_semi_auto_task(session, task, manager)
        await handle_browser_event(
            session,
            ProtocolEnvelope(
                message_id="needs-confirmation",
                message_type="job_page_collected",
                task_id=task.id,
                tab_session_id="tab-session-1",
                timestamp=datetime(2026, 11, 4, tzinfo=timezone.utc),
                payload={
                    "page_identity": "universal:needs-confirmation",
                    "extraction_response": response,
                },
            ),
            manager,
            model_client=QueueClient(),
        )
        await session.refresh(task)

    assert task.job_id is None
    assert task.current_step == "needs_job_confirmation"
    assert task.draft_payload_json["proposed_job"]["title"] == "Python 开发工程师"
    assert all(
        len(item["excerpt"]) <= 160
        for item in task.draft_payload_json["proposed_job"]["field_evidence"].values()
        if item["excerpt"] is not None
    )


async def test_user_confirmation_updates_allowed_fields_and_reruns_analysis(
    automation_context,
):
    session_factory, _ = automation_context
    manager = BrowserSessionManager()
    await connect_mock_tab(
        manager,
        FakeWebSocket(),
        url=UNIVERSAL_URL,
        collector_key="universal",
        adapter_key=None,
    )
    response = universal_response()
    response["extraction"]["field_evidence"]["title"] = {
        "confidence": "inferred",
        "evidence_type": "vision",
        "excerpt": "Python 开发工程师",
    }
    response["requires_confirmation"] = ["title"]

    async with session_factory() as session:
        task = await create_automation_task(
            session=session,
            mode="semi_auto",
            resume_id=1,
            job_id=None,
            target_url=UNIVERSAL_URL,
            collector_key="universal",
            adapter_key=None,
            constraints_json={"match_threshold": 70},
            max_submissions=None,
        )
        await start_semi_auto_task(session, task, manager)
        await handle_browser_event(
            session,
            ProtocolEnvelope(
                message_id="confirm-source",
                message_type="job_page_collected",
                task_id=task.id,
                tab_session_id="tab-session-1",
                timestamp=datetime(2026, 11, 4, tzinfo=timezone.utc),
                payload={
                    "page_identity": "universal:confirm",
                    "extraction_response": response,
                },
            ),
            manager,
            model_client=QueueClient(),
        )
        task = await confirm_universal_job_for_task(
            session,
            task,
            UniversalJobConfirmation(title="高级 Python 开发工程师"),
            QueueClient(
                '{"score":82,"recommendation":"match","summary":"匹配",'
                '"strengths":["Python"],"gaps":[],"suggestions":[]}',
                "您好，我有 Python 项目经验，希望进一步交流。",
            ),
            manager=manager,
        )
        job = await get_job_by_id(session, task.job_id)
        applications = await session.scalar(
            select(func.count()).select_from(JobApplication)
        )

    assert job.title == "高级 Python 开发工程师"
    assert job.company == "示例科技"
    assert job.raw_data["field_evidence"]["title"]["confidence"] == "user_confirmed"
    assert task.current_step == "analysis_ready"
    assert applications == 0


async def test_confirmation_rejects_stale_authorized_tab(automation_context):
    session_factory, _ = automation_context
    manager = BrowserSessionManager()
    await connect_mock_tab(
        manager,
        FakeWebSocket(),
        url=UNIVERSAL_URL,
        collector_key="universal",
        adapter_key=None,
    )
    async with session_factory() as session:
        task = await create_automation_task(
            session=session,
            mode="semi_auto",
            resume_id=1,
            job_id=None,
            target_url=UNIVERSAL_URL,
            collector_key="universal",
            adapter_key=None,
            constraints_json={},
            max_submissions=None,
        )
        task.status = "waiting_user"
        task.current_step = "needs_job_confirmation"
        task.waiting_reason = "needs_job_confirmation"
        task.draft_payload_json = {
            "tab_session_id": "old-session",
            "page_identity": "universal:old",
            "proposed_job": universal_response()["extraction"],
        }
        await session.commit()

        with pytest.raises(BrowserAutomationError, match="过期"):
            await confirm_universal_job_for_task(
                session,
                task,
                UniversalJobConfirmation(title="确认标题"),
                QueueClient(),
                manager=manager,
            )


async def test_universal_task_error_becomes_recoverable_waiting_state(
    automation_context,
):
    session_factory, _ = automation_context
    manager = BrowserSessionManager()
    await connect_mock_tab(
        manager,
        FakeWebSocket(),
        url=UNIVERSAL_URL,
        collector_key="universal",
        adapter_key=None,
    )
    async with session_factory() as session:
        task = await create_automation_task(
            session=session,
            mode="semi_auto",
            resume_id=1,
            job_id=None,
            target_url=UNIVERSAL_URL,
            collector_key="universal",
            adapter_key=None,
            constraints_json={},
            max_submissions=None,
        )
        await start_semi_auto_task(session, task, manager)
        await handle_browser_event(
            session,
            ProtocolEnvelope(
                message_id="extract-failed",
                message_type="task_error",
                task_id=task.id,
                tab_session_id="tab-session-1",
                timestamp=datetime(2026, 11, 4, tzinfo=timezone.utc),
                payload={"code": "screenshot_consent_required"},
            ),
            manager,
        )
        assert task.status == "waiting_user"
        assert task.current_step == "vision_unavailable"
        assert task.error_code == "screenshot_consent_required"
        await retry_universal_collection_for_task(session, task, manager)
        assert task.status == "running"
        assert task.current_step == "collect_job_page"


async def test_same_url_page_identity_change_during_matching_prevents_persist(
    automation_context,
):
    session_factory, _ = automation_context
    manager = BrowserSessionManager()
    await connect_mock_tab(
        manager,
        FakeWebSocket(),
        url=UNIVERSAL_URL,
        collector_key="universal",
        adapter_key=None,
    )

    class IdentityChangingClient(QueueClient):
        async def generate(self, prompt):
            await manager.invalidate_task_page_identity(
                task.id,
                "tab-session-1",
                "universal:next-job",
            )
            return await super().generate(prompt)

    async with session_factory() as session:
        task = await create_automation_task(
            session=session,
            mode="semi_auto",
            resume_id=1,
            job_id=None,
            target_url=UNIVERSAL_URL,
            collector_key="universal",
            adapter_key=None,
            constraints_json={},
            max_submissions=None,
        )
        await start_semi_auto_task(session, task, manager)
        await manager.bind_task_page_identity(
            task.id,
            "tab-session-1",
            "universal:original",
        )
        await handle_browser_event(
            session,
            ProtocolEnvelope(
                message_id="identity-change",
                message_type="job_page_collected",
                task_id=task.id,
                tab_session_id="tab-session-1",
                timestamp=datetime(2026, 11, 4, tzinfo=timezone.utc),
                payload={
                    "page_identity": "universal:original",
                    "extraction_response": universal_response(),
                },
            ),
            manager,
            model_client=IdentityChangingClient(
                '{"score":80,"recommendation":"match","summary":"匹配",'
                '"strengths":[],"gaps":[],"suggestions":[]}',
                "您好",
            ),
        )
        applications = await session.scalar(
            select(func.count()).select_from(JobApplication)
        )
        jobs = await session.scalar(
            select(func.count()).select_from(Job).where(
                Job.source_platform == "universal"
            )
        )

    assert applications == 0
    assert jobs == 0
    assert task.status == "waiting_user"
    assert task.current_step == "page_changed"


async def test_universal_collection_rejects_stale_session_and_invalid_payload(
    automation_context,
):
    session_factory, _ = automation_context
    manager = BrowserSessionManager()
    await connect_mock_tab(
        manager,
        FakeWebSocket(),
        url=UNIVERSAL_URL,
        collector_key="universal",
        adapter_key=None,
    )
    async with session_factory() as session:
        task = await create_automation_task(
            session=session,
            mode="semi_auto",
            resume_id=1,
            job_id=None,
            target_url=UNIVERSAL_URL,
            collector_key="universal",
            adapter_key=None,
            constraints_json={},
            max_submissions=None,
        )
        await start_semi_auto_task(session, task, manager)
        before_jobs = await session.scalar(select(func.count()).select_from(Job))
        before_apps = await session.scalar(select(func.count()).select_from(JobApplication))

        for message_id, tab_session, payload in [
            ("stale-session", "old-session", {"page_identity": "universal:one", "extraction_response": universal_response()}),
            ("bad-extraction", "tab-session-1", {"page_identity": "universal:two", "extraction_response": {"raw": "invalid"}}),
        ]:
            with pytest.raises(BrowserAutomationError):
                await handle_browser_event(
                    session,
                    ProtocolEnvelope(
                        message_id=message_id,
                        message_type="job_page_collected",
                        task_id=task.id,
                        tab_session_id=tab_session,
                        timestamp=datetime(2026, 11, 4, tzinfo=timezone.utc),
                        payload=payload,
                    ),
                    manager,
                    model_client=QueueClient(),
                )
        assert await session.scalar(select(func.count()).select_from(Job)) == before_jobs
        assert await session.scalar(select(func.count()).select_from(JobApplication)) == before_apps

        await manager.authorize_tab(
            AuthorizedTabState(
                tab_session_id="tab-session-1",
                tab_id=42,
                url="https://careers.example.com/jobs/changed",
                title="另一个岗位",
                collector_key="universal",
                adapter_key=None,
                authorized_at=datetime.now(timezone.utc),
            )
        )
        with pytest.raises(BrowserAutomationError, match="地址"):
            await handle_browser_event(
                session,
                ProtocolEnvelope(
                    message_id="changed-url",
                    message_type="job_page_collected",
                    task_id=task.id,
                    tab_session_id="tab-session-1",
                    timestamp=datetime.now(timezone.utc),
                    payload={
                        "page_identity": "universal:changed-url",
                        "extraction_response": universal_response(),
                    },
                ),
                manager,
                model_client=QueueClient(),
            )


async def test_boss_blocker_reason_pauses_for_user(automation_context):
    session_factory, _ = automation_context
    manager = BrowserSessionManager()
    await connect_mock_tab(
        manager,
        FakeWebSocket(),
        url=BOSS_URL,
        adapter_key="boss",
    )
    async with session_factory() as session:
        task = await create_automation_task(
            session=session,
            mode="semi_auto",
            resume_id=1,
            job_id=None,
            target_url=BOSS_URL,
            adapter_key="boss",
            constraints_json={},
            max_submissions=None,
        )
        await start_semi_auto_task(session, task, manager)
        await handle_browser_event(
            session,
            ProtocolEnvelope(
                message_id="captcha-blocker",
                message_type="tab_unavailable",
                task_id=task.id,
                tab_session_id="tab-session-1",
                timestamp=datetime(2026, 11, 1, tzinfo=timezone.utc),
                payload={"reason": "captcha_required"},
            ),
            manager,
        )
        await session.refresh(task)

    assert task.status == "waiting_user"
    assert task.current_step == "captcha_required"
    assert task.waiting_reason == "captcha_required"


async def test_job_inspected_upserts_and_analyzes_without_sensitive_draft(
    automation_context,
):
    session_factory, _ = automation_context
    manager = BrowserSessionManager()
    websocket = FakeWebSocket()
    await connect_mock_tab(
        manager,
        websocket,
        url=BOSS_URL,
        adapter_key="boss",
    )
    client = QueueClient(
        '{"score":70,"recommendation":"weak_match",'
        '"summary":"达到阈值","strengths":["Python"],'
        '"gaps":[],"suggestions":[]}',
        "您好，我有 Python 项目经验，希望进一步了解该岗位。",
    )

    async with session_factory() as session:
        task = await create_automation_task(
            session=session,
            mode="semi_auto",
            resume_id=1,
            job_id=None,
            target_url=BOSS_URL,
            adapter_key="boss",
            constraints_json={"match_threshold": 70},
            max_submissions=None,
        )
        await start_semi_auto_task(session, task, manager)
        event = ProtocolEnvelope(
            message_id="job-inspected-1",
            message_type="job_inspected",
            task_id=task.id,
            tab_session_id="tab-session-1",
            timestamp=datetime(2026, 11, 1, tzinfo=timezone.utc),
            payload={
                "url": BOSS_URL,
                "page_identity": "boss:abc123",
                "snapshot": boss_snapshot(),
            },
        )
        await handle_browser_event(
            session,
            event,
            manager,
            model_client=client,
        )
        await session.refresh(task)

        job = await get_job_by_id(session, task.job_id)

    assert job.external_id == "abc123"
    assert task.status == "waiting_user"
    assert task.current_step == "analysis_ready"
    assert task.draft_payload_json["analysis"]["score"] == 70
    assert task.draft_payload_json["analysis"]["message_draft"].startswith("您好")
    serialized = str(task.draft_payload_json).casefold()
    for forbidden in ("raw_response", "user@example.com", "13800000000", "cookie", "token"):
        assert forbidden not in serialized


async def test_missing_required_job_information_needs_confirmation(
    automation_context,
):
    session_factory, _ = automation_context
    manager = BrowserSessionManager()
    await connect_mock_tab(
        manager,
        FakeWebSocket(),
        url=BOSS_URL,
        adapter_key="boss",
    )
    async with session_factory() as session:
        task = await create_automation_task(
            session=session,
            mode="semi_auto",
            resume_id=1,
            job_id=None,
            target_url=BOSS_URL,
            adapter_key="boss",
            constraints_json={"education_levels": ["本科"]},
            max_submissions=None,
        )
        await start_semi_auto_task(session, task, manager)
        await handle_browser_event(
            session,
            ProtocolEnvelope(
                message_id="missing-education",
                message_type="job_inspected",
                task_id=task.id,
                tab_session_id="tab-session-1",
                timestamp=datetime(2026, 11, 1, tzinfo=timezone.utc),
                payload={
                    "url": BOSS_URL,
                    "page_identity": "boss:abc123",
                    "snapshot": boss_snapshot(
                        education_level=None,
                        field_confidence={"education_level": "missing"},
                    ),
                },
            ),
            manager,
            model_client=QueueClient(),
        )
        await session.refresh(task)

    assert task.current_step == "needs_confirmation"
    assert task.draft_payload_json["analysis"]["score"] is None


async def test_invalid_model_result_pauses_with_safe_analysis_error(
    automation_context,
):
    session_factory, _ = automation_context
    manager = BrowserSessionManager()
    await connect_mock_tab(
        manager,
        FakeWebSocket(),
        url=BOSS_URL,
        adapter_key="boss",
    )
    async with session_factory() as session:
        task = await create_automation_task(
            session=session,
            mode="semi_auto",
            resume_id=1,
            job_id=None,
            target_url=BOSS_URL,
            adapter_key="boss",
            constraints_json={},
            max_submissions=None,
        )
        await start_semi_auto_task(session, task, manager)
        await handle_browser_event(
            session,
            ProtocolEnvelope(
                message_id="invalid-model-result",
                message_type="job_inspected",
                task_id=task.id,
                tab_session_id="tab-session-1",
                timestamp=datetime(2026, 11, 1, tzinfo=timezone.utc),
                payload={
                    "url": BOSS_URL,
                    "page_identity": "boss:abc123",
                    "snapshot": boss_snapshot(),
                },
            ),
            manager,
            model_client=QueueClient("not-json"),
        )
        await session.refresh(task)

    assert task.status == "waiting_user"
    assert task.current_step == "analysis_error"
    assert task.waiting_reason == "analysis_error"
    assert task.draft_payload_json["analysis"]["hard_filter_passed"] is True
    assert task.draft_payload_json["analysis"]["score"] is None
    assert task.draft_payload_json["analysis"]["message_draft"] is None
    assert task.draft_payload_json["analysis_error"] == "model_unavailable"


async def test_job_inspected_rejects_stale_or_mismatched_page(automation_context):
    session_factory, _ = automation_context
    manager = BrowserSessionManager()
    await connect_mock_tab(
        manager,
        FakeWebSocket(),
        url=BOSS_URL,
        adapter_key="boss",
    )
    async with session_factory() as session:
        task = await create_automation_task(
            session=session,
            mode="semi_auto",
            resume_id=1,
            job_id=None,
            target_url=BOSS_URL,
            adapter_key="boss",
            constraints_json={},
            max_submissions=None,
        )
        await start_semi_auto_task(session, task, manager)
        event = ProtocolEnvelope(
            message_id="stale-job",
            message_type="job_inspected",
            task_id=task.id,
            tab_session_id="tab-session-1",
            timestamp=datetime(2026, 11, 1, tzinfo=timezone.utc),
            payload={
                "url": "https://www.zhipin.com/job_detail/changed.html",
                "page_identity": "boss:changed",
                "snapshot": boss_snapshot(
                    source_url="https://www.zhipin.com/job_detail/changed.html",
                    external_id="changed",
                ),
            },
        )
        with pytest.raises(BrowserAutomationError, match="页面|地址|岗位"):
            await handle_browser_event(
                session,
                event,
                manager,
                model_client=QueueClient(),
            )
        assert task.job_id is None


async def prepare_low_score_boss_task(
    session,
    manager,
    *,
    page_identity="boss:abc123",
):
    task = await create_automation_task(
        session=session,
        mode="semi_auto",
        resume_id=1,
        job_id=None,
        target_url=BOSS_URL,
        adapter_key="boss",
        constraints_json={"match_threshold": 70},
        max_submissions=None,
    )
    await start_semi_auto_task(session, task, manager)
    await handle_browser_event(
        session,
        ProtocolEnvelope(
            message_id="low-score-job",
            message_type="job_inspected",
            task_id=task.id,
            tab_session_id="tab-session-1",
            timestamp=datetime(2026, 11, 1, tzinfo=timezone.utc),
            payload={
                "url": BOSS_URL,
                "page_identity": page_identity,
                "snapshot": boss_snapshot(),
            },
        ),
        manager,
        model_client=QueueClient(
            '{"score":69,"recommendation":"weak_match",'
            '"summary":"略低于阈值","strengths":["Python"],'
            '"gaps":[],"suggestions":[]}'
        ),
    )
    await session.refresh(task)
    return task


async def test_fill_accepts_adapter_identity_with_visible_title(
    automation_context,
):
    session_factory, _ = automation_context
    manager = BrowserSessionManager()
    await connect_mock_tab(
        manager,
        FakeWebSocket(),
        url=BOSS_URL,
        adapter_key="boss",
    )
    full_identity = "boss:abc123|AI%20Agent%20%E5%BC%80%E5%8F%91%E5%B7%A5%E7%A8%8B%E5%B8%88"
    async with session_factory() as session:
        task = await prepare_low_score_boss_task(
            session,
            manager,
            page_identity=full_identity,
        )
        task = await generate_message_for_task(
            session,
            task,
            QueueClient("您好，希望进一步交流。"),
        )
        task = await fill_message_for_task(
            session,
            task,
            manager,
            task.draft_payload_json["analysis"]["message_draft"],
        )

    assert task.status == "running"
    assert task.draft_payload_json["page_identity"] == full_identity


async def test_user_can_override_then_fill_message_without_logging_body(
    automation_context,
):
    session_factory, _ = automation_context
    manager = BrowserSessionManager()
    websocket = FakeWebSocket()
    await connect_mock_tab(
        manager,
        websocket,
        url=BOSS_URL,
        adapter_key="boss",
    )
    generated = "您好，我有 Python 项目经验，想进一步了解岗位。"
    edited = "您好，我有 Python 项目经验，希望进一步交流。"

    async with session_factory() as session:
        task = await prepare_low_score_boss_task(session, manager)
        assert task.current_step == "not_recommended"
        task = await generate_message_for_task(
            session,
            task,
            QueueClient(generated),
        )
        assert task.draft_payload_json["analysis"]["overridden_by_user"] is True
        assert task.draft_payload_json["analysis"]["message_draft"] == generated

        task = await fill_message_for_task(
            session,
            task,
            manager,
            edited,
        )
        assert task.status == "running"
        assert websocket.sent[-1]["message_type"] == "fill_message"
        assert websocket.sent[-1]["payload"]["message"] == edited

        events = await list_automation_task_events(session, task.id)
        serialized_events = str([event.metadata_json for event in events])
        assert edited not in serialized_events
        assert events[-2].metadata_json["message_length"] == len(edited)

        await handle_browser_event(
            session,
            ProtocolEnvelope(
                message_id="message-filled-1",
                message_type="message_filled",
                task_id=task.id,
                tab_session_id="tab-session-1",
                timestamp=datetime(2026, 11, 1, tzinfo=timezone.utc),
                payload={"filled": True, "page_identity": "boss:abc123"},
            ),
            manager,
        )
        await session.refresh(task)
        assert task.status == "waiting_user"
        assert task.current_step == "review_before_submit"


async def test_invalid_override_message_keeps_task_waiting(automation_context):
    session_factory, _ = automation_context
    manager = BrowserSessionManager()
    await connect_mock_tab(
        manager,
        FakeWebSocket(),
        url=BOSS_URL,
        adapter_key="boss",
    )
    async with session_factory() as session:
        task = await prepare_low_score_boss_task(session, manager)
        with pytest.raises(BrowserAutomationError, match="消息"):
            await generate_message_for_task(
                session,
                task,
                QueueClient(""),
            )
        await session.refresh(task)

    assert task.status == "waiting_user"
    assert task.current_step == "not_recommended"


async def test_message_fill_reports_unavailable_composer(automation_context):
    session_factory, _ = automation_context
    manager = BrowserSessionManager()
    await connect_mock_tab(
        manager,
        FakeWebSocket(),
        url=BOSS_URL,
        adapter_key="boss",
    )
    async with session_factory() as session:
        task = await prepare_low_score_boss_task(session, manager)
        task = await generate_message_for_task(
            session,
            task,
            QueueClient("您好，希望进一步了解岗位。"),
        )
        task = await fill_message_for_task(
            session,
            task,
            manager,
            task.draft_payload_json["analysis"]["message_draft"],
        )
        await handle_browser_event(
            session,
            ProtocolEnvelope(
                message_id="message-filled-unavailable",
                message_type="message_filled",
                task_id=task.id,
                tab_session_id="tab-session-1",
                timestamp=datetime(2026, 11, 1, tzinfo=timezone.utc),
                payload={"filled": False, "page_identity": "boss:abc123"},
            ),
            manager,
        )
        await session.refresh(task)

    assert task.status == "waiting_user"
    assert task.current_step == "composer_unavailable"
    assert task.waiting_reason == "composer_unavailable"


async def test_full_auto_cannot_use_manual_message_override(automation_context):
    session_factory, _ = automation_context
    async with session_factory() as session:
        task = await create_automation_task(
            session=session,
            mode="full_auto",
            resume_id=1,
            job_id=1,
            target_url=BOSS_URL,
            adapter_key="boss",
            constraints_json={},
            max_submissions=1,
        )
        with pytest.raises(BrowserAutomationError, match="全自动"):
            await generate_message_for_task(
                session,
                task,
                QueueClient("不应生成"),
            )


def boss_submission_event(
    task_id: int,
    *,
    message_id: str = "boss-submission-1",
    url: str = BOSS_URL,
    page_identity: str = "boss:abc123",
    tab_session_id: str = "tab-session-1",
) -> ProtocolEnvelope:
    return ProtocolEnvelope(
        message_id=message_id,
        message_type="submission_confirmed",
        task_id=task_id,
        tab_session_id=tab_session_id,
        timestamp=datetime(2026, 11, 1, tzinfo=timezone.utc),
        payload={"url": url, "page_identity": page_identity},
    )


async def test_boss_confirmed_submission_creates_one_strict_record(
    automation_context,
):
    session_factory, _ = automation_context
    manager = BrowserSessionManager()
    await connect_mock_tab(
        manager,
        FakeWebSocket(),
        url=BOSS_URL,
        adapter_key="boss",
    )
    async with session_factory() as session:
        task = await prepare_low_score_boss_task(session, manager)
        task = await generate_message_for_task(
            session,
            task,
            QueueClient("您好，我有 Python 项目经验，希望进一步交流。"),
        )
        task = await fill_message_for_task(
            session,
            task,
            manager,
            task.draft_payload_json["analysis"]["message_draft"],
        )
        await handle_browser_event(
            session,
            ProtocolEnvelope(
                message_id="boss-filled-before-submit",
                message_type="message_filled",
                task_id=task.id,
                tab_session_id="tab-session-1",
                timestamp=datetime(2026, 11, 1, tzinfo=timezone.utc),
                payload={"filled": True, "page_identity": "boss:abc123"},
            ),
            manager,
        )
        assert await session.scalar(select(func.count(JobApplication.id))) == 0

        await handle_browser_event(
            session,
            boss_submission_event(task.id),
            manager,
        )
        await handle_browser_event(
            session,
            boss_submission_event(task.id, message_id="boss-submission-2"),
            manager,
        )
        await session.refresh(task)
        applications = list((await session.execute(select(JobApplication))).scalars())

    assert task.status == "succeeded"
    assert task.current_step == "submission_confirmed"
    assert task.success_count == 1
    assert len(applications) == 1
    application = applications[0]
    assert application.source == "semi_auto"
    assert application.channel == "boss-extension"
    assert application.status == "submitted"
    assert application.application_url == BOSS_URL
    assert application.idempotency_key == (
        f"automation-task:{task.id}:boss:abc123"
    )


@pytest.mark.parametrize(
    "event",
    [
        boss_submission_event(2, url="https://www.zhipin.com/job_detail/other.html"),
        boss_submission_event(2, page_identity="boss:other"),
        boss_submission_event(2, tab_session_id="old-tab-session"),
    ],
)
async def test_boss_submission_rejects_mismatched_context(
    automation_context,
    event,
):
    session_factory, _ = automation_context
    manager = BrowserSessionManager()
    await connect_mock_tab(
        manager,
        FakeWebSocket(),
        url=BOSS_URL,
        adapter_key="boss",
    )
    async with session_factory() as session:
        task = await prepare_low_score_boss_task(session, manager)
        task = await generate_message_for_task(
            session,
            task,
            QueueClient("您好，希望进一步交流。"),
        )
        task = await fill_message_for_task(
            session,
            task,
            manager,
            task.draft_payload_json["analysis"]["message_draft"],
        )
        await handle_browser_event(
            session,
            ProtocolEnvelope(
                message_id="boss-filled-mismatch-test",
                message_type="message_filled",
                task_id=task.id,
                tab_session_id="tab-session-1",
                timestamp=datetime(2026, 11, 1, tzinfo=timezone.utc),
                payload={"filled": True, "page_identity": "boss:abc123"},
            ),
            manager,
        )
        event.task_id = task.id
        with pytest.raises(BrowserAutomationError):
            await handle_browser_event(session, event, manager)
        assert await session.scalar(select(func.count(JobApplication.id))) == 0

async def test_start_and_form_events_drive_review_state(automation_context):
    session_factory, task_id = automation_context
    manager = BrowserSessionManager()
    websocket = FakeWebSocket()
    await connect_mock_tab(manager, websocket)

    async with session_factory() as session:
        task = await get_automation_task_by_id(session, task_id)
        task = await start_semi_auto_task(session, task, manager)
        assert task.status == "running"
        assert websocket.sent[-1]["message_type"] == "inspect_form"
        assert websocket.sent[-1]["task_id"] == task_id

        inspected = ProtocolEnvelope(
            message_id="inspected-1",
            message_type="form_inspected",
            task_id=task_id,
            tab_session_id="tab-session-1",
            timestamp=datetime(2026, 10, 29, tzinfo=timezone.utc),
            payload={
                "fields": [
                    {"name": "full_name", "type": "text", "required": True},
                    {"name": "resume", "type": "file", "required": True},
                    {"name": "sponsorship", "type": "select", "required": True},
                ]
            },
        )
        await handle_browser_event(session, inspected, manager)

        fill_command = websocket.sent[-1]
        assert fill_command["message_type"] == "fill_form"
        assert [
            action["field_name"]
            for action in fill_command["payload"]["actions"]
        ] == ["full_name", "resume"]
        assert fill_command["payload"]["manual_fields"] == ["sponsorship"]

        filled = ProtocolEnvelope(
            message_id="filled-1",
            message_type="form_filled",
            task_id=task_id,
            tab_session_id="tab-session-1",
            timestamp=datetime(2026, 10, 29, tzinfo=timezone.utc),
            payload={"manual_fields": ["sponsorship"]},
        )
        await handle_browser_event(session, filled, manager)
        await session.refresh(task)
        assert task.status == "waiting_user"
        assert task.current_step == "review_before_submit"
        assert task.waiting_reason == "review_before_submit"


async def test_browser_loss_pauses_running_task_without_application(
    automation_context,
):
    session_factory, task_id = automation_context
    manager = BrowserSessionManager()
    websocket = FakeWebSocket()
    await connect_mock_tab(manager, websocket)

    async with session_factory() as session:
        task = await get_automation_task_by_id(session, task_id)
        await start_semi_auto_task(session, task, manager)
        paused_ids = await pause_running_tasks_for_browser_loss(
            session,
            "browser_disconnected",
        )
        await session.refresh(task)
        application_count = await session.scalar(
            select(func.count(JobApplication.id))
        )

    assert paused_ids == [task_id]
    assert task.status == "waiting_user"
    assert task.waiting_reason == "browser_disconnected"
    assert application_count == 0


async def move_task_to_review(
    session,
    task_id: int,
    manager: BrowserSessionManager,
):
    task = await get_automation_task_by_id(session, task_id)
    await start_semi_auto_task(session, task, manager)
    await handle_browser_event(
        session,
        ProtocolEnvelope(
            message_id="filled-for-review",
            message_type="form_filled",
            task_id=task_id,
            tab_session_id="tab-session-1",
            timestamp=datetime(2026, 10, 29, tzinfo=timezone.utc),
            payload={"manual_fields": ["human_confirmation"]},
        ),
        manager,
    )
    await session.refresh(task)
    return task


def submission_event(
    task_id: int,
    *,
    message_id: str = "submission-1",
    tab_session_id: str = "tab-session-1",
    url: str = MOCK_URL,
) -> ProtocolEnvelope:
    return ProtocolEnvelope(
        message_id=message_id,
        message_type="submission_confirmed",
        task_id=task_id,
        tab_session_id=tab_session_id,
        timestamp=datetime(2026, 10, 29, tzinfo=timezone.utc),
        payload={"url": url},
    )


async def test_confirmed_submission_creates_one_idempotent_application(
    automation_context,
):
    session_factory, task_id = automation_context
    manager = BrowserSessionManager()
    await connect_mock_tab(manager, FakeWebSocket())

    async with session_factory() as session:
        task = await move_task_to_review(session, task_id, manager)
        await handle_browser_event(
            session,
            submission_event(task_id),
            manager,
        )
        await session.refresh(task)
        assert task.status == "succeeded"
        assert task.current_step == "submission_confirmed"
        assert task.success_count == 1

        application = await session.scalar(select(JobApplication))
        assert application is not None
        assert application.status == "submitted"
        assert application.source == "semi_auto"
        assert application.channel == "mock-extension"
        assert application.application_url == MOCK_URL
        assert application.idempotency_key == (
            f"automation-task:{task_id}:submission"
        )

        await handle_browser_event(
            session,
            submission_event(task_id),
            manager,
        )
        await handle_browser_event(
            session,
            submission_event(task_id, message_id="submission-2"),
            manager,
        )
        application_count = await session.scalar(
            select(func.count(JobApplication.id))
        )
        assert application_count == 1


async def test_confirmed_submission_rejects_mismatched_context(
    automation_context,
):
    session_factory, task_id = automation_context
    manager = BrowserSessionManager()
    await connect_mock_tab(manager, FakeWebSocket())

    async with session_factory() as session:
        await move_task_to_review(session, task_id, manager)
        with pytest.raises(BrowserAutomationError, match="不存在"):
            await handle_browser_event(
                session,
                submission_event(task_id + 999),
                manager,
            )
        with pytest.raises(BrowserAutomationError, match="会话不匹配"):
            await handle_browser_event(
                session,
                submission_event(
                    task_id,
                    message_id="wrong-tab",
                    tab_session_id="another-tab",
                ),
                manager,
            )
        with pytest.raises(BrowserAutomationError, match="地址不一致"):
            await handle_browser_event(
                session,
                submission_event(
                    task_id,
                    message_id="wrong-url",
                    url="http://127.0.0.1:8000/ui/jobs",
                ),
                manager,
            )

        job = await get_job_by_id(session, 1)
        job.source_url = "http://127.0.0.1:8000/ui/jobs"
        await session.commit()
        with pytest.raises(BrowserAutomationError, match="岗位.*不一致"):
            await handle_browser_event(
                session,
                submission_event(task_id, message_id="wrong-job"),
                manager,
            )

        application_count = await session.scalar(
            select(func.count(JobApplication.id))
        )
        assert application_count == 0
