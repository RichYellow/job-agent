import logging

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings
from app.core.logging_context import (
    LogContextFilter,
    bind_log_context,
)
from app.database.session import get_db
from app.main import app


class FakeSession:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error

    async def execute(self, _statement) -> None:
        if self.error is not None:
            raise self.error


@pytest.mark.asyncio
async def test_health_check_verifies_database() -> None:
    async def override_get_db():
        yield FakeSession()

    app.dependency_overrides[get_db] = override_get_db
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            response = await client.get(
                "/api/health",
                headers={"X-Request-ID": "health-test"},
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}
    assert response.headers["X-Request-ID"] == "health-test"


@pytest.mark.asyncio
async def test_health_check_returns_503_when_database_is_unavailable() -> None:
    async def override_get_db():
        yield FakeSession(SQLAlchemyError("database unavailable"))

    app.dependency_overrides[get_db] = override_get_db
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            response = await client.get("/api/health")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json() == {"detail": "数据库不可用"}


def test_log_context_filter_adds_trace_fields() -> None:
    record = logging.LogRecord(
        name="app.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="test",
        args=(),
        exc_info=None,
    )

    with bind_log_context(
        request_id="request-1",
        task_id=42,
        protocol_message_id="message-1",
    ):
        assert LogContextFilter().filter(record)

    assert record.request_id == "request-1"
    assert record.task_id == "42"
    assert record.protocol_message_id == "message-1"


def test_settings_derive_sqlite_url_and_service_address(tmp_path) -> None:
    settings = Settings(
        _env_file=None,
        data_directory=tmp_path,
        database_url=None,
        service_host="localhost",
        service_port=8123,
        service_base_url="http://localhost:8123",
    )

    assert settings.resolved_database_url.endswith("/jobpilot.db")
    assert str(tmp_path.as_posix()) in settings.resolved_database_url
    assert settings.service_host == "localhost"
    assert settings.service_port == 8123
    assert settings.service_base_url == "http://localhost:8123"
