import pytest
from datetime import datetime, timezone
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    async_sessionmaker,
    create_async_engine,
)

from app.database.base import Base
from app.database.models import (
    ApplicationTask,
    ApplicationTaskEvent,
    Job,
    Resume,
)
from app.database.session import get_db
from app.api.routes.browser_extension import get_browser_session_manager
from app.main import app
from app.schemas.browser_extension import AuthorizedTabState
from app.services.browser_session import BrowserSessionManager
from app.repositories.automation_task import (
    AutomationTaskTransitionError,
    append_automation_task_event,
    get_automation_task_by_id,
    list_automation_task_events,
    transition_automation_task,
)


MOCK_URL = "http://127.0.0.1:8000/ui/mock-application"


class FakeWebSocket:
    def __init__(self):
        self.sent = []

    async def send_json(self, payload):
        self.sent.append(payload)

    async def close(self, code, reason):
        return None


async def connect_mock_tab(manager: BrowserSessionManager) -> FakeWebSocket:
    websocket = FakeWebSocket()
    challenge = await manager.issue_pairing_code()
    token = await manager.redeem_pairing_code(challenge.code)
    await manager.attach_connection(token, websocket)
    await manager.authorize_tab(
        AuthorizedTabState(
            tab_session_id="api-tab-session",
            tab_id=7,
            url=MOCK_URL,
            title="模拟申请",
            adapter_key="mock",
            authorized_at=datetime.now(timezone.utc),
        )
    )
    return websocket


@pytest.fixture
async def automation_task_client(tmp_path):
    database_path = tmp_path / "test_automation_task.db"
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
                skills=[],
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
                    requirements=[],
                    status="collected",
                ),
                Job(
                    title="AI Agent 工程师",
                    company="示例公司",
                    requirements=[],
                    status="collected",
                ),
            ]
        )
        await session.commit()

    async def override_get_db():
        async with session_factory() as session:
            yield session

    browser_manager = BrowserSessionManager()
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_browser_session_manager] = (
        lambda: browser_manager
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            yield client, session_factory, browser_manager
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


async def test_create_and_get_automation_task(
    automation_task_client,
):
    client, _, _ = automation_task_client
    response = await client.post(
        "/api/automation-tasks",
        json={
            "mode": "semi_auto",
            "resume_id": 1,
            "job_id": 1,
            "target_url": "https://example.com/apply",
            "adapter_key": "example",
        },
    )
    assert response.status_code == 201
    payload = response.json()
    assert "application_id" not in payload
    assert payload["mode"] == "semi_auto"
    assert payload["resume_id"] == 1
    assert payload["job_id"] == 1
    assert payload["status"] == "ready"
    assert payload["target_url"] == "https://example.com/apply"
    assert payload["collector_key"] == "example"
    assert payload["adapter_key"] == "example"
    assert payload["constraints"] == {}

    get_response = await client.get(
        f"/api/automation-tasks/{payload['id']}"
    )
    assert get_response.status_code == 200
    assert get_response.json() == payload


async def test_create_universal_collection_task_without_operation_adapter(
    automation_task_client,
):
    client, _, _ = automation_task_client

    response = await client.post(
        "/api/automation-tasks",
        json={
            "mode": "semi_auto",
            "resume_id": 1,
            "target_url": "https://careers.example.com/jobs/123",
            "collector_key": "universal",
            "adapter_key": None,
        },
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["job_id"] is None
    assert payload["collector_key"] == "universal"
    assert payload["adapter_key"] is None


async def test_rejects_page_reading_task_without_collector(
    automation_task_client,
):
    client, _, _ = automation_task_client

    response = await client.post(
        "/api/automation-tasks",
        json={
            "mode": "semi_auto",
            "resume_id": 1,
            "target_url": "https://careers.example.com/jobs/123",
        },
    )

    assert response.status_code == 422


async def test_rejects_duplicate_active_task(
    automation_task_client,
):
    client, _, _ = automation_task_client
    payload = {
        "mode": "semi_auto",
        "resume_id": 1,
        "job_id": 1,
        "target_url": "https://example.com/apply",
    }
    first = await client.post(
        "/api/automation-tasks",
        json=payload,
    )
    assert first.status_code == 201

    duplicate = await client.post(
        "/api/automation-tasks",
        json=payload,
    )
    assert duplicate.status_code == 409


async def test_automation_tasks_support_server_side_pagination(
    automation_task_client,
):
    client, _, _ = automation_task_client
    created_ids = []
    for index in range(7):
        response = await client.post(
            "/api/automation-tasks",
            json={
                "mode": "semi_auto",
                "resume_id": 1,
                "target_url": f"https://careers.example.com/jobs/{index}",
                "collector_key": "universal",
            },
        )
        assert response.status_code == 201
        created_ids.append(response.json()["id"])

    response = await client.get(
        "/api/automation-tasks/page",
        params={
            "include_terminal": "true",
            "page": 2,
            "page_size": 3,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 7
    assert payload["page"] == 2
    assert payload["page_size"] == 3
    assert payload["total_pages"] == 3
    assert len(payload["items"]) == 3
    assert [item["id"] for item in payload["items"]] == list(
        reversed(created_ids[1:4])
    )


async def test_automation_task_pagination_validates_page_size(
    automation_task_client,
):
    client, _, _ = automation_task_client
    response = await client.get(
        "/api/automation-tasks/page",
        params={"page": 1, "page_size": 51},
    )

    assert response.status_code == 422


async def test_clear_useless_events_removes_retry_noise_and_keeps_valid_events(
    automation_task_client,
):
    client, session_factory, _ = automation_task_client
    active = await client.post(
        "/api/automation-tasks",
        json={
            "mode": "semi_auto",
            "resume_id": 1,
            "job_id": 1,
            "target_url": "https://careers.example.com/jobs/active",
            "collector_key": "universal",
        },
    )
    terminal = await client.post(
        "/api/automation-tasks",
        json={
            "mode": "semi_auto",
            "resume_id": 1,
            "job_id": 2,
            "target_url": "https://careers.example.com/jobs/terminal",
            "collector_key": "universal",
        },
    )
    unresolved_failed = await client.post(
        "/api/automation-tasks",
        json={
            "mode": "semi_auto",
            "resume_id": 1,
            "target_url": "https://careers.example.com/jobs/unresolved",
            "collector_key": "universal",
        },
    )
    unresolved_ready = await client.post(
        "/api/automation-tasks",
        json={
            "mode": "semi_auto",
            "resume_id": 1,
            "target_url": "https://careers.example.com/jobs/ready",
            "collector_key": "universal",
        },
    )
    active_id = active.json()["id"]
    terminal_id = terminal.json()["id"]
    unresolved_failed_id = unresolved_failed.json()["id"]
    unresolved_ready_id = unresolved_ready.json()["id"]

    async with session_factory() as session:
        active_task = await session.get(ApplicationTask, active_id)
        active_task.status = "running"
        terminal_task = await session.get(ApplicationTask, terminal_id)
        terminal_task.status = "failed"
        terminal_task.current_step = "collection_error"
        unresolved_failed_task = await session.get(
            ApplicationTask,
            unresolved_failed_id,
        )
        unresolved_failed_task.status = "waiting_user"
        unresolved_failed_task.current_step = "page_changed"
        session.add_all(
            [
                ApplicationTaskEvent(
                    task_id=terminal_id,
                    sequence=2,
                    event_type="status_changed",
                    message="岗位页面读取失败，等待用户重试",
                    metadata_json={},
                ),
                ApplicationTaskEvent(
                    task_id=terminal_id,
                    sequence=3,
                    event_type="status_changed",
                    message="任务最终失败",
                    metadata_json={},
                ),
                ApplicationTaskEvent(
                    task_id=active_id,
                    sequence=2,
                    event_type="status_changed",
                    message="岗位页面已变化，需要重新分析",
                    metadata_json={},
                ),
                ApplicationTaskEvent(
                    task_id=active_id,
                    sequence=3,
                    event_type="status_changed",
                    message="用户已重新处理页面",
                    metadata_json={},
                ),
                ApplicationTaskEvent(
                    task_id=unresolved_failed_id,
                    sequence=2,
                    event_type="status_changed",
                    message="岗位页面读取失败，等待用户重试",
                    metadata_json={},
                ),
            ]
        )
        await session.commit()

    cleaned = await client.post(
        "/api/automation-tasks/events/cleanup"
    )

    assert cleaned.status_code == 200
    assert cleaned.json() == {
        "deleted_events": 5,
        "affected_tasks": 3,
        "deleted_tasks": 1,
    }

    terminal_events = await client.get(
        f"/api/automation-tasks/{terminal_id}/events"
    )
    active_events = await client.get(
        f"/api/automation-tasks/{active_id}/events"
    )
    unresolved_failed_task = await client.get(
        f"/api/automation-tasks/{unresolved_failed_id}"
    )
    unresolved_ready_events = await client.get(
        f"/api/automation-tasks/{unresolved_ready_id}/events"
    )
    assert [event["sequence"] for event in terminal_events.json()] == [3]
    assert [event["sequence"] for event in active_events.json()] == [1, 3]
    assert unresolved_failed_task.status_code == 404
    assert [
        event["sequence"]
        for event in unresolved_ready_events.json()
    ] == [1]

    cleaned_again = await client.post(
        "/api/automation-tasks/events/cleanup"
    )
    assert cleaned_again.json() == {
        "deleted_events": 0,
        "affected_tasks": 0,
        "deleted_tasks": 0,
    }


async def test_automation_task_missing_resources(
    automation_task_client,
):
    client, _, _ = automation_task_client
    missing_resume = await client.post(
        "/api/automation-tasks",
        json={
            "mode": "semi_auto",
            "resume_id": 999,
            "job_id": 1,
            "target_url": "https://example.com/apply",
        },
    )
    assert missing_resume.status_code == 404

    missing_job = await client.post(
        "/api/automation-tasks",
        json={
            "mode": "semi_auto",
            "resume_id": 1,
            "job_id": 999,
            "target_url": "https://example.com/apply",
        },
    )
    assert missing_job.status_code == 404

    missing_task = await client.get(
        "/api/automation-tasks/999"
    )
    assert missing_task.status_code == 404


async def test_automation_task_validates_mode_requirements(
    automation_task_client,
):
    client, _, _ = automation_task_client
    semi_without_job = await client.post(
        "/api/automation-tasks",
        json={"mode": "semi_auto", "resume_id": 1},
    )
    assert semi_without_job.status_code == 422

    full_without_limit = await client.post(
        "/api/automation-tasks",
        json={"mode": "full_auto", "resume_id": 1},
    )
    assert full_without_limit.status_code == 422

    full_with_zero_limit = await client.post(
        "/api/automation-tasks",
        json={
            "mode": "full_auto",
            "resume_id": 1,
            "max_submissions": 0,
        },
    )
    assert full_with_zero_limit.status_code == 422

    valid_full = await client.post(
        "/api/automation-tasks",
        json={
            "mode": "full_auto",
            "resume_id": 1,
            "adapter_key": "experimental",
            "max_submissions": 5,
            "constraints": {
                "include_keywords": ["Python"],
                "locations": ["重庆"],
            },
        },
    )
    assert valid_full.status_code == 201
    assert valid_full.json()["max_submissions"] == 5
    assert valid_full.json()["constraints"]["locations"] == ["重庆"]


async def test_browser_resume_options_are_minimal(automation_task_client):
    client, _, _ = automation_task_client

    response = await client.get("/api/browser-extension/resume-options")

    assert response.status_code == 200
    assert response.json() == [
        {
            "id": 1,
            "resume_name": "测试简历",
            "target_position": None,
            "is_default": True,
        }
    ]
    serialized = response.text.casefold()
    for sensitive_name in (
        "full_name",
        "phone",
        "email",
        "summary",
        "skills",
        "work_experience",
    ):
        assert sensitive_name not in serialized


async def test_boss_task_can_start_without_existing_job(automation_task_client):
    client, _, _ = automation_task_client
    target_url = "https://www.zhipin.com/job_detail/abc123.html"

    response = await client.post(
        "/api/automation-tasks",
        json={
            "mode": "semi_auto",
            "resume_id": 1,
            "target_url": target_url,
            "adapter_key": "boss",
            "constraints": {"match_threshold": 75},
        },
    )

    assert response.status_code == 201
    assert response.json()["job_id"] is None
    assert response.json()["target_url"] == target_url
    assert response.json()["draft"] == {}


@pytest.mark.parametrize(
    "target_url",
    [
        "http://www.zhipin.com/job_detail/abc123.html",
        "https://zhipin.com/job_detail/abc123.html",
        "https://www.zhipin.com/web/geek/job",
        "https://www.zhipin.com.evil.example/job_detail/abc123.html",
    ],
)
async def test_boss_task_rejects_unverified_page(
    automation_task_client,
    target_url,
):
    client, _, _ = automation_task_client
    response = await client.post(
        "/api/automation-tasks",
        json={
            "mode": "semi_auto",
            "resume_id": 1,
            "target_url": target_url,
            "adapter_key": "boss",
        },
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "payload",
    [
        {"action": "generate_message", "message": "不能同时提交"},
        {"action": "fill_message"},
        {"action": "fill_message", "message": ""},
        {"action": "fill_message", "message": "字" * 501},
        {"action": "confirm_job"},
        {"action": "start", "job_fields": {"title": "不能附带"}},
        {"action": "confirm_job", "job_fields": {"api_key": "secret"}},
    ],
)
async def test_automation_message_actions_validate_payload(
    automation_task_client,
    payload,
):
    client, _, _ = automation_task_client
    created = await client.post(
        "/api/automation-tasks",
        json={
            "mode": "semi_auto",
            "resume_id": 1,
            "job_id": 1,
            "target_url": MOCK_URL,
            "adapter_key": "mock",
        },
    )

    response = await client.post(
        f"/api/automation-tasks/{created.json()['id']}/actions",
        json=payload,
    )

    assert response.status_code == 422


async def test_automation_task_transitions_and_events(
    automation_task_client,
):
    client, session_factory, browser_manager = automation_task_client
    websocket = await connect_mock_tab(browser_manager)
    created = await client.post(
        "/api/automation-tasks",
        json={
            "mode": "semi_auto",
            "resume_id": 1,
            "job_id": 1,
            "target_url": MOCK_URL,
            "adapter_key": "mock",
        },
    )
    task_id = created.json()["id"]

    invalid = await client.post(
        f"/api/automation-tasks/{task_id}/actions",
        json={"action": "continue"},
    )
    assert invalid.status_code == 409

    started = await client.post(
        f"/api/automation-tasks/{task_id}/actions",
        json={"action": "start"},
    )
    assert started.status_code == 200
    assert started.json()["status"] == "running"
    assert websocket.sent[-1]["message_type"] == "inspect_form"

    async with session_factory() as session:
        task = await get_automation_task_by_id(session, task_id)
        with pytest.raises(AutomationTaskTransitionError):
            await transition_automation_task(
                session=session,
                task=task,
                new_status="waiting_user",
                current_step="captcha",
                waiting_reason=None,
                error_code=None,
                message="等待用户处理",
            )
        task = await transition_automation_task(
            session=session,
            task=task,
            new_status="waiting_user",
            current_step="captcha",
            waiting_reason="captcha_required",
            error_code=None,
            message="等待用户处理验证码",
        )
        assert task.waiting_reason == "captcha_required"

    events = await client.get(
        f"/api/automation-tasks/{task_id}/events"
    )
    assert events.status_code == 200
    payload = events.json()
    assert [event["sequence"] for event in payload] == [1, 2, 3]
    assert payload[-1]["metadata_json"]["to_status"] == "waiting_user"

    active_tasks = await client.get(
        "/api/automation-tasks"
    )
    assert active_tasks.status_code == 200
    assert active_tasks.json()[0]["id"] == task_id

    resumed = await client.post(
        f"/api/automation-tasks/{task_id}/actions",
        json={"action": "continue"},
    )
    assert resumed.status_code == 200

    cancelled = await client.post(
        f"/api/automation-tasks/{task_id}/actions",
        json={"action": "cancel"},
    )
    assert cancelled.status_code == 200

    terminal_transition = await client.post(
        f"/api/automation-tasks/{task_id}/actions",
        json={"action": "start"},
    )
    assert terminal_transition.status_code == 409

    active_tasks = await client.get(
        "/api/automation-tasks"
    )
    assert active_tasks.json() == []


async def test_start_rejects_when_browser_is_not_ready(
    automation_task_client,
):
    client, _, _ = automation_task_client
    created = await client.post(
        "/api/automation-tasks",
        json={
            "mode": "semi_auto",
            "resume_id": 1,
            "job_id": 1,
            "target_url": MOCK_URL,
            "adapter_key": "mock",
        },
    )
    task_id = created.json()["id"]

    started = await client.post(
        f"/api/automation-tasks/{task_id}/actions",
        json={"action": "start"},
    )

    assert started.status_code == 409
    assert "未连接" in started.json()["detail"]
    task = await client.get(f"/api/automation-tasks/{task_id}")
    assert task.json()["status"] == "ready"


async def test_automation_task_events_redact_secrets(
    automation_task_client,
):
    client, session_factory, _ = automation_task_client
    created = await client.post(
        "/api/automation-tasks",
        json={
            "mode": "semi_auto",
            "resume_id": 1,
            "job_id": 1,
            "target_url": "https://example.com/apply",
        },
    )
    task_id = created.json()["id"]

    async with session_factory() as session:
        await append_automation_task_event(
            session,
            task_id,
            "diagnostic",
            "测试脱敏",
            {
                "api_key": "sk-secret",
                "nested": {
                    "token": "token-value",
                    "cookie": "session=value",
                    "secret": "hidden",
                    "safe": "visible",
                },
            },
        )
        events = await list_automation_task_events(session, task_id)

    metadata = events[-1].metadata_json
    assert metadata["api_key"] == "[REDACTED]"
    assert metadata["nested"] == {
        "token": "[REDACTED]",
        "cookie": "[REDACTED]",
        "secret": "[REDACTED]",
        "safe": "visible",
    }
