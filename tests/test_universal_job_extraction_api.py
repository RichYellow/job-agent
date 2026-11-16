import json
from datetime import datetime, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api.dependencies import get_browser_session_manager
from app.api.routes.browser_extension import (
    _normalized_page_url,
    get_universal_job_client_factory,
)
from app.database.base import Base
from app.database.models import ApplicationTask, ApplicationTaskEvent, ModelConfig
from app.database.session import get_db
from app.main import app
from app.schemas.browser_extension import AuthorizedTabState
from app.schemas.universal_job import UniversalPageEvidence
from app.services.browser_session import BrowserSessionManager
from app.services.universal_job_extraction import universal_page_identity


SOURCE_URL = "https://careers.example.com/jobs/123"
RAW_MARKER = "RAW_PAGE_EVIDENCE_MUST_NOT_PERSIST"


def test_51job_page_url_normalization_ignores_dynamic_tracking():
    first = _normalized_page_url(
        "https://jobs.51job.com/beijing-dxq/173749205.html"
        "?s=home&t=0_0&req=first"
    )
    second = _normalized_page_url(
        "https://jobs.51job.com/beijing-dxq/173749205.html"
        "?req=second&t=1_2&s=another-entry"
    )

    assert first == second


class FakeWebSocket:
    async def close(self, code, reason):
        return None


class FakeModelClient:
    def __init__(self):
        self.vision_calls = 0

    async def generate_with_images(
        self,
        prompt,
        images,
        *,
        mime_type="image/png",
        response_format=None,
    ):
        self.vision_calls += 1
        return json.dumps(
            {
                "title": "Python 开发工程师",
                "company": "示例科技",
                "description": "负责平台研发和系统设计",
                "requirements": ["熟悉 Python"],
                "field_evidence": {
                    "title": {
                        "confidence": "explicit",
                        "evidence_type": "vision",
                        "excerpt": "Python 开发工程师",
                    },
                    "company": {
                        "confidence": "explicit",
                        "evidence_type": "vision",
                        "excerpt": "示例科技",
                    },
                    "description": {
                        "confidence": "explicit",
                        "evidence_type": "vision",
                        "excerpt": "负责平台研发和系统设计",
                    },
                    "requirements": {
                        "confidence": "explicit",
                        "evidence_type": "vision",
                        "excerpt": "熟悉 Python",
                    },
                },
            },
            ensure_ascii=False,
        )

    async def generate(self, prompt, *, response_format=None):
        raise AssertionError("consented image request should use vision")


def complete_posting() -> dict:
    return {
        "@type": "JobPosting",
        "title": "Python 开发工程师",
        "hiringOrganization": {"name": "示例科技"},
        "description": "负责平台研发、系统设计、稳定性建设与团队协作。" * 4,
        "url": SOURCE_URL,
    }


def evidence_payload(*, complete=True, source_url=SOURCE_URL) -> dict:
    return {
        "collector_version": "1.0.0",
        "source_url": source_url,
        "page_title": "Python 开发工程师 - 示例科技",
        "job_postings": [complete_posting()] if complete else [],
        "headings": ["Python 开发工程师", "示例科技"],
        "visible_text": (
            f"{RAW_MARKER} Python 开发工程师 示例科技 "
            "负责平台研发和系统设计，要求熟悉 Python。"
        ),
        "visible_text_truncated": False,
        "viewport": {"width": 1440, "height": 900, "device_pixel_ratio": 1},
        "captured_at": "2026-11-04T00:00:00+00:00",
    }


@pytest.fixture
async def extraction_context(tmp_path):
    database_path = tmp_path / "job_extraction.db"
    database_url = f"sqlite+aiosqlite:///{database_path.resolve().as_posix()}"
    engine = create_async_engine(database_url)
    session_factory = async_sessionmaker(bind=engine, expire_on_commit=False)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    async with session_factory() as session:
        session.add(
            ModelConfig(
                name="默认模型",
                provider="openai-compatible",
                base_url="https://api.example.com/v1",
                model_name="vision-model",
                api_key_env_name="LLM_API_KEY",
                is_active=True,
                screenshot_consent_origin="https://api.example.com",
                screenshot_consent_version=1,
            )
        )
        session.add(
            ApplicationTask(
                id=1,
                mode="semi_auto",
                resume_id=1,
                status="running",
                current_step="collect_job_page",
                target_url=SOURCE_URL,
                collector_key="universal",
                adapter_key=None,
                constraints_json={},
                draft_payload_json={
                    "tab_session_id": "tab-session-1",
                    "collector_key": "universal",
                    "target_url": SOURCE_URL,
                },
            )
        )
        await session.commit()

    async def override_get_db():
        async with session_factory() as session:
            yield session

    manager = BrowserSessionManager()
    challenge = await manager.issue_pairing_code()
    token = await manager.redeem_pairing_code(challenge.code)
    await manager.attach_connection(token, FakeWebSocket())
    tab = AuthorizedTabState(
        tab_session_id="tab-session-1",
        tab_id=42,
        url=SOURCE_URL,
        title="Python 开发工程师",
        collector_key="universal",
        authorized_at=datetime.now(timezone.utc),
    )
    await manager.authorize_tab(tab)
    fake_client = FakeModelClient()

    async def client_factory(_session):
        return fake_client

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_browser_session_manager] = lambda: manager
    app.dependency_overrides[get_universal_job_client_factory] = (
        lambda: client_factory
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://127.0.0.1",
        ) as client:
            yield client, session_factory, manager, token, fake_client, database_path
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


def multipart_data(payload=None, **overrides):
    payload = payload or evidence_payload()
    evidence = UniversalPageEvidence.model_validate(payload)
    data = {
        "task_id": "1",
        "tab_session_id": "tab-session-1",
        "page_identity": universal_page_identity(evidence),
        "evidence_json": json.dumps(payload, ensure_ascii=False),
    }
    data.update(overrides)
    return data


async def test_extraction_requires_loopback_active_bearer_and_tab(extraction_context):
    client, _, manager, token, _, _ = extraction_context
    data = multipart_data()

    assert (await client.post("/api/browser-extension/job-extraction", data=data)).status_code == 401
    assert (
        await client.post(
            "/api/browser-extension/job-extraction",
            data=data,
            headers={"Authorization": "Bearer invalid"},
        )
    ).status_code == 401

    challenge = await manager.issue_pairing_code()
    inactive = await manager.redeem_pairing_code(challenge.code)
    assert (
        await client.post(
            "/api/browser-extension/job-extraction",
            data=data,
            headers={"Authorization": f"Bearer {inactive}"},
        )
    ).status_code == 401

    wrong_tab = multipart_data(tab_session_id="other-tab")
    assert (
        await client.post(
            "/api/browser-extension/job-extraction",
            data=wrong_tab,
            headers={"Authorization": f"Bearer {token}"},
        )
    ).status_code == 409

    outside = AsyncClient(
        transport=ASGITransport(app=app, client=("203.0.113.10", 1234)),
        base_url="http://jobpilot",
    )
    async with outside:
        response = await outside.post(
            "/api/browser-extension/job-extraction",
            data=data,
            headers={"Authorization": f"Bearer {token}"},
        )
    assert response.status_code == 403


@pytest.mark.parametrize(
    "data",
    [
        lambda: multipart_data(evidence_json="{bad"),
        lambda: multipart_data(evidence_json="x" * 600000),
        lambda: multipart_data(
            evidence_payload(source_url="https://other.example.com/jobs/123")
        ),
        lambda: multipart_data(page_identity="universal:deadbeef"),
    ],
)
async def test_extraction_rejects_malformed_stale_or_mismatched_evidence(
    extraction_context,
    data,
):
    client, _, _, token, _, _ = extraction_context

    response = await client.post(
        "/api/browser-extension/job-extraction",
        data=data(),
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code in {409, 413, 422}


@pytest.mark.parametrize(
    ("content_type", "content", "expected"),
    [
        ("image/gif", b"gif", 415),
        ("image/png", b"x" * 1_572_865, 413),
    ],
    ids=["unsupported-mime", "over-size-limit"],
)
async def test_extraction_rejects_unsafe_images(
    extraction_context,
    content_type,
    content,
    expected,
):
    client, _, _, token, _, _ = extraction_context

    response = await client.post(
        "/api/browser-extension/job-extraction",
        data=multipart_data(evidence_payload(complete=False)),
        files={"screenshot": ("page.bin", content, content_type)},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == expected


async def test_changed_endpoint_origin_blocks_screenshot(extraction_context):
    client, session_factory, _, token, _, _ = extraction_context
    async with session_factory() as session:
        config = (await session.execute(select(ModelConfig))).scalar_one()
        config.base_url = "https://other.example.com/v1"
        await session.commit()

    response = await client.post(
        "/api/browser-extension/job-extraction",
        data=multipart_data(evidence_payload(complete=False)),
        files={"screenshot": ("page.jpg", b"jpeg", "image/jpeg")},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403


async def test_deterministic_extraction_needs_no_image_and_persists_no_raw_evidence(
    extraction_context,
):
    client, session_factory, _, token, fake_client, database_path = extraction_context

    response = await client.post(
        "/api/browser-extension/job-extraction",
        data=multipart_data(),
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["extraction"]["title"] == "Python 开发工程师"
    assert response.json()["used_vision"] is False
    assert fake_client.vision_calls == 0
    async with session_factory() as session:
        event_count = await session.scalar(
            select(func.count()).select_from(ApplicationTaskEvent)
        )
        assert event_count == 0
    assert RAW_MARKER.encode("utf-8") not in database_path.read_bytes()


async def test_consented_image_request_returns_only_normalized_extraction(
    extraction_context,
):
    client, _, _, token, fake_client, _ = extraction_context

    response = await client.post(
        "/api/browser-extension/job-extraction",
        data=multipart_data(evidence_payload(complete=False)),
        files={"screenshot": ("page.webp", b"webp", "image/webp")},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["extraction"]["company"] == "示例科技"
    assert payload["used_vision"] is True
    assert RAW_MARKER not in response.text
    assert fake_client.vision_calls == 1


async def test_multipart_image_never_uses_starlette_spooled_tempfile(
    extraction_context,
    monkeypatch,
):
    client, _, _, token, _, _ = extraction_context

    def forbidden_spooled_file(*_args, **_kwargs):
        raise AssertionError("screenshots must stay in bounded request memory")

    monkeypatch.setattr(
        "starlette.formparsers.SpooledTemporaryFile",
        forbidden_spooled_file,
    )
    response = await client.post(
        "/api/browser-extension/job-extraction",
        data=multipart_data(evidence_payload(complete=False)),
        files={"screenshot": ("page.jpg", b"jpeg", "image/jpeg")},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200


async def test_extraction_requires_running_bound_task_and_is_idempotent(
    extraction_context,
):
    client, session_factory, _, token, fake_client, _ = extraction_context
    request = {
        "data": multipart_data(evidence_payload(complete=False)),
        "files": {"screenshot": ("page.jpg", b"jpeg", "image/jpeg")},
        "headers": {"Authorization": f"Bearer {token}"},
    }

    missing = await client.post(
        "/api/browser-extension/job-extraction",
        data={**request["data"], "task_id": "999"},
        files=request["files"],
        headers=request["headers"],
    )
    first = await client.post("/api/browser-extension/job-extraction", **request)
    second = await client.post("/api/browser-extension/job-extraction", **request)

    assert missing.status_code == 409
    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json() == first.json()
    assert fake_client.vision_calls == 1

    async with session_factory() as session:
        task = await session.get(ApplicationTask, 1)
        task.status = "waiting_user"
        task.current_step = "analysis_ready"
        await session.commit()
    wrong_state = await client.post("/api/browser-extension/job-extraction", **request)
    assert wrong_state.status_code == 409
